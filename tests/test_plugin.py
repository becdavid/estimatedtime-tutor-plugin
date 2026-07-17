import importlib
import sys
import types
import unittest
from pathlib import Path


class FakeFilter:
    def __init__(self):
        self.items = []

    def add_item(self, item, **_kwargs):
        self.items.append(item)

    def add_items(self, items, **_kwargs):
        self.items.extend(items)

    def apply(self, value):
        return [*value, *self.items]

    def iterate(self):
        return iter(self.items)


def install_fake_tutor_modules():
    class FakeFilters:
        CONFIG_DEFAULTS = FakeFilter()
        CONFIG_UNIQUE = FakeFilter()
        CONFIG_OVERRIDES = FakeFilter()
        ENV_TEMPLATE_ROOTS = FakeFilter()
        ENV_TEMPLATE_TARGETS = FakeFilter()
        ENV_PATCHES = FakeFilter()

    tutor = types.ModuleType("tutor")
    hooks = types.ModuleType("tutor.hooks")
    hooks.Filters = FakeFilters
    tutor.hooks = hooks
    tutormfe = types.ModuleType("tutormfe")
    tutormfe_hooks = types.ModuleType("tutormfe.hooks")
    tutormfe_hooks.PLUGIN_SLOTS = FakeFilter()
    tutormfe.hooks = tutormfe_hooks
    sys.modules["tutor"] = tutor
    sys.modules["tutor.hooks"] = hooks
    sys.modules["tutormfe"] = tutormfe
    sys.modules["tutormfe.hooks"] = tutormfe_hooks
    return hooks, tutormfe_hooks


class TutorPluginTests(unittest.TestCase):
    def setUp(self):
        for name in [
            "tutorestimatedtime.plugin",
            "tutor",
            "tutor.hooks",
            "tutormfe",
            "tutormfe.hooks",
        ]:
            sys.modules.pop(name, None)
        self.hooks, self.tutormfe_hooks = install_fake_tutor_modules()
        importlib.import_module("tutorestimatedtime.plugin")

    def test_config_defaults_registered(self):
        defaults = dict(self.hooks.Filters.CONFIG_DEFAULTS.items)
        self.assertEqual(defaults["ESTIMATEDTIME_VERSION"], "20.0.0")
        self.assertEqual(defaults["ESTIMATEDTIME_DEFAULT_MINUTES"], 1)
        self.assertEqual(defaults["ESTIMATEDTIME_MAX_OVERRIDE_MINUTES"], 600)
        self.assertEqual(defaults["ESTIMATEDTIME_OUTLINE_CACHE_TIMEOUT_SECONDS"], 300)
        self.assertTrue(defaults["ESTIMATEDTIME_SHOW_TO_LEARNERS"])
        self.assertEqual(defaults["ESTIMATEDTIME_DEFAULT_MINUTES_BY_BLOCK_TYPE"]["video"], 5)

    def test_template_targets_registered(self):
        targets = self.hooks.Filters.ENV_TEMPLATE_TARGETS.items
        self.assertIn(("estimatedtime/build/backend", "build/openedx"), targets)
        self.assertIn(("estimatedtime/build/frontend", "plugins/mfe/build/mfe"), targets)
        self.assertIn(("estimatedtime/apps", "plugins"), targets)

    def test_pyproject_targets_teak_and_includes_template_assets(self):
        root = Path(__file__).resolve().parents[1]
        pyproject = (root / "pyproject.toml").read_text()
        self.assertIn('"tutor>=20.0.0,<21.0.0"', pyproject)
        self.assertIn('estimatedtime = "tutorestimatedtime.plugin"', pyproject)
        self.assertNotIn("force-include", pyproject)
        self.assertTrue(
            (root / "tutorestimatedtime/patches/mfe-dockerfile-pre-npm-install-learning").exists()
        )
        self.assertTrue(
            (
                root / "tutorestimatedtime/templates/estimatedtime/build/frontend/package.json"
            ).exists()
        )
        self.assertTrue(
            (
                root
                / "tutorestimatedtime/templates/estimatedtime/build/frontend/patches/patch-learning-mfe.js"
            ).exists()
        )
        self.assertTrue(
            (
                root
                / "tutorestimatedtime/templates/estimatedtime/build/frontend/patches/patch-authoring-mfe.js"
            ).exists()
        )

    def test_openedx_and_mfe_patches_registered(self):
        patches = dict(self.hooks.Filters.ENV_PATCHES.items)
        self.assertIn("openedx-dockerfile-post-python-requirements", patches)
        self.assertIn("openedx-common-settings", patches)
        self.assertIn("mfe-dockerfile-pre-npm-build-authoring", patches)
        self.assertIn("mfe-dockerfile-pre-npm-build-learning", patches)
        self.assertIn("ESTIMATED_TIME_TO_COMPLETE", patches["openedx-common-settings"])
        self.assertIn(
            "COPY ./estimatedtime/build/backend",
            patches["openedx-dockerfile-post-python-requirements"],
        )
        self.assertIn("--force-reinstall", patches["openedx-dockerfile-post-python-requirements"])
        self.assertIn(
            "COPY ./estimatedtime/build/frontend",
            patches["mfe-dockerfile-pre-npm-install-learning"],
        )
        self.assertIn(
            "node_modules/@openedx/estimated-time-to-complete",
            patches["mfe-dockerfile-pre-npm-build-authoring"],
        )
        self.assertIn(
            "node_modules/@openedx/estimated-time-to-complete",
            patches["mfe-dockerfile-pre-npm-build-learning"],
        )
        self.assertNotIn("npm install", patches["mfe-dockerfile-pre-npm-build-authoring"])
        self.assertNotIn("npm install", patches["mfe-dockerfile-pre-npm-build-learning"])
        self.assertIn("patch-authoring-mfe.js", patches["mfe-dockerfile-pre-npm-build-authoring"])
        self.assertIn("patch-learning-mfe.js", patches["mfe-dockerfile-pre-npm-build-learning"])

    def test_plugin_slots_registered(self):
        slots = self.tutormfe_hooks.PLUGIN_SLOTS.items
        slot_ids = {(mfe, slot) for mfe, slot, _config in slots}
        self.assertIn(
            ("authoring", "org.openedx.frontend.authoring.course_unit_sidebar.v2"), slot_ids
        )
        self.assertFalse(any(mfe == "learning" for mfe, _slot, _config in slots))
        self.assertTrue(any("UnitEstimatedTimeEditor" in config for _mfe, _slot, config in slots))

    def test_backend_and_frontend_sources_are_packaged(self):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue(
            (
                root
                / "tutorestimatedtime/templates/estimatedtime/build/backend/estimated_time_to_complete/estimates.py"
            ).exists()
        )
        self.assertTrue(
            (
                root
                / "tutorestimatedtime/templates/estimatedtime/build/frontend/src/UnitEstimatedTimeEditor.jsx"
            ).exists()
        )
        self.assertTrue(
            (
                root
                / "tutorestimatedtime/templates/estimatedtime/build/frontend/patches/patch-learning-mfe.js"
            ).exists()
        )
        self.assertTrue((root / "tutorestimatedtime/patches/openedx-common-settings").exists())

    def test_plugin_imports_without_tutor_mfe(self):
        sys.modules.pop("tutorestimatedtime.plugin", None)
        sys.modules["tutormfe"] = None
        sys.modules["tutormfe.hooks"] = None

        importlib.import_module("tutorestimatedtime.plugin")


if __name__ == "__main__":
    unittest.main()
