"""Studio integration points."""

from __future__ import annotations

ESTIMATED_TIME_FIELD_NAMES = {
    "estimated_time",
    "override_estimated_time",
    "show_estimated_time",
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
