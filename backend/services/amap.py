import logging

import httpx

from config import get_setting

logger = logging.getLogger(__name__)

AMAP_BASE_URL = "https://restapi.amap.com"
GEOCODE_PATH = "/v3/geocode/geo"
PLACE_AROUND_PATH = "/v3/place/around"
POI_RADIUS_M = 3000
POI_LIMIT = 3


class SearchError(Exception):
    """地图搜索业务错误，携带可展示给用户的中文提示。"""


class GeocodeNotFoundError(SearchError):
    """单个地址未能地理编码。"""


def _get_api_key() -> str:
    api_key = get_setting("AMAP_API_KEY")
    if not api_key:
        logger.error("地图搜索失败：未在 backend/.env 中配置 AMAP_API_KEY")
        raise SearchError("服务未配置地图密钥，请联系管理员")
    return api_key


def _parse_location(location: str) -> tuple[float, float]:
    lng_str, lat_str = location.split(",", 1)
    return float(lng_str), float(lat_str)


def _ensure_amap_success(data: dict, action: str, detail: str) -> None:
    status = str(data.get("status", ""))
    if status == "1":
        return

    info = data.get("info", "未知错误")
    logger.error("高德%s接口调用失败：status=%s，info=%s，%s", action, status, info, detail)
    raise SearchError("地图服务暂时不可用，请稍后重试")


async def _amap_get(client: httpx.AsyncClient, path: str, params: dict) -> dict:
    try:
        response = await client.get(f"{AMAP_BASE_URL}{path}", params=params)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.error("高德地图网络请求异常：%s，请求路径=%s", exc, path)
        raise SearchError("地图服务连接失败，请稍后重试") from exc

    try:
        return response.json()
    except ValueError as exc:
        logger.error("高德地图响应不是合法 JSON：%s，请求路径=%s", response.text, path)
        raise SearchError("地图服务返回异常，请稍后重试") from exc


async def _geocode_address(
    client: httpx.AsyncClient,
    api_key: str,
    address: str,
    label: str,
) -> tuple[float, float]:
    data = await _amap_get(
        client,
        GEOCODE_PATH,
        {"key": api_key, "address": address},
    )
    _ensure_amap_success(data, "地理编码", f"地址={label}「{address}」")

    count = int(data.get("count", 0))
    if count == 0:
        logger.error("地理编码未识别到坐标：%s「%s」，count=0", label, address)
        raise GeocodeNotFoundError("有一个地址没识别出来，换个说法再说说")

    geocodes = data.get("geocodes") or []
    if not geocodes:
        logger.error("地理编码结果为空：%s「%s」", label, address)
        raise GeocodeNotFoundError("有一个地址没识别出来，换个说法再说说")

    location = geocodes[0].get("location", "")
    if not location:
        logger.error("地理编码缺少 location 字段：%s「%s」，响应=%s", label, address, data)
        raise GeocodeNotFoundError("有一个地址没识别出来，换个说法再说说")

    return _parse_location(location)


def _calc_midpoint(
    point_a: tuple[float, float],
    point_b: tuple[float, float],
) -> dict[str, float]:
    lng_a, lat_a = point_a
    lng_b, lat_b = point_b
    return {
        "lng": round((lng_a + lng_b) / 2, 6),
        "lat": round((lat_a + lat_b) / 2, 6),
    }


async def _search_nearby_pois(
    client: httpx.AsyncClient,
    api_key: str,
    midpoint: dict[str, float],
    category: str,
) -> list[dict[str, str]]:
    location = f"{midpoint['lng']},{midpoint['lat']}"
    data = await _amap_get(
        client,
        PLACE_AROUND_PATH,
        {
            "key": api_key,
            "location": location,
            "keywords": category,
            "radius": POI_RADIUS_M,
            "offset": POI_LIMIT,
            "sortrule": "distance",
        },
    )
    _ensure_amap_success(
        data,
        "周边 POI 搜索",
        f"category={category}，中点={location}",
    )

    pois = data.get("pois") or []
    if not pois:
        logger.error(
            "中点周边 POI 搜索无结果：category=%s，中点=%s，radius=%s",
            category,
            location,
            POI_RADIUS_M,
        )
        raise SearchError("附近找不到合适的地点，试试换个关键词")

    results: list[dict[str, str]] = []
    for poi in pois[:POI_LIMIT]:
        name = str(poi.get("name", "")).strip()
        address = str(poi.get("address", "")).strip()
        if name and address:
            results.append({"name": name, "address": address})

    if not results:
        logger.error(
            "中点周边 POI 结果缺少有效名称或地址：category=%s，中点=%s，原始结果=%s",
            category,
            location,
            pois[:POI_LIMIT],
        )
        raise SearchError("附近找不到合适的地点，试试换个关键词")

    return results


async def search_meetup_places(
    address_a: str,
    address_b: str,
    category: str,
) -> dict[str, object]:
    api_key = _get_api_key()

    addr_a = address_a.strip()
    addr_b = address_b.strip()
    keyword = category.strip() or "咖啡店"

    if not addr_a or not addr_b:
        logger.error("地图搜索失败：地址参数为空，address_a=%s，address_b=%s", address_a, address_b)
        raise SearchError("地址信息不完整，请重新说一遍")

    async with httpx.AsyncClient(trust_env=False, timeout=30.0) as client:
        point_a_failed = False
        point_b_failed = False
        point_a: tuple[float, float] | None = None
        point_b: tuple[float, float] | None = None

        try:
            point_a = await _geocode_address(client, api_key, addr_a, "address_a")
        except GeocodeNotFoundError:
            point_a_failed = True

        try:
            point_b = await _geocode_address(client, api_key, addr_b, "address_b")
        except GeocodeNotFoundError:
            point_b_failed = True

        if point_a_failed and point_b_failed:
            raise SearchError("两个地址都没识别出来，请换个说法再说说")
        if point_a_failed or point_b_failed:
            raise SearchError("有一个地址没识别出来，换个说法再说说")

        midpoint = _calc_midpoint(point_a, point_b)
        pois = await _search_nearby_pois(client, api_key, midpoint, keyword)

    return {
        "midpoint": midpoint,
        "pois": pois,
    }
