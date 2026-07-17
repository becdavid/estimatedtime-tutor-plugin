"""Estimate calculation helpers for Open edX blocks."""

from __future__ import annotations

import math
import re
from datetime import timedelta
from html import unescape
from typing import Any, Iterable

try:
    from django.conf import settings
except Exception:  # pragma: no cover - importable in tests without Django.
    settings = None

from .video_duration import current_video_duration_source_keys

DEFAULT_CONFIG = {
    "default_minutes": 1,
    "default_minutes_by_block_type": {
        "drag-and-drop-v2": 5,
        "discussion": 2,
        "html": 2,
        "lti": 5,
        "lti_consumer": 5,
        "openassessment": 10,
        "problem": 3,
        "video": 5,
    },
    "html_words_per_minute": 265,
    "html_image_seconds_start": 12,
    "html_image_seconds_min": 3,
    "max_override_minutes": 600,
    "outline_cache_timeout_seconds": 300,
    "show_to_learners": True,
}

CONTAINER_BLOCK_TYPES = {
    "course",
    "chapter",
    "library_content",
    "sequential",
    "split_test",
    "vertical",
}

ESTIMATE_FIELD_NAMES = (
    "estimated_time",
    "estimated_time_minutes",
    "default_estimated_time",
    "default_estimated_time_minutes",
    "override_estimated_time",
    "show_estimated_time",
    "estimatedTime",
    "estimatedTimeMinutes",
    "defaultEstimatedTime",
    "defaultEstimatedTimeMinutes",
    "overrideEstimatedTime",
    "showEstimatedTime",
)

RAW_ESTIMATE_FIELD_NAMES = (
    "estimated_time",
    "override_estimated_time",
    "show_estimated_time",
    "estimated_time_video_url",
    "estimated_time_video_duration",
    "youtube_id_1_0",
    "edx_video_id",
    "html5_sources",
)


def get_config() -> dict[str, Any]:
    """Return operator-configurable estimate settings with defaults merged."""

    configured = {}
    if settings is not None:
        try:
            configured = getattr(settings, "ESTIMATED_TIME_TO_COMPLETE", {}) or {}
        except Exception:
            configured = {}

    config = DEFAULT_CONFIG.copy()
    config["default_minutes_by_block_type"] = {
        **DEFAULT_CONFIG["default_minutes_by_block_type"],
        **(configured.get("default_minutes_by_block_type") or {}),
    }
    for key, value in configured.items():
        if key != "default_minutes_by_block_type":
            config[key] = value
    return config


def block_type(block: Any) -> str:
    """Best-effort Open edX/XBlock type extraction."""

    explicit = _safe_getattr(block, "category", None) or _safe_getattr(block, "block_type", None)
    if explicit:
        return str(explicit)
    scope_ids = _safe_getattr(block, "scope_ids", None)
    scoped_type = _safe_getattr(scope_ids, "block_type", None)
    return str(scoped_type or "")


def _block_cache_key(block: Any) -> tuple[str, str | int]:
    """Return a stable cache key for a block within one request."""

    for attr in ("location", "usage_key", "block_key"):
        value = _safe_getattr(block, attr, None)
        if value:
            return ("usage", str(value))

    scope_ids = _safe_getattr(block, "scope_ids", None)
    if scope_ids is not None:
        for attr in ("usage_id", "def_id"):
            value = _safe_getattr(scope_ids, attr, None)
            if value:
                return ("scope", str(value))

    return ("object", id(block))


def _raw_field_value(block: Any, name: str, default: Any = None) -> Any:
    """Best-effort read of raw XBlock field data after descriptor parse errors."""

    for attr in ("_field_data", "_bound_field_data"):
        try:
            field_data = object.__getattribute__(block, attr)
        except Exception:
            field_data = None
        if field_data is None:
            continue
        getter = getattr(field_data, "get", None)
        if callable(getter):
            try:
                return getter(block, name)
            except Exception:
                pass
    return default


def _safe_getattr(obj: Any, name: str, default: Any = None) -> Any:
    """Read an attribute without letting legacy XBlock field values crash APIs."""

    if obj is None:
        return default
    try:
        return getattr(obj, name, default)
    except (TypeError, ValueError):
        return _raw_field_value(obj, name, default)


def _children_from_block(block: Any) -> list[Any]:
    getter = _safe_getattr(block, "get_children", None)
    if callable(getter):
        try:
            return list(getter() or [])
        except Exception:
            return []
    return list(_safe_getattr(block, "children", None) or [])


