import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "tutor_estimated_time/templates/estimatedtime/build/backend/estimated_time_to_complete"
FRONTEND = ROOT / "tutor_estimated_time/templates/estimatedtime/build/frontend/src"


class SourceContractTests(unittest.TestCase):
    def test_cms_api_route_and_validation_contract(self):
        apps = (BACKEND / "apps.py").read_text()
        urls = (BACKEND / "urls.py").read_text()
        views = (BACKEND / "views.py").read_text()
        self.assertIn('service_variant == "cms"', apps)
        self.assertIn("PluginURLs.CONFIG", apps)
        self.assertIn("_install_direct_urlpatterns", apps)
        self.assertIn("patch_course_metadata_fetch_all", apps)
        self.assertIn("apply_runtime_patches", apps)
        self.assertIn("api/v1/units", urls)
        self.assertIn("api/v1/courses", urls)
        self.assertIn("override_estimated_time_minutes", views)
        self.assertIn("CourseOutlineEstimateView", views)
        self.assertIn("unquote(value)", views)
        self.assertIn("show_estimated_time", views)
        self.assertIn("has_studio_write_access", views)
        self.assertIn("category", views)
        self.assertIn("max_override_minutes", views)
        self.assertIn("modulestore().update_item", views)

    def test_learning_and_authoring_frontend_contracts(self):
        unit = (FRONTEND / "UnitEstimatedTime.jsx").read_text()
        authoring_unit = (FRONTEND / "AuthoringUnitEstimatedTime.jsx").read_text()
        estimated_block = (FRONTEND / "EstimatedTimeForBlock.jsx").read_text()
        editor = (FRONTEND / "UnitEstimatedTimeEditor.jsx").read_text()
        wrappers = (FRONTEND / "OutlineWrappers.jsx").read_text()
        learning_patch = (ROOT / "tutor_estimated_time/templates/estimatedtime/build/frontend/patches/patch-learning-mfe.js").read_text()
        authoring_patch = (ROOT / "tutor_estimated_time/templates/estimatedtime/build/frontend/patches/patch-authoring-mfe.js").read_text()
        index = (FRONTEND / "index.js").read_text()
        self.assertIn("role=\"note\"", unit)
        self.assertNotIn("Badge", unit)
        self.assertIn("useEstimatedBlock", unit)
        self.assertIn("UnitEstimatedTimeTitleWidget", unit)
        self.assertIn("small font-italic text-info-500", unit)
        self.assertNotIn("Badge", authoring_unit)
        self.assertIn("'small'", authoring_unit)
        self.assertIn("mt-n6 pt-5 mb-3", authoring_unit)
        self.assertIn("font-italic", authoring_unit)
        self.assertIn("text-info-500", authoring_unit)
        self.assertIn("<p", authoring_unit)
        self.assertNotIn("<h", authoring_unit)
        self.assertIn("Card.Header", editor)
        self.assertIn("Card.Section", editor)
        self.assertIn("estimated-time-editor-wrapper mt-3", editor)
        self.assertIn("Form.Group", editor)
        self.assertIn("ActionRow", editor)
        self.assertIn("Display estimated time to learners", editor)
        self.assertIn("STUDIO_BASE_URL", (FRONTEND / "api.js").read_text())
        self.assertNotIn("estimated-time-course-outline-sidebar", wrappers)
        self.assertIn("patchCourseHomeApi", learning_patch)
        self.assertIn("patchCoursewareUtils", learning_patch)
        self.assertIn("patchUnitTitleSlot", learning_patch)
        self.assertIn("UnitEstimatedTime unit={unit}", learning_patch)
        self.assertIn("unit title estimate before bookmark", learning_patch)
        self.assertIn("patchSectionTitle", learning_patch)
        self.assertIn("estimated-time-course-home-section", learning_patch)
        self.assertIn("patchSidebarSection", learning_patch)
        self.assertIn("estimated-time-sidebar-section", learning_patch)
        self.assertIn("Object.assign({}, sequence, { courseId })", learning_patch)
        self.assertIn("Object.assign({}, section, { courseId })", learning_patch)
        self.assertIn("Object.assign({}, unit, { courseId })", learning_patch)
        self.assertIn("patchSidebarSequence", learning_patch)
        self.assertIn("estimated-time-sidebar-sequence", learning_patch)
        self.assertIn("small font-italic text-info-500 mt-1 mb-3", learning_patch)
        self.assertIn("{prefix}: {formatted}", estimated_block)
        self.assertNotIn("@openedx/paragon", estimated_block)
        self.assertIn("patchDesignTokenSassVariables", learning_patch)
        self.assertIn("@openedx/paragon/styles/scss/core/variables", learning_patch)
        self.assertIn("EstimatedTimeForBlock", learning_patch)
        self.assertIn("patchCourseUnit", authoring_patch)
        self.assertIn("src/course-unit/CourseUnit.jsx", authoring_patch)
        self.assertIn("AuthoringUnitEstimatedTime blockId={blockId}", authoring_patch)
        self.assertIn("removeOldHeaderTitleEstimate", authoring_patch)
        self.assertIn("AuthoringUnitEstimatedTime", authoring_patch)
        self.assertIn("AuthoringUnitEstimatedTime", index)
        self.assertIn("UnitEstimatedTimeTitleWidget", index)

    def test_frontend_templates_do_not_contain_jinja_delimiters(self):
        frontend_root = ROOT / "tutor_estimated_time/templates/estimatedtime/build/frontend"
        for path in frontend_root.rglob("*"):
            if path.is_file():
                source = path.read_text()
                self.assertNotIn("{{", source, path)
                self.assertNotIn("{%", source, path)


if __name__ == "__main__":
    unittest.main()
