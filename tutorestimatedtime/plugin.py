"""Tutor plugin registration for estimated-time support."""

from __future__ import annotations

import os
from glob import glob

import importlib_resources
from tutor import hooks

from .__about__ import __version__

PLUGIN_NAME = "estimatedtime"
PACKAGE_ROOT = importlib_resources.files("tutorestimatedtime")


########################################
# CONFIGURATION
########################################

hooks.Filters.CONFIG_DEFAULTS.add_items(
    [
        ("ESTIMATEDTIME_VERSION", __version__),
        ("ESTIMATEDTIME_DEFAULT_MINUTES", 1),
        (
            "ESTIMATEDTIME_DEFAULT_MINUTES_BY_BLOCK_TYPE",
            {
                "drag-and-drop-v2": 5,
                "discussion": 2,
                "html": 2,
                "lti": 5,
                "lti_consumer": 5,
                "openassessment": 10,
                "problem": 3,
                "video": 5,
            },
        ),
        ("ESTIMATEDTIME_HTML_WORDS_PER_MINUTE", 265),
        ("ESTIMATEDTIME_HTML_IMAGE_SECONDS_START", 12),
        ("ESTIMATEDTIME_HTML_IMAGE_SECONDS_MIN", 3),
        ("ESTIMATEDTIME_MAX_OVERRIDE_MINUTES", 600),
        ("ESTIMATEDTIME_OUTLINE_CACHE_TIMEOUT_SECONDS", 300),
        ("ESTIMATEDTIME_SHOW_TO_LEARNERS", True),
    ]
)

hooks.Filters.CONFIG_UNIQUE.add_items([])
hooks.Filters.CONFIG_OVERRIDES.add_items([])


########################################
# TEMPLATE RENDERING
########################################

hooks.Filters.ENV_TEMPLATE_ROOTS.add_item(str(PACKAGE_ROOT / "templates"))

# The cookiecutter's default build target assumes a standalone plugin image.
# Estimated Time extends two existing images with different Docker contexts, so
# backend and frontend assets must be rendered into their respective contexts.
hooks.Filters.ENV_TEMPLATE_TARGETS.add_items(
    [
        ("estimatedtime/build/backend", "build/openedx"),
        ("estimatedtime/build/frontend", "plugins/mfe/build/mfe"),
        ("estimatedtime/apps", "plugins"),
    ]
)


########################################
# PATCH LOADING
########################################

for path in sorted(glob(str(PACKAGE_ROOT / "patches" / "*"))):
    with open(path, encoding="utf-8") as patch_file:
        hooks.Filters.ENV_PATCHES.add_item((os.path.basename(path), patch_file.read()))


########################################
# MFE PLUGIN SLOTS
########################################

try:
    from tutormfe.hooks import PLUGIN_SLOTS
except ImportError:  # pragma: no cover - the backend remains usable without tutor-mfe.
    PLUGIN_SLOTS = None

if PLUGIN_SLOTS is not None:
    PLUGIN_SLOTS.add_item(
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
        )
    )
