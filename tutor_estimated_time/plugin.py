"""Tutor plugin entrypoint for estimated time to complete."""

from __future__ import annotations

from importlib.resources import files

from tutor import hooks as tutor_hooks

from .__about__ import __version__


try:
    from tutor.__about__ import __version_suffix__
except ImportError:  # pragma: no cover - defensive for unusual Tutor builds.
    __version_suffix__ = ""


PLUGIN_NAME = "estimatedtime"

if __version_suffix__:
    __version__ += "-" + __version_suffix__


config = {
    "defaults": {
        "VERSION": __version__,
        "DEFAULT_MINUTES": 1,
        "DEFAULT_MINUTES_BY_BLOCK_TYPE": {
            "drag-and-drop-v2": 5,
            "discussion": 2,
            "html": 2,
            "lti": 5,
            "lti_consumer": 5,
            "openassessment": 10,
            "problem": 3,
            "video": 5,
        },
        "HTML_WORDS_PER_MINUTE": 265,
        "HTML_IMAGE_SECONDS_START": 12,
        "HTML_IMAGE_SECONDS_MIN": 3,
        "MAX_OVERRIDE_MINUTES": 600,
        "OUTLINE_CACHE_TIMEOUT_SECONDS": 300,
        "SHOW_TO_LEARNERS": True,
    },
}


PACKAGE_ROOT = files("tutor_estimated_time")

tutor_hooks.Filters.ENV_TEMPLATE_ROOTS.add_item(str(PACKAGE_ROOT / "templates"))
tutor_hooks.Filters.ENV_TEMPLATE_TARGETS.add_items(
    [
        ("estimatedtime/build/backend", "build/openedx"),
        ("estimatedtime/build/frontend", "plugins/mfe/build/mfe"),
        ("estimatedtime/apps", "plugins"),
    ]
)

for patch_file in sorted((PACKAGE_ROOT / "patches").iterdir(), key=lambda item: item.name):
    if patch_file.is_file():
        tutor_hooks.Filters.ENV_PATCHES.add_item(
            (patch_file.name, patch_file.read_text(encoding="utf-8"))
        )

tutor_hooks.Filters.CONFIG_DEFAULTS.add_items(
    [(f"ESTIMATEDTIME_{key}", value) for key, value in config.get("defaults", {}).items()]
)
tutor_hooks.Filters.CONFIG_UNIQUE.add_items(
    [(f"ESTIMATEDTIME_{key}", value) for key, value in config.get("unique", {}).items()]
)
tutor_hooks.Filters.CONFIG_OVERRIDES.add_items(
    list(config.get("overrides", {}).items())
)


try:
    from tutormfe.hooks import PLUGIN_SLOTS
except ImportError:  # pragma: no cover - tutor-mfe may not be enabled.
    PLUGIN_SLOTS = None


if PLUGIN_SLOTS:
    PLUGIN_SLOTS.add_items(
        [
            (
                "learning",
                "org.openedx.frontend.learning.course_home_section_outline.v1",
                """
                {
                  op: PLUGIN_OPERATIONS.Wrap,
                  widgetId: 'default_contents',
                  wrapper: CourseHomeOutlineEstimatedTimeWrapper,
                }""",
            ),
            (
                "learning",
                "org.openedx.frontend.learning.course_outline_sidebar.v1",
                """
                {
                  op: PLUGIN_OPERATIONS.Wrap,
                  widgetId: 'default_contents',
                  wrapper: CourseOutlineSidebarEstimatedTimeWrapper,
                }""",
            ),
            (
                "authoring",
                "org.openedx.frontend.authoring.course_unit_sidebar.v2",
                """
                {
                  op: PLUGIN_OPERATIONS.Insert,
                  widget: {
                    id: 'estimated-time-unit-sidebar-editor-alias',
                    priority: 60,
                    type: DIRECT_PLUGIN,
                    RenderWidget: UnitEstimatedTimeEditor,
                  },
                }""",
            ),
        ]
    )
