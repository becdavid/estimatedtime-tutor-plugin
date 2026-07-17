"""Studio REST API for unit estimate overrides."""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from common.djangoapps.student.auth import has_studio_write_access
from django.core.cache import cache
from opaque_keys.edx.keys import CourseKey, UsageKey
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from xmodule.modulestore.django import modulestore

from .cache import course_outline_cache_key, invalidate_course_outline_cache
from .estimates import (
    EstimateContext,
    _safe_getattr,
    aggregated_default_estimate,
    display_minutes,
    get_config,
)
from .identifiers import block_id as _block_id
from .video_duration import sync_video_duration_metadata


def _usage_key(value: str):
    try:
        return UsageKey.from_string(unquote(value))
    except Exception:
        return None


def _course_key(value: str):
    try:
        return CourseKey.from_string(unquote(value))
    except Exception:
        return None


def _course_outline_payload(course: Any, course_key: Any) -> dict[str, Any]:
    """Build the course-wide estimate map consumed after the LMS outline loads."""

    context = EstimateContext()
    blocks = {}
    visited = set()

    def visit(block):
        context_key = context.key(block)
        if context_key in visited:
            return
        visited.add(context_key)
        block_payload = context.estimate_payload(block)
        block_key = _block_id(block)
        if block_key:
            blocks[block_key] = block_payload
        for child in context.children(block):
            visit(child)

    visit(course)
    course_payload = context.estimate_payload(course)
    blocks[str(course_key)] = course_payload
    return {
        "course_id": str(course_key),
        "blocks": blocks,
        **course_payload,
    }


def _has_course_access(user: Any, course: Any) -> bool:
    """Return whether a learner may load the course, tolerating LMS import gaps."""

    try:
        from lms.djangoapps.courseware.access import has_access
    except Exception:
        return True
    try:
        return bool(has_access(user, "load", course))
    except Exception:
        return False


class CourseOutlineEstimateView(APIView):
    """Return a cached course estimate map outside the critical outline path."""

    permission_classes = [IsAuthenticated]

    def get(self, request, course_key_string: str):
        course_key = _course_key(course_key_string)
        if course_key is None:
            return Response({"detail": "Invalid course key."}, status=status.HTTP_400_BAD_REQUEST)

        cache_key = course_outline_cache_key(course_key)
        cached_payload = cache.get(cache_key)
        if cached_payload is not None:
            return Response(cached_payload)

        try:
            course = modulestore().get_course(course_key)
        except Exception:
            course = None
        if course is None:
            return Response({"detail": "Course not found."}, status=status.HTTP_404_NOT_FOUND)

        if not _has_course_access(request.user, course):
            return Response(
                {"detail": "Course access is required."}, status=status.HTTP_403_FORBIDDEN
            )

        payload = _course_outline_payload(course, course_key)
        timeout = int(get_config().get("outline_cache_timeout_seconds", 300))
        if timeout > 0:
            cache.set(cache_key, payload, timeout=timeout)
        return Response(payload)