def _parse_colon_duration(value: str) -> timedelta | None:
    """Parse legacy HH:MM:SS or MM:SS duration strings."""

    parts = value.strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    if any(number < 0 for number in numbers):
        return None
    if len(numbers) == 2:
        minutes, seconds = numbers
        hours = 0
    else:
        hours, minutes, seconds = numbers
    if minutes >= 60 or seconds >= 60:
        return None
    return seconds_to_delta((hours * 3600) + (minutes * 60) + seconds)


def minutes_to_delta(minutes: int | float) -> timedelta:
    return timedelta(minutes=max(0, int(minutes)))


def seconds_to_delta(seconds: int | float) -> timedelta:
    return timedelta(seconds=max(0, int(math.ceil(float(seconds)))))


def to_timedelta(value: Any) -> timedelta:
    if isinstance(value, timedelta):
        return value
    if value is None:
        return timedelta()
    if isinstance(value, (int, float)):
        return seconds_to_delta(value)
    if isinstance(value, str):
        if ":" in value:
            parsed = _parse_colon_duration(value)
            if parsed is not None:
                return parsed
        try:
            return seconds_to_delta(float(value))
        except ValueError:
            pass
    return timedelta()


def to_seconds(value: Any) -> int:
    return int(math.ceil(to_timedelta(value).total_seconds()))


def display_minutes(value: Any) -> int:
    seconds = to_seconds(value)
    return int(math.ceil(seconds / 60.0)) if seconds > 0 else 0


def display_delta(value: Any) -> timedelta:
    """Return the whole-minute duration represented by the public display value."""

    return minutes_to_delta(display_minutes(value))


def format_duration(value: Any) -> str:
    """Serialize a duration as HH:MM:SS for API metadata."""

    seconds = to_seconds(value)
    hours, remainder = divmod(seconds, 3600)
    minutes, remaining_seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{remaining_seconds:02d}"


def duration_payload(
    effective: Any,
    default: Any,
    override_estimated_time: bool = False,
    show_estimated_time: bool = True,
) -> dict[str, Any]:
    """Build the public API duration metadata contract.

    Both snake_case and camelCase keys are emitted because Open edX APIs and
    MFEs do not use one naming convention consistently across these surfaces.
    """

    payload = {
        "estimated_time": format_duration(effective),
        "estimated_time_minutes": display_minutes(effective),
        "default_estimated_time": format_duration(default),
        "default_estimated_time_minutes": display_minutes(default),
        "override_estimated_time": bool(override_estimated_time),
        "show_estimated_time": bool(show_estimated_time),
    }
    payload.update(
        {
            "estimatedTime": payload["estimated_time"],
            "estimatedTimeMinutes": payload["estimated_time_minutes"],
            "defaultEstimatedTime": payload["default_estimated_time"],
            "defaultEstimatedTimeMinutes": payload["default_estimated_time_minutes"],
            "overrideEstimatedTime": payload["override_estimated_time"],
            "showEstimatedTime": payload["show_estimated_time"],
        }
    )
    return payload


def _default_delta(block: Any | None, config: dict[str, Any]) -> timedelta:
    default_minutes = int(config["default_minutes"])
    if block is not None:
        default_minutes = int(
            config["default_minutes_by_block_type"].get(block_type(block), default_minutes)
        )
    return minutes_to_delta(default_minutes)


def default_delta(block: Any | None = None) -> timedelta:
    return EstimateContext().default_delta(block)


def _html_from_block(block: Any) -> str:
    for attr in ("data", "html", "content"):
        value = _safe_getattr(block, attr, None)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _html_reading_delta(block: Any, config: dict[str, Any] | None = None) -> timedelta | None:
    """Estimate HTML reading time from text plus diminishing image attention."""

    html = _html_from_block(block)
    if not html:
        return None

    config = config or get_config()
    text = re.sub(r"<[^>]+>", " ", html)
    text = unescape(text)
    word_count = len(re.findall(r"\b[\w'-]+\b", text))
    words_per_minute = max(1, int(config["html_words_per_minute"]))
    seconds = (word_count / words_per_minute) * 60

    image_count = len(re.findall(r"<img\b", html, flags=re.IGNORECASE))
    image_seconds = int(config["html_image_seconds_start"])
    minimum_image_seconds = int(config["html_image_seconds_min"])
    for index in range(image_count):
        seconds += max(minimum_image_seconds, image_seconds - index)

    if seconds <= 0:
        return None
    return seconds_to_delta(seconds)


