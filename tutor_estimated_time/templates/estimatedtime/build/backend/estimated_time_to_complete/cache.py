"""Shared estimated-time cache helpers."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from django.core.cache import cache

from .estimates import get_config


def course_outline_cache_key(course_key: Any) -> str:
    """Return the cache key used for course outline estimate payloads."""

    config_fingerprint = hashlib.sha256(
        json.dumps(get_config(), sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()[:16]
    return f"estimated-time:outline:{course_key}:{config_fingerprint}"


def invalidate_course_outline_cache(course_key: Any) -> None:
    """Delete cached course outline estimates after persisted metadata changes."""

    cache.delete(course_outline_cache_key(course_key))
