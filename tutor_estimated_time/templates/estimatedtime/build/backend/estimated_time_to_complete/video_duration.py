"""YouTube duration lookup and persisted video estimate metadata."""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

try:
    from django.conf import settings
except Exception:  # pragma: no cover - importable in tests without Django.
    settings = None


log = logging.getLogger(__name__)

YOUTUBE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass
class VideoDurationSyncResult:
    """Outcome of checking and optionally refreshing one video duration."""

    video_url: str = ""
    youtube_id: str = ""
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
            "youtube_id": self.youtube_id,
            "duration_seconds": self.duration_seconds,
            "lookup_triggered": self.lookup_triggered,
            "metadata_written": self.metadata_written,
            "cached": self.cached,
            "skipped": self.skipped,
            "failed": self.failed,
            "reason": self.reason,
        }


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


def current_video_youtube_url(block: Any) -> str:
    """Return the current saved YouTube source for a video block."""

    youtube_id = youtube_id_from_value(_safe_getattr(block, "youtube_id_1_0", ""), allow_plain_id=True)
    if youtube_id:
        return canonical_youtube_url(youtube_id)

    for attr in ("video_url", "videoSource", "source", "url"):
        youtube_id = youtube_id_from_value(_safe_getattr(block, attr, ""))
        if youtube_id:
            return canonical_youtube_url(youtube_id)

    html5_sources = _safe_getattr(block, "html5_sources", None) or []
    if isinstance(html5_sources, str):
        html5_sources = [html5_sources]
    for source in html5_sources:
        youtube_id = youtube_id_from_value(source)
        if youtube_id:
            return canonical_youtube_url(youtube_id)

    return ""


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
    force: bool = False,
) -> VideoDurationSyncResult:
    """Persist YouTube duration metadata only when the saved source changes."""

    video_url = current_video_youtube_url(block)
    stored_url = str(_safe_getattr(block, "estimated_time_video_url", "") or "")
    stored_duration = _positive_int(_safe_getattr(block, "estimated_time_video_duration", 0))

    if not video_url:
        changed = bool(stored_url or stored_duration)
        if changed:
            _set_metadata(block, "", 0)
        return VideoDurationSyncResult(
            skipped=True,
            metadata_changed=changed,
            reason="no-youtube-url",
        )

    youtube_id = youtube_id_from_value(video_url)
    if stored_url == video_url and not force:
        if stored_duration > 0:
            return VideoDurationSyncResult(
                video_url=video_url,
                youtube_id=youtube_id,
                duration_seconds=stored_duration,
                cached=True,
                skipped=True,
                reason="cached",
            )
        return VideoDurationSyncResult(
            video_url=video_url,
            youtube_id=youtube_id,
            skipped=True,
            reason="previous-lookup-failed",
        )

    duration_seconds = _positive_int(
        fetcher(youtube_id) if fetcher is not None else fetch_youtube_duration_seconds(youtube_id, request)
    )
    if duration_seconds > 0:
        _set_metadata(block, video_url, duration_seconds)
        return VideoDurationSyncResult(
            video_url=video_url,
            youtube_id=youtube_id,
            duration_seconds=duration_seconds,
            lookup_triggered=True,
            metadata_changed=True,
            reason="refreshed",
        )

    changed = stored_url != video_url or stored_duration != 0
    if changed:
        _set_metadata(block, video_url, 0)
    return VideoDurationSyncResult(
        video_url=video_url,
        youtube_id=youtube_id,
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
    try:
        return getattr(obj, name, default)
    except Exception:
        return default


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