def _video_delta(block: Any) -> timedelta | None:
    """Return the best available video runtime before using configured defaults."""

    stored_delta = _stored_estimated_time_video_delta(block)
    if stored_delta is not None:
        return stored_delta

    for attr in ("duration", "estimated_duration", "video_duration"):
        value = _safe_getattr(block, attr, None)
        if value:
            delta = to_timedelta(value)
            if delta.total_seconds() > 0:
                return delta

    start = _safe_getattr(block, "start_time", None)
    end = _safe_getattr(block, "end_time", None)
    if start is not None and end is not None:
        seconds = to_seconds(end) - to_seconds(start)
        if seconds > 0:
            return seconds_to_delta(seconds)
    return None


def _stored_estimated_time_video_delta(block: Any) -> timedelta | None:
    """Use cached video metadata only when it still matches the current source."""

    stored_url = str(_safe_getattr(block, "estimated_time_video_url", "") or "")
    if not stored_url or stored_url not in current_video_duration_source_keys(block):
        return None

    duration_seconds = to_seconds(_safe_getattr(block, "estimated_time_video_duration", 0))
    if duration_seconds <= 0:
        return None
    return seconds_to_delta(duration_seconds)


def _component_default_estimate(block: Any, config: dict[str, Any]) -> timedelta:
    """Default estimate for a leaf component."""

    category = block_type(block)
    if category == "html":
        return _html_reading_delta(block, config) or _default_delta(block, config)
    if category == "video":
        return _video_delta(block) or _default_delta(block, config)
    return _default_delta(block, config)


class EstimateContext:
    """Request-scoped memoizer for estimated-time calculations."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or get_config()
        self._children_cache: dict[tuple[str, str | int], list[Any]] = {}
        self._container_cache: dict[tuple[str, str | int], bool] = {}
        self._component_default_cache: dict[tuple[str, str | int], timedelta] = {}
        self._aggregated_default_cache: dict[tuple[str, str | int], timedelta] = {}
        self._effective_cache: dict[tuple[str, str | int], timedelta] = {}
        self._payload_cache: dict[tuple[str, str | int], dict[str, Any]] = {}

    def key(self, block: Any) -> tuple[str, str | int]:
        return _block_cache_key(block)

    def children(self, block: Any) -> list[Any]:
        key = self.key(block)
        if key not in self._children_cache:
            self._children_cache[key] = _children_from_block(block)
        return self._children_cache[key]

    def is_container(self, block: Any) -> bool:
        key = self.key(block)
        if key not in self._container_cache:
            self._container_cache[key] = block_type(block) in CONTAINER_BLOCK_TYPES or bool(
                self.children(block)
            )
        return self._container_cache[key]

    def default_delta(self, block: Any | None = None) -> timedelta:
        return _default_delta(block, self.config)

    def component_default_estimate(self, block: Any) -> timedelta:
        key = self.key(block)
        if key not in self._component_default_cache:
            self._component_default_cache[key] = _component_default_estimate(block, self.config)
        return self._component_default_cache[key]

    def aggregated_default_estimate(self, block: Any) -> timedelta:
        """Aggregate child estimates, ignoring the block's own override flag."""

        key = self.key(block)
        if key in self._aggregated_default_cache:
            return self._aggregated_default_cache[key]

        block_children = self.children(block)
        if not block_children:
            total = self.component_default_estimate(block)
        else:
            total = timedelta()
            for child in block_children:
                if self.is_container(child):
                    total += display_delta(self.effective_estimate(child))
                else:
                    total += self.component_default_estimate(child)
            total = total or self.default_delta(block)

        self._aggregated_default_cache[key] = total
        return total

    def effective_estimate(self, block: Any) -> timedelta:
        """Return override when set; otherwise return aggregate/default estimate."""

        key = self.key(block)
        if key in self._effective_cache:
            return self._effective_cache[key]

        override = override_estimate(block)
        if override is not None:
            total = override
        elif self.is_container(block):
            total = self.aggregated_default_estimate(block)
        else:
            total = self.component_default_estimate(block)

        self._effective_cache[key] = total
        return total

    def estimate_payload(self, block: Any) -> dict[str, Any]:
        key = self.key(block)
        if key not in self._payload_cache:
            default = (
                self.aggregated_default_estimate(block)
                if self.is_container(block)
                else self.component_default_estimate(block)
            )
            effective = self.effective_estimate(block)
            show_estimated_time = bool(self.config.get("show_to_learners", True)) and bool(
                _safe_getattr(block, "show_estimated_time", True)
            )
            payload = duration_payload(
                effective,
                default,
                _safe_getattr(block, "override_estimated_time", False),
                show_estimated_time,
            )
            self._payload_cache[key] = payload
        return dict(self._payload_cache[key])


def is_container(block: Any) -> bool:
    return EstimateContext().is_container(block)


