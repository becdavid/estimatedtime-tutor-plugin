"""CMS URLs for estimated-time overrides."""

from __future__ import annotations

from django.urls import re_path

from .views import CourseOutlineEstimateView, UnitEstimateView, VideoDurationView


urlpatterns = [
    re_path(
        r"^api/v1/videos/(?P<usage_key_string>.+)/duration/$",
        VideoDurationView.as_view(),
        name="video-duration",
    ),
    re_path(
        r"^api/v1/units/(?P<usage_key_string>.+)/$",
        UnitEstimateView.as_view(),
        name="unit-estimate",
    ),
    re_path(
        r"^api/v1/courses/(?P<course_key_string>[^/]+)/outline/$",
        CourseOutlineEstimateView.as_view(),
        name="course-outline-estimates",
    ),
]
