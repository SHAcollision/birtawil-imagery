#!/usr/bin/env python3
"""Fetch latest SkySat imagery availability for a coordinate."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import requests
from dotenv import load_dotenv

DEFAULT_COORDINATE = (21.939250, 33.637944)
DEFAULT_PLANET_BASE_URL = "https://api.planet.com/data/v1/quick-search"
DEFAULT_MAXAR_BASE_URL = "https://api.maxar.com/discovery/v1/search"
DEFAULT_SENTINEL_BASE_URL = "https://earth-search.aws.element84.com/v1/search"
DEFAULT_MAXAR_COLLECTION = "maxar-worldview"
DEFAULT_MIN_DATE = "2025-01-25"
PLANET_BASE_URL_ENV = "PLANET_BASE_URL"
MAXAR_BASE_URL_ENV = "MAXAR_BASE_URL"
SENTINEL_BASE_URL_ENV = "SENTINEL_BASE_URL"
DEMO_DIR = Path(__file__).resolve().parent.parent / "demo_data"
SKYSAT_DEMO_RESULT = "skysat_demo_result.json"
SKYSAT_DEMO_ASSET = "skysat_demo.txt"
MAXAR_DEMO_RESULT = "maxar_demo_result.json"
MAXAR_DEMO_ASSET = "maxar_demo.txt"


def parse_args() -> argparse.Namespace:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description=(
            "Find latest available SkySat or Maxar imagery near a coordinate "
            "using the Planet or Maxar APIs."
        ),
    )
    parser.add_argument(
        "--provider",
        choices=["planet", "maxar", "sentinel", "skysat-demo", "maxar-demo"],
        default="sentinel",
        help="Imagery provider to query (default: %(default)s)",
    )
    parser.add_argument(
        "--lat",
        type=float,
        default=DEFAULT_COORDINATE[0],
        help="Latitude of the target point (default: %(default)s)",
    )
    parser.add_argument(
        "--lon",
        type=float,
        default=DEFAULT_COORDINATE[1],
        help="Longitude of the target point (default: %(default)s)",
    )
    parser.add_argument(
        "--item-type",
        default="SkySatScene",
        choices=["SkySatScene", "SkySatCollect"],
        help="Planet SkySat item type to search (default: %(default)s)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum results to inspect (default: %(default)s)",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="Override the API endpoint for the selected provider.",
    )
    parser.add_argument(
        "--maxar-collection",
        default=DEFAULT_MAXAR_COLLECTION,
        help="Maxar STAC collection to query (default: %(default)s)",
    )
    parser.add_argument(
        "--cloud-cover",
        type=float,
        default=0.3,
        help="Maximum cloud cover (0-1) to request (default: %(default)s)",
    )
    parser.add_argument(
        "--download",
        default=None,
        help="Optional output path to download the preview/visual asset.",
    )
    parser.add_argument(
        "--min-date",
        default=DEFAULT_MIN_DATE,
        help="Only accept imagery on/after this date (YYYY-MM-DD).",
    )
    return parser.parse_args()


def load_api_key(env_var: str) -> str:
    load_dotenv()
    api_key = os.getenv(env_var)
    if not api_key:
        raise RuntimeError(
            f"{env_var} is not set. Copy .env.example to .env and set your key.",
        )
    return api_key


def validate_cloud_cover(value: float) -> float:
    if value < 0 or value > 1:
        raise ValueError("cloud_cover must be between 0 and 1")
    return value


def parse_min_date(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("min_date must be in YYYY-MM-DD format") from exc
    return parsed.replace(tzinfo=dt.timezone.utc)


def load_demo_result(filename: str) -> Dict[str, Any]:
    path = DEMO_DIR / filename
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def resolve_demo_asset(filename: str) -> str:
    return str((DEMO_DIR / filename).resolve())


def build_planet_payload(
    lat: float,
    lon: float,
    item_type: str,
    limit: int,
    cloud_cover: float,
) -> Dict[str, Any]:
    return {
        "item_types": [item_type],
        "filter": {
            "type": "AndFilter",
            "config": [
                {
                    "type": "GeometryFilter",
                    "field_name": "geometry",
                    "config": {
                        "type": "Point",
                        "coordinates": [lon, lat],
                    },
                },
                {
                    "type": "RangeFilter",
                    "field_name": "cloud_cover",
                    "config": {"lte": cloud_cover},
                },
            ],
        },
        "limit": limit,
    }


def request_latest_planet(
    api_key: str,
    payload: Dict[str, Any],
    base_url: str | None,
) -> Dict[str, Any]:
    url = base_url or os.getenv(PLANET_BASE_URL_ENV, DEFAULT_PLANET_BASE_URL)
    response = requests.post(
        url,
        auth=(api_key, ""),
        json=payload,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def select_latest(features: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    def parse_acquired(feature: Dict[str, Any]) -> dt.datetime:
        acquired = feature.get("properties", {}).get("acquired")
        if not acquired:
            return dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        try:
            return dt.datetime.fromisoformat(acquired.replace("Z", "+00:00"))
        except ValueError:
            return dt.datetime.min.replace(tzinfo=dt.timezone.utc)

    if not features:
        return None
    return max(features, key=parse_acquired)


def filter_by_min_date(
    features: Sequence[Dict[str, Any]],
    field: str,
    min_date: dt.datetime,
) -> List[Dict[str, Any]]:
    filtered: List[Dict[str, Any]] = []
    for feature in features:
        value = feature.get("properties", {}).get(field)
        if not value:
            continue
        try:
            when = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            continue
        if when >= min_date:
            filtered.append(feature)
    return filtered


def is_after_min_date(value: str | None, min_date: dt.datetime) -> bool:
    if not value:
        return False
    try:
        when = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return when >= min_date


def build_maxar_payload(
    lat: float,
    lon: float,
    limit: int,
    collection: str,
    cloud_cover: float,
) -> Dict[str, Any]:
    query: Dict[str, Any] = {"gsd": {"lte": 0.3}}
    if cloud_cover is not None:
        query["eo:cloud_cover"] = {"lte": cloud_cover * 100.0}
    return {
        "collections": [collection],
        "intersects": {"type": "Point", "coordinates": [lon, lat]},
        "limit": limit,
        "query": query,
        "sortby": [{"field": "datetime", "direction": "desc"}],
    }


def request_latest_maxar(
    api_key: str,
    payload: Dict[str, Any],
    base_url: str | None,
) -> Dict[str, Any]:
    url = base_url or os.getenv(MAXAR_BASE_URL_ENV, DEFAULT_MAXAR_BASE_URL)
    headers = {"x-api-key": api_key, "Accept": "application/json"}
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    response.raise_for_status()
    return response.json()


def select_latest_maxar(features: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not features:
        return None

    def parse_datetime(feature: Dict[str, Any]) -> dt.datetime:
        value = feature.get("properties", {}).get("datetime") or ""
        try:
            return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return dt.datetime.min.replace(tzinfo=dt.timezone.utc)

    return max(features, key=parse_datetime)


def format_maxar_result(feature: Dict[str, Any]) -> Dict[str, Any]:
    props = feature.get("properties", {})
    return {
        "id": feature.get("id"),
        "datetime": props.get("datetime"),
        "gsd": props.get("gsd"),
        "cloud_cover": props.get("eo:cloud_cover"),
        "collection": feature.get("collection"),
        "assets": list((feature.get("assets") or {}).keys()),
    }


def build_sentinel_payload(
    lat: float,
    lon: float,
    limit: int,
    cloud_cover: float,
) -> Dict[str, Any]:
    return {
        "collections": ["sentinel-2-l2a"],
        "intersects": {"type": "Point", "coordinates": [lon, lat]},
        "limit": limit,
        "query": {"eo:cloud_cover": {"lte": cloud_cover * 100.0}},
        "sortby": [{"field": "datetime", "direction": "desc"}],
    }


def request_latest_sentinel(
    payload: Dict[str, Any],
    base_url: str | None,
) -> Dict[str, Any]:
    url = base_url or os.getenv(SENTINEL_BASE_URL_ENV, DEFAULT_SENTINEL_BASE_URL)
    response = requests.post(url, json=payload, timeout=30)
    response.raise_for_status()
    return response.json()


def select_latest_sentinel(features: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return select_latest_maxar(features)


def format_sentinel_result(feature: Dict[str, Any]) -> Dict[str, Any]:
    props = feature.get("properties", {})
    return {
        "id": feature.get("id"),
        "datetime": props.get("datetime"),
        "cloud_cover": props.get("eo:cloud_cover"),
        "collection": feature.get("collection"),
        "assets": list((feature.get("assets") or {}).keys()),
    }


def choose_asset_url(feature: Dict[str, Any], preferred: Sequence[str]) -> Optional[str]:
    assets = feature.get("assets") or {}
    for key in preferred:
        asset = assets.get(key)
        if isinstance(asset, dict) and asset.get("href"):
            return asset["href"]
    return None


def download_asset(source: str, output_path: str) -> None:
    if source.startswith(("http://", "https://")):
        with requests.get(source, stream=True, timeout=60) as response:
            response.raise_for_status()
            with open(output_path, "wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        handle.write(chunk)
        return
    source_path = Path(source)
    if not source_path.exists():
        raise FileNotFoundError(f"Demo asset not found: {source}")
    if source_path.suffix == ".txt":
        demo_url = source_path.read_text(encoding="utf-8").strip()
        if demo_url.startswith(("http://", "https://")):
            download_asset(demo_url, output_path)
            return
    output_path_obj = Path(output_path)
    output_path_obj.write_bytes(source_path.read_bytes())


def main() -> int:
    args = parse_args()
    try:
        cloud_cover = validate_cloud_cover(args.cloud_cover)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    try:
        min_date = parse_min_date(args.min_date)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.provider == "planet":
        env_var = "PLANET_API_KEY"
    elif args.provider == "maxar":
        env_var = "MAXAR_API_KEY"
    else:
        env_var = ""

    if env_var:
        try:
            api_key = load_api_key(env_var)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    else:
        api_key = ""

    try:
        if args.provider == "planet":
            payload = build_planet_payload(
                args.lat,
                args.lon,
                args.item_type,
                args.limit,
                cloud_cover,
            )
            data = request_latest_planet(api_key, payload, args.base_url)
            features = filter_by_min_date(
                data.get("features", []),
                "acquired",
                min_date,
            )
            latest = select_latest(features)
            if not latest:
                print("No SkySat imagery found for this location after min date.")
                return 0
            props = latest.get("properties", {})
            result = {
                "id": latest.get("id"),
                "acquired": props.get("acquired"),
                "cloud_cover": props.get("cloud_cover"),
                "item_type": props.get("item_type"),
                "thumbnail": latest.get("_links", {}).get("thumbnail"),
            }
            selected_asset = latest.get("_links", {}).get("thumbnail")
        elif args.provider == "maxar":
            selected_asset = None
            payload = build_maxar_payload(
                args.lat,
                args.lon,
                args.limit,
                args.maxar_collection,
                cloud_cover,
            )
            data = request_latest_maxar(api_key, payload, args.base_url)
            features = filter_by_min_date(
                data.get("features", []),
                "datetime",
                min_date,
            )
            latest = select_latest_maxar(features)
            if not latest:
                print("No Maxar imagery found for this location after min date.")
                return 0
            result = format_maxar_result(latest)
            selected_asset = choose_asset_url(latest, ("thumbnail", "visual"))
        elif args.provider == "sentinel":
            payload = build_sentinel_payload(
                args.lat,
                args.lon,
                args.limit,
                cloud_cover,
            )
            data = request_latest_sentinel(payload, args.base_url)
            features = filter_by_min_date(
                data.get("features", []),
                "datetime",
                min_date,
            )
            latest = select_latest_sentinel(features)
            if not latest:
                print("No Sentinel-2 imagery found for this location after min date.")
                return 0
            result = format_sentinel_result(latest)
            selected_asset = choose_asset_url(latest, ("visual", "thumbnail"))
        elif args.provider == "skysat-demo":
            result = load_demo_result(SKYSAT_DEMO_RESULT)
            acquired = result.get("acquired")
            if not is_after_min_date(acquired, min_date):
                print("No demo SkySat imagery meets the min date filter.")
                return 0
            selected_asset = resolve_demo_asset(SKYSAT_DEMO_ASSET)
        else:
            result = load_demo_result(MAXAR_DEMO_RESULT)
            when = result.get("datetime")
            if not is_after_min_date(when, min_date):
                print("No demo Maxar imagery meets the min date filter.")
                return 0
            selected_asset = resolve_demo_asset(MAXAR_DEMO_ASSET)
    except requests.RequestException as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    if args.download:
        if not selected_asset:
            print("No downloadable asset found for this result.", file=sys.stderr)
            return 1
        try:
            download_asset(selected_asset, args.download)
        except requests.RequestException as exc:
            print(f"Download failed: {exc}", file=sys.stderr)
            return 1
        print(f"Downloaded to {args.download}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
