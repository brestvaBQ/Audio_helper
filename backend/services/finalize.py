import base64
import json
import logging

import httpx

from config import get_setting
from services.pipeline_log import step_fail, step_pass

logger = logging.getLogger(__name__)

DEEPSEEK_MODEL = "deepseek-v4-flash"
TTS_MODEL = "qwen3-tts-flash"
TTS_VOICE = "Cherry"
TTS_URL = (
    "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
)

REPLY_SYSTEM_PROMPT = """你是一个语音碰面助手，根据推荐结果生成一句简短自然的中文播报语，用于语音朗读。

要求：
1. 只输出一句口语化中文，长度控制在 30-80 字。
2. 说明你们中间的大致位置，并推荐第一家地点；若有多个地点，可简要提一句还有备选。
3. 必须包含首推地点的名称和地址。
4. 不要输出 markdown、编号、JSON 或其他格式。"""


class FinalizeError(Exception):
    """播报生成业务错误，携带可展示给用户的中文提示。"""


def _get_deepseek_url() -> str:
    base_url = get_setting("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    return f"{base_url}/chat/completions"


async def _generate_reply_text(
    midpoint: dict[str, float],
    pois: list[dict[str, str]],
    category: str,
) -> str:
    api_key = get_setting("DEEPSEEK_API_KEY")
    if not api_key:
        step_fail("播报整理", "未配置 DEEPSEEK_API_KEY")
        raise FinalizeError("服务未配置播报密钥，请联系管理员")

    user_content = json.dumps(
        {
            "midpoint": midpoint,
            "category": category,
            "pois": pois,
        },
        ensure_ascii=False,
    )

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": REPLY_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0.7,
    }

    try:
        async with httpx.AsyncClient(trust_env=False, timeout=60.0) as client:
            response = await client.post(
                _get_deepseek_url(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        step_fail("播报整理", f"DeepSeek 网络异常：{exc}")
        raise FinalizeError("播报生成服务连接失败，请稍后重试") from exc

    if response.status_code != 200:
        step_fail(
            "播报整理",
            f"DeepSeek 接口异常，状态码={response.status_code}，响应={response.text}",
        )
        raise FinalizeError("播报生成服务暂时不可用，请稍后重试")

    try:
        response_data = response.json()
    except ValueError as exc:
        step_fail("播报整理", f"DeepSeek 响应不是合法 JSON：{response.text}")
        raise FinalizeError("播报生成结果解析失败，请稍后重试") from exc

    if response_data.get("error"):
        step_fail("播报整理", f"DeepSeek 返回错误：{response_data['error']}")
        raise FinalizeError("播报生成失败，请稍后重试")

    try:
        reply_text = response_data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        step_fail("播报整理", f"DeepSeek 响应结构异常：{response_data}")
        raise FinalizeError("播报生成结果解析失败，请稍后重试") from exc

    if not reply_text:
        step_fail("播报整理", "DeepSeek 返回空播报文本")
        raise FinalizeError("播报生成失败，请稍后重试")

    step_pass("播报整理", f"生成播报语：{reply_text}")
    return reply_text


async def _synthesize_speech(text: str) -> tuple[bytes, str]:
    api_key = get_setting("BAILIAN_API_KEY")
    if not api_key:
        step_fail("语音合成", "未配置 BAILIAN_API_KEY")
        raise FinalizeError("服务未配置语音合成密钥，请联系管理员")

    payload = {
        "model": TTS_MODEL,
        "input": {
            "text": text,
            "voice": TTS_VOICE,
            "language_type": "Chinese",
        },
    }

    try:
        async with httpx.AsyncClient(trust_env=False, timeout=60.0) as client:
            response = await client.post(
                TTS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        step_fail("语音合成", f"百炼 TTS 网络异常：{exc}")
        raise FinalizeError("语音合成服务连接失败，请稍后重试") from exc

    if response.status_code != 200:
        step_fail(
            "语音合成",
            f"百炼 TTS 接口异常，状态码={response.status_code}，响应={response.text}",
        )
        raise FinalizeError("语音合成服务暂时不可用，请稍后重试")

    try:
        response_data = response.json()
    except ValueError as exc:
        step_fail("语音合成", f"百炼 TTS 响应不是合法 JSON：{response.text}")
        raise FinalizeError("语音合成结果解析失败，请稍后重试") from exc

    if response_data.get("code"):
        step_fail(
            "语音合成",
            f"百炼 TTS 返回错误：code={response_data.get('code')}，"
            f"message={response_data.get('message')}",
        )
        raise FinalizeError("语音合成失败，请稍后重试")

    audio_info = (response_data.get("output") or {}).get("audio") or {}
    audio_data_b64 = audio_info.get("data") or ""
    audio_url = audio_info.get("url") or ""

    if audio_data_b64:
        audio_bytes = base64.b64decode(audio_data_b64)
        mime_type = "audio/wav"
    elif audio_url:
        try:
            async with httpx.AsyncClient(trust_env=False, timeout=60.0) as client:
                audio_response = await client.get(audio_url)
                audio_response.raise_for_status()
                audio_bytes = audio_response.content
        except httpx.HTTPError as exc:
            step_fail("语音合成", f"下载 TTS 音频失败：{exc}")
            raise FinalizeError("语音合成结果获取失败，请稍后重试") from exc
        mime_type = "audio/wav"
    else:
        step_fail("语音合成", f"百炼 TTS 未返回音频数据：{response_data}")
        raise FinalizeError("语音合成失败，请稍后重试")

    if not audio_bytes:
        step_fail("语音合成", "百炼 TTS 返回空音频")
        raise FinalizeError("语音合成失败，请稍后重试")

    step_pass("语音合成", f"音频大小 {len(audio_bytes)} 字节")
    return audio_bytes, mime_type


async def finalize_meetup_reply(
    midpoint: dict[str, float],
    pois: list[dict[str, str]],
    category: str,
) -> dict[str, str]:
    if not pois:
        step_fail("播报生成", "地点列表为空")
        raise FinalizeError("没有可播报的推荐地点")

    reply_text = await _generate_reply_text(midpoint, pois, category)
    audio_bytes, mime_type = await _synthesize_speech(reply_text)

    return {
        "reply_text": reply_text,
        "audio_base64": base64.b64encode(audio_bytes).decode("utf-8"),
        "audio_mime": mime_type,
    }
