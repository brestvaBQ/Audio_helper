import json
import logging
import re

import httpx

from config import get_setting

logger = logging.getLogger(__name__)

DEEPSEEK_MODEL = "deepseek-v4-flash"
DEFAULT_CATEGORY = "咖啡店"

SYSTEM_PROMPT = """你是一个地址与意图信息提取助手。用户会用自然语言描述自己和朋友的见面地点，以及想做什么事。

你的任务是从用户输入中提取三项信息，并只输出一个 JSON 对象，不要输出任何其他文字、markdown 或代码块。

JSON 格式固定为：
{
  "address_a": "<说话人自己的地址或位置>",
  "address_b": "<朋友所在的地址或位置>",
  "category": "<碰面想做什么，如咖啡店、餐厅、公园等>"
}

规则：
1. address_a 表示说话人自己的位置，address_b 表示朋友的位置；只保留地点名称或地址本身，去掉"我在""朋友在"等前缀。
2. 若用户未说明碰面想做什么，category 默认填"咖啡店"。
3. 只输出 JSON，键名必须是 address_a、address_b、category。"""


class ExtractError(Exception):
    """信息提取业务错误，携带可展示给用户的中文提示。"""


def _get_chat_completions_url() -> str:
    base_url = get_setting("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    return f"{base_url}/chat/completions"


def _parse_json_content(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text, flags=re.DOTALL)
    return json.loads(text)


def _validate_and_normalize(data: object) -> dict[str, str]:
    if not isinstance(data, dict):
        logger.error("信息提取结果不是 JSON 对象：%s", data)
        raise ExtractError("信息提取结果格式异常，请重新说一遍")

    address_a = str(data.get("address_a", "")).strip()
    address_b = str(data.get("address_b", "")).strip()
    category = str(data.get("category", "")).strip() or DEFAULT_CATEGORY

    if not address_a or not address_b:
        logger.error("信息提取结果字段缺失或为空：%s", data)
        raise ExtractError("未能识别出两个见面地点，请说清楚你和朋友分别在哪里")

    return {
        "address_a": address_a,
        "address_b": address_b,
        "category": category,
    }


async def extract_meetup_info(text: str) -> dict[str, str]:
    api_key = get_setting("DEEPSEEK_API_KEY")
    if not api_key:
        logger.error("信息提取失败：未在 backend/.env 中配置 DEEPSEEK_API_KEY")
        raise ExtractError("服务未配置信息提取密钥，请联系管理员")

    user_text = text.strip()
    if not user_text:
        logger.error("信息提取失败：输入文字为空")
        raise ExtractError("识别文字为空，请重新录制")

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0,
    }

    try:
        async with httpx.AsyncClient(trust_env=False, timeout=60.0) as client:
            response = await client.post(
                _get_chat_completions_url(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        logger.error("调用 DeepSeek 信息提取接口网络异常：%s", exc)
        raise ExtractError("信息提取服务连接失败，请稍后重试") from exc

    if response.status_code != 200:
        logger.error(
            "DeepSeek 信息提取接口返回异常，状态码：%s，响应：%s",
            response.status_code,
            response.text,
        )
        raise ExtractError("信息提取服务暂时不可用，请稍后重试")

    try:
        response_data = response.json()
    except ValueError as exc:
        logger.error("DeepSeek 信息提取响应不是合法 JSON：%s", response.text)
        raise ExtractError("信息提取结果解析失败，请稍后重试") from exc

    if response_data.get("error"):
        logger.error("DeepSeek 信息提取失败：%s", response_data["error"])
        raise ExtractError("信息提取失败，请重新说一遍")

    try:
        content = response_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        logger.error("DeepSeek 信息提取响应结构异常：%s", response_data)
        raise ExtractError("信息提取结果解析失败，请稍后重试") from exc

    if not isinstance(content, str) or not content.strip():
        logger.error("DeepSeek 信息提取内容为空：%s", response_data)
        raise ExtractError("信息提取失败，请重新说一遍")

    try:
        parsed = _parse_json_content(content)
    except json.JSONDecodeError as exc:
        logger.error("信息提取 JSON 解析失败，原始内容：%s", content)
        raise ExtractError("信息提取结果格式异常，请重新说一遍") from exc

    return _validate_and_normalize(parsed)
