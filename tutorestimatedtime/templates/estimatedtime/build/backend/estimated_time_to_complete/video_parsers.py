"""Pure parsers for external video duration metadata."""

from __future__ import annotations

import math
import re
from typing import Any, Iterator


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


def parse_hls_manifest_duration(text: str) -> int:
    """Sum HLS EXTINF segment durations into whole seconds."""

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


def parse_iso_bmff_duration_seconds(data: bytes) -> int:
    """Parse MP4/MOV movie-header duration seconds from ISO BMFF bytes."""

    duration = _parse_mvhd_duration(data or b"")
    return int(math.ceil(duration)) if duration > 0 else 0


def _parse_mvhd_duration(data: bytes, depth: int = 0) -> float:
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


def _iter_mp4_boxes(data: bytes) -> Iterator[tuple[bytes, int, int]]:
    offset = 0
    data_length = len(data)
    while offset + 8 <= data_length:
        size = int.from_bytes(data[offset : offset + 4], "big")
        box_type = data[offset + 4 : offset + 8]
        header_size = 8
        if size == 1:
            if offset + 16 > data_length:
                break
            size = int.from_bytes(data[offset + 8 : offset + 16], "big")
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
