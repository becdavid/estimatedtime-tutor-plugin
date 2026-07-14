"""Video duration lookup and persisted video estimate metadata."""

from __future__ import annotations

import io
import json
import logging
import math
import re
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse, urlunparse

try:
    from django.conf import settings
except Exception:  # pragma: no cover - importable in tests without Django.
    settings = None


log = logging.getLogger(__name__)

YOUTUBE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
URL_PATTERN = re.compile(r"https?://[^\s'\"<>]+")
OPEN_EDX_SAMPLE_YOUTUBE_ID = "3_yD_cEKoCk"
HTML5_SOURCE_PREFIX = "html5:"
EDXVAL_SOURCE_PREFIX = "edxval:"
DIRECT_VIDEO_TIMEOUT_SECONDS = 3.0
DIRECT_VIDEO_MAX_BYTES = 1024 * 1024
DIRECT_VIDEO_RANGE_BYTES = 1024 * 1024
DIRECT_VIDEO_EXTENSIONS = (".mp4", ".m4v", ".mov")


@dataclass
class VideoDurationSyncResult:
    """Outcome of checking and optionally refreshing one video duration."""

    video_url: str = ""
    source_key: str = ""
    provider: str = ""
    youtube_id: str = ""
    edx_video_id: str = ""
    html5_url: str = ""
    duration_seconds: int = 0
    lookup_triggered: bool = False
    metadata_changed: bool = False
    cached: bool = False
    skipped: bool = False
    failed: bool = False
    reason: str = ""

    @property
    def metadata_written(self) -> bool:
        return self.metadata_changed

    def payload(self) -> dict[str, Any]:
        return {
            "video_url": self.video_url,
            "source_key": self.source_key or self.video_url,
            "provider": self.provider,
            "youtube_id": self.youtube_id,
            "edx_video_id": self.edx_video_id,
            "html5_url": self.html5_url,
            "duration_seconds": self.duration_seconds,
            "lookup_triggered": self.lookup_triggered,
            "metadata_written": self.metadata_written,
            "cached": self.cached,
            "skipped": self.skipped,
            "failed": self.failed,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class VideoDurationSource:
    """Current source identity for a video duration lookup."""

    source_key: str
    provider: str
    youtube_id: str = ""
    edx_video_id: str = ""
    html5_url: str = ""


def youtube_id_from_value(value: Any, allow_plain_id: bool = False) -> str:
    """Extract a YouTube ID from a URL, or from a raw ID when explicitly allowed."""

    if value is None:
        return ""
    raw_value = str(value).strip()
    if not raw_value:
        return ""

    if allow_plain_id and YOUTUBE_ID_PATTERN.fullmatch(raw_value):
        return raw_value

    parsed_value = raw_value
    if parsed_value.startswith("//"):
        parsed_value = f"https:{parsed_value}"
    parsed = urlparse(parsed_value)
    hostname = (parsed.hostname or "").lower()
    hostname = hostname.removeprefix("www.").removeprefix("m.")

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
    """Return the stable URL stored in estimated-time metadata."""

    cleaned_id = _clean_youtube_id(youtube_id)
    return f"https://youtu.be/{cleaned_id}" if cleaned_id else ""


def canonical_edxval_url(edx_video_id: str) -> str:
    """Return the stable source key stored for VAL-managed videos."""

    cleaned_id = str(edx_video_id or "").strip()
    return f"{EDXVAL_SOURCE_PREFIX}{cleaned_id}" if cleaned_id else ""


def canonical_html5_url(value: Any) -> str:
    """Return a stable source key for a direct HTML5/AWS URL.

    Query strings and fragments are intentionally stripped so presigned URL
    tokens do not churn estimated-time metadata.
    """

    normalized = _normalize_direct_video_url(value)
    return f"{HTML5_SOURCE_PREFIX}{normalized}" if normalized else ""


def current_video_youtube_url(block: Any) -> str:
    """Return the current saved YouTube source for a video block."""

    youtube_id = _current_video_youtube_id(block)
    if youtube_id:
        return canonical_youtube_url(youtube_id)
    return ""


def current_video_duration_sources(block: Any) -> list[VideoDurationSource]:
    """Return current video duration sources in lookup priority order."""

    sources: list[VideoDurationSource] = []
    youtube_id = _current_video_youtube_id(block)
    if youtube_id:
        sources.append(VideoDurationSource(canonical_youtube_url(youtube_id), "youtube", youtube_id=youtube_id))

    edx_video_id = str(_safe_getattr(block, "edx_video_id", "") or "").strip()
    if edx_video_id:
        sources.append(VideoDurationSource(canonical_edxval_url(edx_video_id), "edxval", edx_video_id=edx_video_id))

    for url in current_video_html5_urls(block):
        source_key = canonical_html5_url(url)
        if source_key:
            sources.append(VideoDurationSource(source_key, "html5", html5_url=str(url).strip()))

    return _dedupe_sources(sources)


def current_video_duration_source_keys(block: Any) -> list[str]:
    """Return stable source keys for the current video block."""

    return [source.source_key for source in current_video_duration_sources(block)]


def current_video_html5_urls(block: Any) -> list[str]:
    """Return non-YouTube direct video URLs from a video block."""

    urls = []
    source_values = _extract_url_values(_safe_getattr(block, "html5_sources", None))
    for attr in ("video_url", "videoSource", "source", "url"):
        source_values.extend(_extract_url_values(_safe_getattr(block, attr, None)))

    for source in source_values:
        source_value = str(source or "").strip()
        if not source_value or youtube_id_from_value(source_value):
            continue
        if _normalize_direct_video_url(source_value):
            urls.append(source_value)
    return list(dict.fromkeys(urls))


def parse_youtube_iso8601_duration(value: Any) -> int:
    """Parse a YouTube ISO 8601 duration into whole seconds."""

    if not value:
        return 0
    match = re.fullmatch(
        r"P(?:(?P<days>\d+(?:\.\d+)?)D)?"
        r"(?:T(?:(?P<hours>\d+(?:\.\d+)?)H)?"
        r"(?:(?P<minutes>\d+(?:\.\d+)?)M)?"
        r"(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?",
        str(value).strip(),
    )
    if not match:
        return 0
    seconds = (
        float(match.group("days") or 0) * 86400
        + float(match.group("hours") or 0) * 3600
        + float(match.group("minutes") or 0) * 60
        + float(match.group("seconds") or 0)
    )
    return int(math.ceil(seconds)) if seconds > 0 else 0


def sync_video_duration_metadata(
    block: Any,
    request: Any | None = None,
    fetcher: Callable[[str], int] | None = None,
    val_fetcher: Callable[[str], int] | None = None,
    html5_fetcher: Callable[[str], int] | None = None,
    force: bool = False,
) -> VideoDurationSyncResult:
    """Persist video duration metadata only when the saved source changes.

    The stored source key is a cache marker as well as the source identity. A
    matching key with a positive duration reuses cached metadata; a matching key
    with zero duration records a previous failed lookup and avoids retrying on
    every save. New or forced lookups try sources in platform priority order:
    YouTube, VAL, then direct HTML5/HLS/MP4 URLs.
    """

    sources = current_video_duration_sources(block)
    stored_url = str(_safe_getattr(block, "estimated_time_video_url", "") or "")
    stored_duration = _positive_int(_safe_getattr(block, "estimated_time_video_duration", 0))

    if not sources:
        changed = bool(stored_url or stored_duration)
        if changed:
            _set_metadata(block, "", 0)
        return VideoDurationSyncResult(
            skipped=True,
            metadata_changed=changed,
            reason="no-video-source",
        )

    cached_source = next((source for source in sources if source.source_key == stored_url), None)
    if cached_source and not force:
        if stored_duration > 0:
            return VideoDurationSyncResult(
                video_url=cached_source.source_key,
                source_key=cached_source.source_key,
                provider=cached_source.provider,
                youtube_id=cached_source.youtube_id,
                edx_video_id=cached_source.edx_video_id,
                html5_url=cached_source.html5_url,
                duration_seconds=stored_duration,
                cached=True,
                skipped=True,
                reason="cached",
            )
        return VideoDurationSyncResult(
            video_url=cached_source.source_key,
            source_key=cached_source.source_key,
            provider=cached_source.provider,
            youtube_id=cached_source.youtube_id,
            edx_video_id=cached_source.edx_video_id,
            html5_url=cached_source.html5_url,
            skipped=True,
            reason="previous-lookup-failed",
        )

    for source in sources:
        duration_seconds = _positive_int(_fetch_duration_for_source(source, request, fetcher, val_fetcher, html5_fetcher))
        if duration_seconds > 0:
            metadata_changed = stored_url != source.source_key or stored_duration != duration_seconds
            if metadata_changed:
                _set_metadata(block, source.source_key, duration_seconds)
            return VideoDurationSyncResult(
                video_url=source.source_key,
                source_key=source.source_key,
                provider=source.provider,
                youtube_id=source.youtube_id,
                edx_video_id=source.edx_video_id,
                html5_url=source.html5_url,
                duration_seconds=duration_seconds,
                lookup_triggered=True,
                metadata_changed=metadata_changed,
                reason="refreshed",
            )

    failed_source = sources[0]
    changed = stored_url != failed_source.source_key or stored_duration != 0
    if changed:
        _set_metadata(block, failed_source.source_key, 0)
    return VideoDurationSyncResult(
        video_url=failed_source.source_key,
        source_key=failed_source.source_key,
        provider=failed_source.provider,
        youtube_id=failed_source.youtube_id,
        edx_video_id=failed_source.edx_video_id,
        html5_url=failed_source.html5_url,
        lookup_triggered=True,
        metadata_changed=changed,
        failed=True,
        reason="duration-unavailable",
    )


def fetch_youtube_duration_seconds(youtube_id: str, request: Any | None = None) -> int:
    """Fetch a YouTube duration using the platform YouTube settings."""

    api_key = _setting("YOUTUBE_API_KEY", "")
    if not youtube_id or not api_key or api_key == "PUT_YOUR_API_KEY_HERE":
        log.warning("YouTube duration lookup skipped because video ID or API key is missing")
        return 0

    youtube_settings = _setting("YOUTUBE", {}) or {}
    metadata_url = _normalize_metadata_url(youtube_settings.get("METADATA_URL"))
    if not metadata_url:
        log.warning("YouTube duration lookup skipped because YOUTUBE['METADATA_URL'] is missing")
        return 0

    timeout = float(youtube_settings.get("TEST_TIMEOUT", 1500)) / 1000.0
    try:
        import requests

        response = requests.get(
            metadata_url,
            params={"id": youtube_id, "part": "contentDetails", "key": api_key},
            timeout=timeout,
            headers=_youtube_headers(request),
        )
    except Exception:
        log.exception("YouTube duration lookup failed for video %s", youtube_id)
        return 0

    if getattr(response, "status_code", None) != 200:
        log.warning("YouTube duration lookup failed for video %s with status %s", youtube_id, response.status_code)
        return 0

    try:
        payload = response.json()
    except ValueError:
        log.warning("YouTube duration lookup returned non-JSON response for video %s", youtube_id)
        return 0

    items = payload.get("items") or []
    if not items:
        log.warning("YouTube duration lookup returned no items for video %s", youtube_id)
        return 0
    return parse_youtube_iso8601_duration(((items[0] or {}).get("contentDetails") or {}).get("duration"))


def fetch_edxval_duration_seconds(edx_video_id: str) -> int:
    """Fetch a duration from Open edX VAL for CMS-uploaded videos."""

    cleaned_id = str(edx_video_id or "").strip()
    if not cleaned_id:
        return 0

    try:
        import edxval.api as edxval_api

        video_data = edxval_api.get_video_info(cleaned_id)
    except Exception:
        log.exception("VAL duration lookup failed for video %s", cleaned_id)
        return 0

    duration_seconds = _positive_int((video_data or {}).get("duration"))
    if duration_seconds <= 0:
        log.warning("VAL duration lookup returned no duration for video %s", cleaned_id)
    return duration_seconds


def fetch_html5_duration_seconds(url: str) -> int:
    """Fetch a direct video duration using bounded metadata reads."""

    normalized_url = _normalize_direct_video_url(url)
    if not normalized_url:
        return 0

    path = urlparse(normalized_url).path.lower()
    if path.endswith(".m3u8"):
        return fetch_hls_duration_seconds(url)
    if path.endswith(DIRECT_VIDEO_EXTENSIONS):
        return fetch_mp4_duration_seconds(url)

    return fetch_unknown_direct_video_duration_seconds(url)


def fetch_hls_duration_seconds(url: str) -> int:
    """Fetch an HLS manifest and sum EXTINF segment durations."""

    try:
        response = _requests_get_limited(url, max_bytes=DIRECT_VIDEO_MAX_BYTES)
    except Exception:
        log.exception("HLS duration lookup failed for %s", _normalize_direct_video_url(url))
        return 0

    if getattr(response, "status_code", None) not in (200, 206):
        log.warning(
            "HLS duration lookup failed for %s with status %s",
            _normalize_direct_video_url(url),
            getattr(response, "status_code", None),
        )
        return 0

    return _parse_hls_manifest_duration(_response_text(response))


def fetch_unknown_direct_video_duration_seconds(url: str) -> int:
    """Probe an extensionless direct video URL for HLS or MP4 metadata."""

    normalized_url = _normalize_direct_video_url(url)
    try:
        response = _requests_get_limited(
            url,
            headers={"Range": f"bytes=0-{DIRECT_VIDEO_RANGE_BYTES - 1}"},
            max_bytes=DIRECT_VIDEO_RANGE_BYTES,
        )
    except Exception:
        log.exception("Direct video duration lookup failed for %s", normalized_url)
        return 0

    if getattr(response, "status_code", None) not in (200, 206):
        log.warning(
            "Direct video duration lookup failed for %s with status %s",
            normalized_url,
            getattr(response, "status_code", None),
        )
        return 0

    content = _response_content(response)
    if _looks_like_hls_manifest(response, content):
        return _parse_hls_manifest_duration(_response_text(response))

    duration_seconds = parse_iso_bmff_duration_seconds(content)
    if duration_seconds > 0:
        return duration_seconds

    content_length = _content_length_from_response(response)
    if content_length <= DIRECT_VIDEO_RANGE_BYTES:
        log.warning("Direct video duration metadata was not found for %s", normalized_url)
        return 0

    start = max(0, content_length - DIRECT_VIDEO_RANGE_BYTES)
    try:
        tail = _requests_get_limited(
            url,
            headers={"Range": f"bytes={start}-{content_length - 1}"},
            max_bytes=DIRECT_VIDEO_RANGE_BYTES,
        )
    except Exception:
        log.exception("Direct video tail duration lookup failed for %s", normalized_url)
        return 0

    if getattr(tail, "status_code", None) not in (200, 206):
        return 0
    return parse_iso_bmff_duration_seconds(_response_content(tail))


def _parse_hls_manifest_duration(text: str) -> int:
    seconds = 0.0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("#EXTINF:"):
            continue
        value = line.split(":", 1)[1].split(",", 1)[0]
        try:
            seconds += float(value)
        except ValueError:
            continue
    return int(math.ceil(seconds)) if seconds > 0 else 0


def fetch_mp4_duration_seconds(url: str) -> int:
    """Fetch bounded MP4 metadata ranges and parse the mvhd duration."""

    normalized_url = _normalize_direct_video_url(url)
    try:
        head = _requests_get_limited(
            url,
            headers={"Range": f"bytes=0-{DIRECT_VIDEO_RANGE_BYTES - 1}"},
            max_bytes=DIRECT_VIDEO_RANGE_BYTES,
        )
    except Exception:
        log.exception("MP4 duration lookup failed for %s", normalized_url)
        return 0

    if getattr(head, "status_code", None) not in (200, 206):
        log.warning("MP4 duration lookup failed for %s with status %s", normalized_url, getattr(head, "status_code", None))
        return 0

    duration_seconds = parse_iso_bmff_duration_seconds(_response_content(head))
    if duration_seconds > 0:
        return duration_seconds

    content_length = _content_length_from_response(head)
    if content_length <= DIRECT_VIDEO_RANGE_BYTES:
        return 0

    start = max(0, content_length - DIRECT_VIDEO_RANGE_BYTES)
    try:
        tail = _requests_get_limited(
            url,
            headers={"Range": f"bytes={start}-{content_length - 1}"},
            max_bytes=DIRECT_VIDEO_RANGE_BYTES,
        )
    except Exception:
        log.exception("MP4 tail duration lookup failed for %s", normalized_url)
        return 0

    if getattr(tail, "status_code", None) not in (200, 206):
        return 0
    return parse_iso_bmff_duration_seconds(_response_content(tail))


def parse_iso_bmff_duration_seconds(data: bytes) -> int:
    """Parse MP4/MOV mvhd duration seconds from ISO BMFF bytes."""

    duration = _parse_mvhd_duration(data or b"")
    return int(math.ceil(duration)) if duration > 0 else 0


def _clean_youtube_id(value: Any) -> str:
    return str(value or "").strip().split("?", 1)[0].split("&", 1)[0]


def _positive_int(value: Any) -> int:
    try:
        number = int(math.ceil(float(value)))
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _set_metadata(block: Any, video_url: str, duration_seconds: int) -> None:
    block.estimated_time_video_url = video_url
    block.estimated_time_video_duration = duration_seconds


def _safe_getattr(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    try:
        return getattr(obj, name, default)
    except Exception:
        return default


def _current_video_youtube_id(block: Any) -> str:
    youtube_id = youtube_id_from_value(_safe_getattr(block, "youtube_id_1_0", ""), allow_plain_id=True)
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
    if youtube_id != OPEN_EDX_SAMPLE_YOUTUBE_ID:
        return False
    return bool(str(_safe_getattr(block, "edx_video_id", "") or "").strip() or current_video_html5_urls(block))


def _extract_url_values(value: Any) -> list[str]:
    """Return URL-like values from XBlock fields that may be nested or JSON."""

    if value is None:
        return []
    if isinstance(value, dict):
        urls = []
        for item in value.values():
            urls.extend(_extract_url_values(item))
        return urls
    if isinstance(value, (list, tuple, set)):
        urls = []
        for item in value:
            urls.extend(_extract_url_values(item))
        return urls

    raw_value = str(value or "").strip()
    if not raw_value:
        return []

    if raw_value[:1] in "[{":
        try:
            parsed_value = json.loads(raw_value)
        except ValueError:
            parsed_value = None
        if parsed_value is not None:
            return _extract_url_values(parsed_value)

    if _normalize_direct_video_url(raw_value) or youtube_id_from_value(raw_value):
        return [raw_value]

    return [match.rstrip("),]}") for match in URL_PATTERN.findall(raw_value)]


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
    seen = set()
    deduped = []
    for source in sources:
        if not source.source_key or source.source_key in seen:
            continue
        seen.add(source.source_key)
        deduped.append(source)
    return deduped


def _fetch_duration_for_source(
    source: VideoDurationSource,
    request: Any | None,
    fetcher: Callable[[str], int] | None,
    val_fetcher: Callable[[str], int] | None,
    html5_fetcher: Callable[[str], int] | None,
) -> int:
    if source.provider == "youtube":
        return fetcher(source.youtube_id) if fetcher is not None else fetch_youtube_duration_seconds(source.youtube_id, request)
    if source.provider == "edxval":
        return val_fetcher(source.edx_video_id) if val_fetcher is not None else fetch_edxval_duration_seconds(source.edx_video_id)
    if source.provider == "html5":
        return html5_fetcher(source.html5_url) if html5_fetcher is not None else fetch_html5_duration_seconds(source.html5_url)
    return 0


def _normalize_direct_video_url(value: Any) -> str:
    """Return a stable direct-video URL without query tokens or fragments."""

    raw_value = str(value or "").strip()
    if not raw_value:
        return ""
    if raw_value.startswith("//"):
        raw_value = f"https:{raw_value}"
    parsed = urlparse(raw_value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    netloc = parsed.netloc.lower()
    return urlunparse((parsed.scheme.lower(), netloc, parsed.path, "", "", ""))


def _requests_get_limited(
    url: str,
    headers: dict[str, str] | None = None,
    max_bytes: int = DIRECT_VIDEO_MAX_BYTES,
):
    """Stream at most ``max_bytes`` so metadata probes do not download videos."""

    import requests

    response = requests.get(
        url,
        timeout=DIRECT_VIDEO_TIMEOUT_SECONDS,
        headers=headers or {},
        stream=True,
    )
    if hasattr(response, "_estimated_time_limited_content"):
        return response
    if hasattr(response, "iter_content"):
        content = io.BytesIO()
        for chunk in response.iter_content(chunk_size=65536):
            if not chunk:
                continue
            remaining = max_bytes - content.tell()
            if remaining <= 0:
                break
            content.write(chunk[:remaining])
            if len(chunk) > remaining:
                break
        response._estimated_time_limited_content = content.getvalue()
    return response


def _response_content(response: Any) -> bytes:
    if hasattr(response, "_estimated_time_limited_content"):
        return response._estimated_time_limited_content
    content = getattr(response, "content", b"")
    if isinstance(content, str):
        return content.encode("utf-8", errors="replace")
    return bytes(content or b"")


def _response_text(response: Any) -> str:
    return _response_content(response).decode("utf-8", errors="replace")


def _content_type_from_response(response: Any) -> str:
    headers = getattr(response, "headers", {}) or {}
    return str(headers.get("Content-Type") or headers.get("content-type") or "").lower()


def _looks_like_hls_manifest(response: Any, content: bytes) -> bool:
    content_type = _content_type_from_response(response)
    if "mpegurl" in content_type or "vnd.apple.mpegurl" in content_type:
        return True
    return content.lstrip().startswith(b"#EXTM3U")


def _content_length_from_response(response: Any) -> int:
    headers = getattr(response, "headers", {}) or {}
    content_range = headers.get("Content-Range") or headers.get("content-range") or ""
    match = re.search(r"/(\d+)\s*$", str(content_range))
    if match:
        return int(match.group(1))
    try:
        return int(headers.get("Content-Length") or headers.get("content-length") or 0)
    except (TypeError, ValueError):
        return 0


def _parse_mvhd_duration(data: bytes, depth: int = 0) -> float:
    """Find an ISO BMFF movie-header duration in nested MP4 boxes."""

    if depth > 4:
        return 0.0
    for box_type, payload_start, payload_end in _iter_mp4_boxes(data):
        payload = data[payload_start:payload_end]
        if box_type == b"mvhd":
            return _duration_from_mvhd_payload(payload)
        if box_type in {b"moov", b"trak", b"mdia", b"minf", b"stbl"}:
            duration = _parse_mvhd_duration(payload, depth + 1)
            if duration > 0:
                return duration
    return 0.0


def _iter_mp4_boxes(data: bytes):
    """Yield MP4 boxes while resynchronizing after malformed size headers."""

    offset = 0
    data_length = len(data)
    while offset + 8 <= data_length:
        size = int.from_bytes(data[offset:offset + 4], "big")
        box_type = data[offset + 4:offset + 8]
        header_size = 8
        if size == 1:
            if offset + 16 > data_length:
                break
            size = int.from_bytes(data[offset + 8:offset + 16], "big")
            header_size = 16
        elif size == 0:
            size = data_length - offset
        if size < header_size or offset + size > data_length:
            offset += 1
            continue
        yield box_type, offset + header_size, offset + size
        offset += size


def _duration_from_mvhd_payload(payload: bytes) -> float:
    if len(payload) < 20:
        return 0.0
    version = payload[0]
    if version == 0:
        if len(payload) < 20:
            return 0.0
        timescale = int.from_bytes(payload[12:16], "big")
        duration = int.from_bytes(payload[16:20], "big")
    elif version == 1:
        if len(payload) < 32:
            return 0.0
        timescale = int.from_bytes(payload[20:24], "big")
        duration = int.from_bytes(payload[24:32], "big")
    else:
        return 0.0
    if timescale <= 0 or duration <= 0:
        return 0.0
    return duration / timescale


def _setting(name: str, default: Any = None) -> Any:
    if settings is None:
        return default
    try:
        return getattr(settings, name, default)
    except Exception:
        return default


def _youtube_headers(request: Any | None) -> dict[str, str]:
    if request is None:
        return {}
    referer = ""
    try:
        referer = request.META.get("HTTP_REFERER", "")
    except AttributeError:
        referer = getattr(request, "referer", "")
    return {"Referer": referer} if referer else {}


def _normalize_metadata_url(value: Any) -> str:
    metadata_url = str(value or "").strip()
    if metadata_url and "://" not in metadata_url:
        return f"https://{metadata_url}"
    return metadata_url