class VideoDurationView(APIView):
    """Refresh a video block's cached estimated-time duration metadata."""

    permission_classes = [IsAuthenticated]

    def _get_video(self, request, usage_key_string: str):
        usage_key = _usage_key(usage_key_string)
        if usage_key is None:
            return None, Response(
                {"detail": "Invalid usage key."}, status=status.HTTP_400_BAD_REQUEST
            )

        if not has_studio_write_access(request.user, usage_key.course_key):
            return None, Response(
                {"detail": "Studio write access is required."}, status=status.HTTP_403_FORBIDDEN
            )

        try:
            video = modulestore().get_item(usage_key)
        except Exception:
            return None, Response({"detail": "Video not found."}, status=status.HTTP_404_NOT_FOUND)

        if _safe_getattr(video, "category", None) != "video":
            return None, Response(
                {"detail": "Estimated-time video duration sync is only supported for videos."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return video, None

    def post(self, request, usage_key_string: str):
        video, error = self._get_video(request, usage_key_string)
        if error:
            return error

        result = sync_video_duration_metadata(video, request=request)
        if result.metadata_changed:
            modulestore().update_item(video, request.user.id)
            video_course_key = getattr(getattr(video, "location", None), "course_key", None)
            if video_course_key is not None:
                invalidate_course_outline_cache(video_course_key)
        return Response(result.payload())


class UnitEstimateView(APIView):
    """Read and update a vertical block's explicit estimated-time override."""

    permission_classes = [IsAuthenticated]

    def _get_unit(self, request, usage_key_string: str):
        usage_key = _usage_key(usage_key_string)
        if usage_key is None:
            return None, Response(
                {"detail": "Invalid usage key."}, status=status.HTTP_400_BAD_REQUEST
            )

        if not has_studio_write_access(request.user, usage_key.course_key):
            return None, Response(
                {"detail": "Studio write access is required."}, status=status.HTTP_403_FORBIDDEN
            )

        try:
            unit = modulestore().get_item(usage_key)
        except Exception:
            return None, Response({"detail": "Unit not found."}, status=status.HTTP_404_NOT_FOUND)

        if _safe_getattr(unit, "category", None) != "vertical":
            return None, Response(
                {"detail": "Estimated-time overrides are only supported for units."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return unit, None

    def get(self, request, usage_key_string: str):
        unit, error = self._get_unit(request, usage_key_string)
        if error:
            return error
        return Response(self._unit_response(unit))

    def patch(self, request, usage_key_string: str):
        unit, error = self._get_unit(request, usage_key_string)
        if error:
            return error

        if (
            "override_estimated_time_minutes" not in request.data
            and "show_estimated_time" not in request.data
        ):
            return Response(
                {"detail": "No estimated-time settings were provided."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if "show_estimated_time" in request.data:
            raw_show_estimated_time = request.data.get("show_estimated_time")
            if not isinstance(raw_show_estimated_time, bool):
                return Response(
                    {"show_estimated_time": "Enter true or false."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            unit.show_estimated_time = raw_show_estimated_time

        if "override_estimated_time_minutes" in request.data:
            raw_minutes = request.data.get("override_estimated_time_minutes")
            if raw_minutes is None:
                unit.override_estimated_time = False
                unit.estimated_time = display_minutes(aggregated_default_estimate(unit))
            else:
                try:
                    minutes = int(raw_minutes)
                except (TypeError, ValueError):
                    return Response(
                        {"override_estimated_time_minutes": "Enter a whole number of minutes."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                max_minutes = int(get_config()["max_override_minutes"])
                if minutes < 1 or minutes > max_minutes:
                    return Response(
                        {
                            "override_estimated_time_minutes": (
                                f"Enter a value between 1 and {max_minutes} minutes."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                unit.override_estimated_time = True
                unit.estimated_time = minutes

        modulestore().update_item(unit, request.user.id)
        unit_course_key = getattr(getattr(unit, "location", None), "course_key", None)
        if unit_course_key is not None:
            invalidate_course_outline_cache(unit_course_key)
        return Response(self._unit_response(unit))

    def _unit_response(self, unit: Any) -> dict[str, Any]:
        context = EstimateContext()
        payload = context.estimate_payload(unit)
        payload.update(
            {
                "unit_id": str(_safe_getattr(unit, "location", "")),
                "unit_title": _safe_getattr(unit, "display_name", "")
                or _safe_getattr(unit, "name", ""),
                "max_override_minutes": int(get_config()["max_override_minutes"]),
                "unit_show_estimated_time": bool(_safe_getattr(unit, "show_estimated_time", True)),
                "show_to_learners": bool(get_config().get("show_to_learners", True)),
                "components": [
                    {
                        "id": str(_safe_getattr(child, "location", "")),
                        "block_type": _safe_getattr(child, "category", ""),
                        "display_name": _safe_getattr(child, "display_name", "")
                        or _safe_getattr(child, "name", ""),
                        **context.estimate_payload(child),
                    }
                    for child in context.children(unit)
                ],
            }
        )
        return payload