def children(block: Any) -> Iterable[Any]:
    return EstimateContext().children(block)


def component_default_estimate(block: Any) -> timedelta:
    return EstimateContext().component_default_estimate(block)


def aggregated_default_estimate(block: Any) -> timedelta:
    return EstimateContext().aggregated_default_estimate(block)


def override_estimate(block: Any) -> timedelta | None:
    if not _safe_getattr(block, "override_estimated_time", False):
        return None
    value = stored_override_delta(_safe_getattr(block, "estimated_time", None))
    return value if value.total_seconds() > 0 else None


def stored_override_delta(value: Any) -> timedelta:
    """Convert the persisted XBlock override field to a duration.

    The XBlock mixin stores override values as integer minutes because
    ``RelativeTime`` is not available in Teak's XBlock field package. Timedelta
    values are still accepted here to keep helper tests and any previously
    materialized values tolerant.
    """

    if isinstance(value, timedelta):
        return value
    if isinstance(value, str) and ":" in value:
        parsed = _parse_colon_duration(value)
        if parsed is not None:
            return parsed
    try:
        return minutes_to_delta(int(value))
    except (TypeError, ValueError):
        return timedelta()


def effective_estimate(block: Any) -> timedelta:
    return EstimateContext().effective_estimate(block)


def estimate_payload(block: Any) -> dict[str, Any]:
    return EstimateContext().estimate_payload(block)


def course_estimate(course_block: Any) -> timedelta:
    return EstimateContext().effective_estimate(course_block)


def _serialized_block_type(block_data: dict[str, Any]) -> str:
    return str(block_data.get("type") or block_data.get("category") or "")


def _serialized_default_estimate(block_data: dict[str, Any], config: dict[str, Any]) -> timedelta:
    """Return a component default from serialized outline data."""

    if _serialized_block_type(block_data) == "video":
        video_delta = _serialized_video_delta(block_data)
        if video_delta is not None:
            return video_delta

    default_minutes = int(
        config["default_minutes_by_block_type"].get(
            _serialized_block_type(block_data),
            config["default_minutes"],
        )
    )
    return minutes_to_delta(default_minutes)


def _serialized_video_delta(block_data: dict[str, Any]) -> timedelta | None:
    """Read video runtime from serialized metadata without loading the XBlock."""

    stored_url = str(block_data.get("estimated_time_video_url") or "")
    if stored_url and stored_url in current_video_duration_source_keys(block_data):
        duration_seconds = to_seconds(block_data.get("estimated_time_video_duration"))
        if duration_seconds > 0:
            return seconds_to_delta(duration_seconds)

    for field_name in ("duration", "estimated_duration", "video_duration"):
        duration_seconds = to_seconds(block_data.get(field_name))
        if duration_seconds > 0:
            return seconds_to_delta(duration_seconds)
    if block_data.get("start_time") is not None and block_data.get("end_time") is not None:
        seconds = to_seconds(block_data.get("end_time")) - to_seconds(block_data.get("start_time"))
        if seconds > 0:
            return seconds_to_delta(seconds)
    return None


def _serialized_override_estimate(block_data: dict[str, Any]) -> timedelta | None:
    if not block_data.get("override_estimated_time"):
        return None
    value = stored_override_delta(block_data.get("estimated_time"))
    return value if value.total_seconds() > 0 else None


def _serialized_is_container(block_data: dict[str, Any]) -> bool:
    return _serialized_block_type(block_data) in CONTAINER_BLOCK_TYPES or bool(
        block_data.get("children")
    )


def estimate_serialized_block_tree(
    block_data: dict[str, Any],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Annotate a serialized course-outline tree in one bottom-up pass.

    This is intentionally based on already-serialized block metadata to avoid
    instantiating every XBlock while rendering LMS outlines.
    """

    config = config or get_config()

    def annotate(node: dict[str, Any]) -> tuple[timedelta, timedelta]:
        child_totals = [
            (child, *annotate(child))
            for child in node.get("children", []) or []
            if isinstance(child, dict)
        ]
        if child_totals:
            default = sum(
                (
                    display_delta(effective) if _serialized_is_container(child) else effective
                    for child, effective, _default in child_totals
                ),
                timedelta(),
            )
        else:
            default = _serialized_default_estimate(node, config)

        override = _serialized_override_estimate(node)
        effective = override or default
        show_estimated_time = bool(config.get("show_to_learners", True)) and bool(
            node.get("show_estimated_time", True)
        )
        node.update(
            duration_payload(
                effective,
                default,
                bool(node.get("override_estimated_time", False)),
                show_estimated_time,
            )
        )
        return effective, default

    annotate(block_data)
    return block_data
