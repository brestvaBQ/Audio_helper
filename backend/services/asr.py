import base64
import logging
from pathlib import Path

import httpx

from config import get_setting

logger = logging.getLogger(__name__)

BAILIAN_ASR_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
ASR_MODEL = "qwen3-asr-flash"

MIME_BY_SUFFIX = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
}


class AsrError(Exception):
    """语音识别业务错误，携带可展示给用户的中文提示。"""


def _guess_mime_type(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    return MIME_BY_SUFFIX.get(suffix, "audio/webm")


def _extract_text(response_data: dict) -> str:
    try:
        content = response_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)

    return ""


async def transcribe_audio(audio_bytes: bytes, filename: str = "recording.webm") -> str:
    api_key = get_setting("BAILIAN_API_KEY")
    if not api_key:
        logger.error("语音识别失败：未在 backend/.env 中配置 BAILIAN_API_KEY")
        raise AsrError("服务未配置语音识别密钥，请联系管理员")

    if not audio_bytes:
        logger.error("语音识别失败：音频内容为空")
        raise AsrError("音频文件为空，请重新录制")

    mime_type = _guess_mime_type(filename)
    base64_str = base64.b64encode(audio_bytes).decode("utf-8")
    data_uri = f"data:{mime_type};base64,{base64_str}"

    payload = {
        "model": ASR_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {"data": data_uri},
                    }
                ],
            }
        ],
        "stream": False,
        "asr_options": {"enable_itn": False},
    }

    try:
        async with httpx.AsyncClient(trust_env=False, timeout=60.0) as client:
            response = await client.post(
                BAILIAN_ASR_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        logger.error("调用百炼语音识别接口网络异常：%s", exc)
        raise AsrError("语音识别服务连接失败，请稍后重试") from exc

    if response.status_code != 200:
        logger.error(
            "百炼语音识别接口返回异常，状态码：%s，响应：%s",
            response.status_code,
            response.text,
        )
        raise AsrError("语音识别服务暂时不可用，请稍后重试")

    try:
        response_data = response.json()
    except ValueError as exc:
        logger.error("百炼语音识别响应不是合法 JSON：%s", response.text)
        raise AsrError("语音识别结果解析失败，请稍后重试") from exc

    if response_data.get("error"):
        logger.error("百炼语音识别失败：%s", response_data["error"])
        raise AsrError("语音识别失败，请重新录制并清晰说话")

    text = _extract_text(response_data).strip()
    if not text:
        logger.error("百炼语音识别结果为空，完整响应：%s", response_data)
        raise AsrError("没有识别到有效文字，请靠近麦克风重新说一遍")

    return text
