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


@app.get("/")
async def root() -> str:
    return "语音约碰面后端已启动"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_audio(file: UploadFile = File(...)) -> dict[str, str | bool]:
    suffix = Path(file.filename or "recording.webm").suffix or ".webm"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"recording_{timestamp}{suffix}"
    dest_path = STORAGE_DIR / filename

    content = await file.read()
    async with aiofiles.open(dest_path, "wb") as out_file:
        await out_file.write(content)

    return {"success": True, "filename": filename}


@app.post("/asr")
async def asr(file: UploadFile = File(...)) -> dict[str, str]:
    content = await file.read()

    try:
        text = await transcribe_audio(content, file.filename or "recording.webm")
    except AsrError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).error("语音识别发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="语音识别失败，请稍后重试") from exc

    return {"text": text}


@app.post("/extract", response_model=ExtractResponse)
async def extract(request: ExtractRequest) -> ExtractResponse:
    try:
        result = await extract_meetup_info(request.text)
    except ExtractError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).error("信息提取发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="信息提取失败，请稍后重试") from exc

    return ExtractResponse(**result)


@app.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest) -> SearchResponse:
    try:
        result = await search_meetup_places(
            request.address_a,
            request.address_b,
            request.category,
        )
    except SearchError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).error("地图搜索发生未知错误：%s", exc)
        raise HTTPException(status_code=500, detail="地点搜索失败，请稍后重试") from exc

    return SearchResponse(**result)
