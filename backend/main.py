from datetime import datetime
import logging
from pathlib import Path

import aiofiles
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from config import get_setting
from services.amap import SearchError, search_meetup_places
from services.asr import AsrError, transcribe_audio
from services.extract import ExtractError, extract_meetup_info
from services.finalize import FinalizeError, finalize_meetup_reply
from services.pipeline_log import step_fail, step_pass, step_start

logging.basicConfig(level=logging.INFO)

STORAGE_DIR = Path(__file__).resolve().parent / "storage"
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Meet Voice API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 预加载配置，后续模块可直接 from config import get_setting
_ = get_setting("PORT", "8003")


class ExtractRequest(BaseModel):
    text: str = Field(..., min_length=1)


class ExtractResponse(BaseModel):
    address_a: str
    address_b: str
    category: str


class SearchRequest(BaseModel):
    address_a: str = Field(..., min_length=1)
    address_b: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)


class PoiItem(BaseModel):
    name: str
    address: str


class Midpoint(BaseModel):
    lng: float
    lat: float


class SearchResponse(BaseModel):
    midpoint: Midpoint
    pois: list[PoiItem]


class FinalizeRequest(BaseModel):
    midpoint: Midpoint
    pois: list[PoiItem] = Field(..., min_length=1)
    category: str = "咖啡店"


class FinalizeResponse(BaseModel):
    reply_text: str
    audio_base64: str
    audio_mime: str


@app.get("/")
async def root() -> str:
    return "语音约碰面后端已启动"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_audio(file: UploadFile = File(...)) -> dict[str, str | bool]:
    step_start("上传", file.filename or "recording.webm")

    suffix = Path(file.filename or "recording.webm").suffix or ".webm"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"recording_{timestamp}{suffix}"
    dest_path = STORAGE_DIR / filename

    content = await file.read()
    if not content:
        step_fail("上传", "音频文件为空")
        raise HTTPException(status_code=400, detail="音频文件为空，请重新录制")

    async with aiofiles.open(dest_path, "wb") as out_file:
        await out_file.write(content)

    step_pass("上传", f"已保存 {filename}，大小 {len(content)} 字节")
    return {"success": True, "filename": filename}


@app.post("/asr")
async def asr(file: UploadFile = File(...)) -> dict[str, str]:
    step_start("语音识别", file.filename or "recording.webm")
    content = await file.read()

    try:
        text = await transcribe_audio(content, file.filename or "recording.webm")
    except AsrError as exc:
        step_fail("语音识别", str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        step_fail("语音识别", f"未知错误：{exc}")
        logging.getLogger(__name__).error("语音识别发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="语音识别失败，请稍后重试") from exc

    step_pass("语音识别", f"识别结果：{text}")
    return {"text": text}


@app.post("/extract", response_model=ExtractResponse)
async def extract(request: ExtractRequest) -> ExtractResponse:
    step_start("信息提取", request.text[:50])
    try:
        result = await extract_meetup_info(request.text)
    except ExtractError as exc:
        step_fail("信息提取", str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        step_fail("信息提取", f"未知错误：{exc}")
        logging.getLogger(__name__).error("信息提取发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="信息提取失败，请稍后重试") from exc

    step_pass(
        "信息提取",
        f"address_a={result['address_a']}，address_b={result['address_b']}，"
        f"category={result['category']}",
    )
    return ExtractResponse(**result)


@app.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest) -> SearchResponse:
    step_start(
        "地点搜索",
        f"address_a={request.address_a}，address_b={request.address_b}，"
        f"category={request.category}",
    )
    try:
        result = await search_meetup_places(
            request.address_a,
            request.address_b,
            request.category,
        )
    except SearchError as exc:
        step_fail("地点搜索", str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        step_fail("地点搜索", f"未知错误：{exc}")
        logging.getLogger(__name__).error("地图搜索发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="地点搜索失败，请稍后重试") from exc

    poi_names = "、".join(poi["name"] for poi in result["pois"])
    step_pass(
        "地点搜索",
        f"中点=({result['midpoint']['lng']}, {result['midpoint']['lat']})，"
        f"推荐地点：{poi_names}",
    )
    return SearchResponse(**result)


@app.post("/finalize", response_model=FinalizeResponse)
async def finalize(request: FinalizeRequest) -> FinalizeResponse:
    step_start(
        "播报生成",
        f"中点=({request.midpoint.lng}, {request.midpoint.lat})，"
        f"地点数={len(request.pois)}",
    )
    try:
        result = await finalize_meetup_reply(
            {"lng": request.midpoint.lng, "lat": request.midpoint.lat},
            [poi.model_dump() for poi in request.pois],
            request.category,
        )
    except FinalizeError as exc:
        step_fail("播报生成", str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        step_fail("播报生成", f"未知错误：{exc}")
        logging.getLogger(__name__).error("播报生成发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="播报生成失败，请稍后重试") from exc

    step_pass("播报生成", f"播报语：{result['reply_text']}")
    return FinalizeResponse(**result)
