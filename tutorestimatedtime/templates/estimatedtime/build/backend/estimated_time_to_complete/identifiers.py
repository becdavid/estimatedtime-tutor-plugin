"""Shared block identifier helpers."""

from __future__ import annotations

from typing import Any


def block_id(block: Any, fallback: str = "") -> str:
    """Return the first stable Open edX block identifier available."""

    for attr in ("location", "usage_key", "block_key"):
        value = getattr(block, attr, None)
        if value:
            return str(value)
    return fallback
