"""请求全国行政区划线 GeoJSON 并解析打印.

请求 http://xzqh.mca.gov.cn/data/quanguo_Line.geojson，解析为 GeoJSON FeatureCollection，
每条 feature 为 LineString；将 properties.NAME 从错误编码（windows-1252）纠正为 UTF-8 后打印。
"""

import logging
import sys

from common.http import get_request


def _decode_name(raw: str) -> str:
    """将误用 windows-1252 解码的 UTF-8 文本还原为正确中文."""
    if not raw:
        return raw
    try:
        return raw.encode("windows-1252").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        return raw


def main() -> None:
    """请求 Line GeoJSON，解析并打印（NAME 解码后）。"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logger = logging.getLogger(__name__)

    url = "http://xzqh.mca.gov.cn/data/quanguo_Line.geojson"
    headers = {"accept": "application/json,*/*"}

    logger.info("请求 GeoJSON: %s", url)
    try:
        data = get_request(
            url,
            logger,
            headers=headers,
            timeout=30.0,
            retry_count=3,
            request_delay=1.0,
        )
    except Exception as e:
        logger.error("请求失败: %s", e, exc_info=True)
        sys.exit(1)

    if not isinstance(data, dict):
        logger.error("响应不是 JSON 对象: type=%s", type(data))
        sys.exit(1)

    collection_type = data.get("type")
    collection_name_raw = data.get("name", "")
    features = data.get("features") or []

    collection_name = _decode_name(collection_name_raw) if collection_name_raw else ""
    logger.info("type=%s, name=%s, features 数量=%d", collection_type, collection_name, len(features))

    print("=" * 60)
    print(f"type: {collection_type}")
    print(f"name: {collection_name}")
    print(f"features: {len(features)} 条")
    print("=" * 60)

    for i, feat in enumerate(features, 1):
        if not isinstance(feat, dict):
            print(f"  [{i}] 非对象: {feat!r}")
            continue
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        name_raw = props.get("NAME", "")
        name = _decode_name(name_raw) if name_raw else ""
        quhua = props.get("QUHUADAIMA", "")
        str_zt = props.get("strZTValue", "")
        geom_type = geom.get("type", "")
        coords = geom.get("coordinates") or []
        n_points = len(coords) if isinstance(coords, list) else 0
        print(f"  [{i}] NAME={name!r} QUHUADAIMA={quhua!r} strZTValue={str_zt!r} geometry={geom_type} 点数={n_points}")


if __name__ == "__main__":
    main()
