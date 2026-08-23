from fastapi import FastAPI

from config import get_setting

app = FastAPI(title="Meet Voice API")

# 预加载配置，后续模块可直接 from config import get_setting
_ = get_setting("PORT", "8003")


@app.get("/")
async def root() -> str:
    return "语音约碰面后端已启动"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
