"""Django application configuration."""

from __future__ import annotations

from importlib import import_module

from django.apps import AppConfig
from django.conf import settings
from django.urls import include, path
from edx_django_utils.plugins.constants import PluginURLs


class EstimatedTimeConfig(AppConfig):
    """Register CMS URLs and LMS runtime patches for estimated-time metadata."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "estimated_time_to_complete"
    verbose_name = "Estimated Time to Complete"

    plugin_app = {
        PluginURLs.CONFIG: {
            "cms.djangoapp": {
                PluginURLs.NAMESPACE: "estimated_time_to_complete",
                PluginURLs.REGEX: r"^estimated-time/",
                PluginURLs.RELATIVE_PATH: "urls",
            },
            "lms.djangoapp": {
                PluginURLs.NAMESPACE: "estimated_time_to_complete",
                PluginURLs.REGEX: r"^estimated-time/",
                PluginURLs.RELATIVE_PATH: "urls",
            },
        },
    }

    def ready(self):
        service_variant = getattr(settings, "SERVICE_VARIANT", "")
        if service_variant == "cms":
            _install_direct_urlpatterns("cms.urls")
            from .cms_overrides import (
                patch_course_metadata_fetch_all,
                patch_video_duration_save_hook,
            )

            patch_course_metadata_fetch_all()
            patch_video_duration_save_hook()
            return

        if service_variant != "lms":
            return

        _install_direct_urlpatterns("lms.urls")
        from .runtime import apply_runtime_patches

        apply_runtime_patches()


def _install_direct_urlpatterns(urlconf_module_name):
    """Install plugin URLs directly when Open edX plugin URL loading misses them.

    Some Tutor/Open edX startup paths do not process ``plugin_app`` URL config
    early enough for the MFEs. This idempotent fallback keeps the public route
    available without depending on import order.
    """

    try:
        urlconf = import_module(urlconf_module_name)
        urlpatterns = getattr(urlconf, "urlpatterns", None)
    except Exception:
        return
    if urlpatterns is None:
        return

    for urlpattern in urlpatterns:
        if getattr(urlpattern, "_estimated_time_urlpattern", False):
            return
        if str(getattr(urlpattern, "pattern", "")) == "estimated-time/":
            return

    urlpattern = path("estimated-time/", include("estimated_time_to_complete.urls"))
    urlpattern._estimated_time_urlpattern = True
    urlpatterns.insert(0, urlpattern)
