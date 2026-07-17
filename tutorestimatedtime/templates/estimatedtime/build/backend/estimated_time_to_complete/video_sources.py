"""Canonical source discovery for Open edX video blocks."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse, urlunparse

YOUTUBE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
URL_PATTERN = re.compile(r"https?://[^\s'\"<>]+")
OPEN_EDX_SAMPLE_YOUTUBE_ID = "3_yD_cEKoCk"
HTML5_SOURCE_PREFIX = "html5:"
EDXVAL_SOURCE_PREFIX = "edxval:"


@dataclass(frozen=True)
class VideoDurationSource:
    """Stable identity and provider-specific value for one video source."""

    source_key: str
    provider: str
    youtube_id: str = ""
    edx_video_id: str = ""
    html5_url: str = ""


def youtube_id_from_value(value: Any, allow_plain_id: bool = False) -> str:
    """Extract a YouTube ID from a URL or an explicitly allowed raw ID."""

    raw_value = str(value or "").strip()
    if not raw_value:
        return ""
    if allow_plain_id and YOUTUBE_ID_PATTERN.fullmatch(raw_value):
        return raw_value

    parsed_value = f"https:{raw_value}" if raw_value.startswith("//") else raw_value
    parsed = urlparse(parsed_value)
    hostname = (parsed.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if hostname == "youtu.be":
        return _clean_youtube_id(parsed.path.lstrip("/").split("/", 1)[0])
    if hostname.endswith("youtube.com"):
        query_id = (parse_qs(parsed.query).get("v") or [""])[0]
        if query_id:
            return _clean_youtube_id(query_id)
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2 and parts[0] in {"embed", "v", "shorts"}:
            return _clean_youtube_id(parts[1])
    return ""


def canonical_youtube_url(youtube_id: str) -> str:
    cleaned_id = _clean_youtube_id(youtube_id)
    return f"https://youtu.be/{cleaned_id}" if cleaned_id else ""


def canonical_edxval_url(edx_video_id: str) -> str:
    cleaned_id = str(edx_video_id or "").strip()
    return f"{EDXVAL_SOURCE_PREFIX}{cleaned_id}" if cleaned_id else ""


def canonical_html5_url(value: Any) -> str:
    normalized = normalize_direct_video_url(value)
    return f"{HTML5_SOURCE_PREFIX}{normalized}" if normalized else ""


def current_video_youtube_url(block: Any) -> str:
    youtube_id = _current_video_youtube_id(block)
    return canonical_youtube_url(youtube_id) if youtube_id else ""


def current_video_duration_sources(block: Any) -> list[VideoDurationSource]:
    """Return current sources in YouTube, VAL, then direct-video priority."""

    sources: list[VideoDurationSource] = []
    youtube_id = _current_video_youtube_id(block)
    if youtube_id:
        sources.append(
            VideoDurationSource(canonical_youtube_url(youtube_id), "youtube", youtube_id=youtube_id)
        )

    edx_video_id = str(_safe_getattr(block, "edx_video_id", "") or "").strip()
    if edx_video_id:
        sources.append(
            VideoDurationSource(
                canonical_edxval_url(edx_video_id), "edxval", edx_video_id=edx_video_id
            )
        )

    for url in current_video_html5_urls(block):
        source_key = canonical_html5_url(url)
        if source_key:
            sources.append(VideoDurationSource(source_key, "html5", html5_url=url.strip()))
    return _dedupe_sources(sources)


def current_video_duration_source_keys(block: Any) -> list[str]:
    return [source.source_key for source in current_video_duration_sources(block)]


def current_video_html5_urls(block: Any) -> list[str]:
    source_values = _extract_url_values(_safe_getattr(block, "html5_sources", None))
    for attr in ("video_url", "videoSource", "source", "url"):
        source_values.extend(_extract_url_values(_safe_getattr(block, attr, None)))

    urls = []
    for source in source_values:
        source_value = str(source or "").strip()
        if (
            source_value
            and not youtube_id_from_value(source_value)
            and normalize_direct_video_url(source_value)
        ):
            urls.append(source_value)
    return list(dict.fromkeys(urls))


def normalize_direct_video_url(value: Any) -> str:
    """Return a stable direct-video URL without query tokens or fragments."""

    raw_value = str(value or "").strip()
    if not raw_value:
        return ""
    if raw_value.startswith("//"):
        raw_value = f"https:{raw_value}"
    parsed = urlparse(raw_value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path, "", "", ""))


def _current_video_youtube_id(block: Any) -> str:
    youtube_id = youtube_id_from_value(
        _safe_getattr(block, "youtube_id_1_0", ""), allow_plain_id=True
    )
    if youtube_id and not _is_placeholder_youtube_id(block, youtube_id):
        return youtube_id
    for attr in ("video_url", "videoSource", "source", "url"):
        youtube_id = youtube_id_from_value(_safe_getattr(block, attr, ""))
        if youtube_id:
            return youtube_id
    for source in _safe_list(_safe_getattr(block, "html5_sources", None)):
        youtube_id = youtube_id_from_value(source)
        if youtube_id:
            return youtube_id
    return ""


def _is_placeholder_youtube_id(block: Any, youtube_id: str) -> bool:
    return youtube_id == OPEN_EDX_SAMPLE_YOUTUBE_ID and bool(
        str(_safe_getattr(block, "edx_video_id", "") or "").strip()
        or current_video_html5_urls(block)
    )


def _extract_url_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        return [url for item in value.values() for url in _extract_url_values(item)]
    if isinstance(value, (list, tuple, set)):
        return [url for item in value for url in _extract_url_values(item)]

    raw_value = str(value or "").strip()
    if not raw_value:
        return []
    if raw_value[:1] in "[{":
        try:
            return _extract_url_values(json.loads(raw_value))
        except ValueError:
            pass
    if normalize_direct_video_url(raw_value) or youtube_id_from_value(raw_value):
        return [raw_value]
    return [match.rstrip("),]}") for match in URL_PATTERN.findall(raw_value)]


def _safe_getattr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    try:
        return getattr(obj, name, default)
    except Exception:
        return default


def _safe_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    try:
        return list(value)
    except TypeError:
        return []


def _dedupe_sources(sources: list[VideoDurationSource]) -> list[VideoDurationSource]:
    seen: set[str] = set()
    result = []
    for source in sources:
        if source.source_key and source.source_key not in seen:
            seen.add(source.source_key)
            result.append(source)
    return result


def _clean_youtube_id(value: Any) -> str:
    return str(value or "").strip().split("?", 1)[0].split("&", 1)[0]
