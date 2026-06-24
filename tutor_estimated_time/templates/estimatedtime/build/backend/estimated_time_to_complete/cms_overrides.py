"""Studio integration points."""

from __future__ import annotations

import logging
from functools import wraps


log = logging.getLogger(__name__)

ESTIMATED_TIME_FIELD_NAMES = {
    "estimated_time",
    "override_estimated_time",
    "show_estimated_time",
    "estimated_time_video_url",
    "estimated_time_video_duration",
}


def create_xblock_info(default_create_xblock_info, xblock, *args, **kwargs):
    """Return Studio XBlock metadata without global estimate aggregation.

    Tutor renders this callable into ``OVERRIDE_CREATE_XBLOCK_INFO``. The
    authoring sidebar editor reads estimates through the dedicated unit API, so
    the global course index should not recursively aggregate estimates for every
    block in Studio.
    """

    return default_create_xblock_info(xblock, *args, **kwargs)


def patch_course_metadata_fetch_all():
    """Hide plugin storage fields from Studio advanced settings."""

    try:
        from cms.djangoapps.models.settings.course_metadata import CourseMetadata
    except Exception:
        return

    original = getattr(CourseMetadata, "fetch_all", None)
    if not original or getattr(original, "_estimated_time_patched", False):
        return

    @classmethod
    def fetch_all(cls, block, filter_fields=None):
        filtered_fields = filter_fields
        if filter_fields is None:
            filtered_fields = [
                field.name
                for field in block.fields.values()
                if field.name not in ESTIMATED_TIME_FIELD_NAMES
            ]
        else:
            filtered_fields = [
                field_name
                for field_name in filter_fields
                if field_name not in ESTIMATED_TIME_FIELD_NAMES
            ]
        if not filtered_fields:
            return {}
        return original(block, filter_fields=filtered_fields)

    fetch_all._estimated_time_patched = True
    CourseMetadata.fetch_all = fetch_all


def patch_video_duration_save_hook():
    """Refresh cached YouTube duration metadata during Studio video saves."""

    try:
        from xmodule.video_block.video_block import VideoBlock
    except Exception:
        return

    original = getattr(VideoBlock, "editor_saved", None)
    if not original or getattr(original, "_estimated_time_video_duration_patched", False):
        return

    @wraps(original)
    def editor_saved(self, user, old_metadata, old_content):
        result = original(self, user, old_metadata, old_content)
        try:
            from .cache import invalidate_course_outline_cache
            from .video_duration import sync_video_duration_metadata

            sync_result = sync_video_duration_metadata(self)
            log.info(
                "Estimated-time video duration sync block=%s url=%s duration=%s "
                "lookup_triggered=%s cached=%s skipped=%s failed=%s metadata_changed=%s reason=%s",
                _block_id(self),
                sync_result.video_url,
                sync_result.duration_seconds,
                sync_result.lookup_triggered,
                sync_result.cached,
                sync_result.skipped,
                sync_result.failed,
                sync_result.metadata_changed,
                sync_result.reason,
            )
            if sync_result.metadata_changed:
                course_key = getattr(getattr(self, "location", None), "course_key", None)
                if course_key is not None:
                    invalidate_course_outline_cache(course_key)
        except Exception:
            log.exception("Failed to refresh estimated-time video duration during Studio save")
        return result

    editor_saved._estimated_time_video_duration_patched = True
    VideoBlock.editor_saved = editor_saved


def _block_id(block):
    for attr in ("location", "usage_key", "block_key"):
        value = getattr(block, attr, None)
        if value:
            return str(value)
    return repr(block)
