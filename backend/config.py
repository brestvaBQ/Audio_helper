from pathlib import Path

from dotenv import dotenv_values

_ENV_PATH = Path(__file__).resolve().parent / ".env"

# 只从 backend/.env 读取，不读系统环境变量
settings: dict[str, str | None] = dotenv_values(_ENV_PATH)


def get_setting(key: str, default: str = "") -> str:
    value = settings.get(key)
    return value if value is not None else default
