"""XBlock fields for persisted estimated-time overrides."""

from __future__ import annotations

from xblock.fields import Boolean, Integer, Scope, String


class EstimatedTimeFieldsMixin:
    """Fields mixed into XBlocks by Tutor settings.

    ``estimated_time`` stores an author override as a whole number of minutes.
    Teak's installed XBlock field library does not provide ``RelativeTime``, so
    helpers convert this integer field to timedeltas at API/aggregation time.
    When ``override_estimated_time`` is false, backend helpers compute the
    effective estimate from child component defaults and expose that aggregate
    in API metadata.
    """

    estimated_time = Integer(
        default=1,
        display_name="Estimated time to complete in minutes",
        help="Hidden field used by the estimated-time plugin.",
        scope=Scope.settings,
    )
    override_estimated_time = Boolean(
        default=False,
        display_name="Override estimated time to complete",
        help="Hidden field used by the estimated-time plugin.",
        scope=Scope.settings,
    )
    show_estimated_time = Boolean(
        default=True,
        display_name="Display estimated time",
        help="Hidden field used by the estimated-time plugin.",
        scope=Scope.settings,
    )
    estimated_time_video_url = String(
        default="",
        display_name="Estimated-time video URL",
        help="Hidden field used by the estimated-time plugin.",
        scope=Scope.settings,
    )
    estimated_time_video_duration = Integer(
        default=0,
        display_name="Estimated-time video duration in seconds",
        help="Hidden field used by the estimated-time plugin.",
        scope=Scope.settings,
    )

    @property
    def non_editable_metadata_fields(self):
        non_editable_fields = list(super().non_editable_metadata_fields)
        for field_name in (
            "estimated_time",
            "override_estimated_time",
            "show_estimated_time",
            "estimated_time_video_url",
            "estimated_time_video_duration",
        ):
            field = self.fields.get(field_name)
            if field is not None and field not in non_editable_fields:
                non_editable_fields.append(field)
        return non_editable_fields
