import importlib
import sys
import types
import unittest
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_ROOT = (
    Path(__file__).resolve().parents[1] / "tutorestimatedtime/templates/estimatedtime/build/backend"
)
sys.path.insert(0, str(BACKEND_ROOT))

estimates = importlib.import_module("estimated_time_to_complete.estimates")


@dataclass
class Block:
    category: str
    children_list: list = field(default_factory=list)
    data: str = ""
    duration: object = None
    youtube_id_1_0: str = ""
    edx_video_id: str = ""
    html5_sources: list = field(default_factory=list)
    estimated_time_video_url: str = ""
    estimated_time_video_duration: object = 0
    estimated_time: object = 1
    override_estimated_time: bool = False
    show_estimated_time: bool = True
    location: object = None
    get_children_calls: int = 0

    def get_children(self):
        self.get_children_calls += 1
        return self.children_list


class EstimateHelperTests(unittest.TestCase):
    def setUp(self):
        self.original_settings = estimates.settings
        estimates.settings = types.SimpleNamespace(
            ESTIMATED_TIME_TO_COMPLETE={
                "default_minutes": 1,
                "default_minutes_by_block_type": {
                    "html": 2,
                    "problem": 3,
                    "video": 5,
                },
                "html_words_per_minute": 60,
                "html_image_seconds_start": 12,
                "html_image_seconds_min": 3,
                "max_override_minutes": 600,
                "show_to_learners": True,
            }
        )

    def tearDown(self):
        estimates.settings = self.original_settings

    def test_settings_merge_and_component_defaults(self):
        self.assertEqual(
            estimates.display_minutes(estimates.component_default_estimate(Block("problem"))), 3
        )
        self.assertEqual(
            estimates.display_minutes(estimates.component_default_estimate(Block("unknown"))), 1
        )

    def test_html_reading_time_uses_configured_rate_and_images(self):
        html = "<p>one two three four five six</p><img src='a.png'>"
        self.assertEqual(
            estimates.display_minutes(
                estimates.component_default_estimate(Block("html", data=html))
            ),
            1,
        )

    def test_unit_aggregation_from_child_xblocks(self):
        unit = Block("vertical", children_list=[Block("html"), Block("problem"), Block("video")])
        self.assertEqual(estimates.display_minutes(estimates.aggregated_default_estimate(unit)), 10)

    def test_video_default_uses_matching_stored_youtube_duration(self):
        video = Block(
            "video",
            youtube_id_1_0="youtube-video",
            estimated_time_video_url="https://youtu.be/youtube-video",
            estimated_time_video_duration=125,
        )

        self.assertEqual(estimates.display_minutes(estimates.component_default_estimate(video)), 3)

    def test_video_default_uses_matching_stored_val_duration(self):
        video = Block(
            "video",
            edx_video_id="aws-val-video",
            estimated_time_video_url="edxval:aws-val-video",
            estimated_time_video_duration=187,
        )

        self.assertEqual(estimates.display_minutes(estimates.component_default_estimate(video)), 4)

    def test_video_default_uses_matching_stored_direct_html5_duration(self):
        video = Block(
            "video",
            html5_sources=["https://cdn.example.com/videos/clip.mp4?token=secret"],
            estimated_time_video_url="html5:https://cdn.example.com/videos/clip.mp4",
            estimated_time_video_duration=211,
        )

        self.assertEqual(estimates.display_minutes(estimates.component_default_estimate(video)), 4)

    def test_video_default_ignores_stale_stored_youtube_duration(self):
        video = Block(
            "video",
            youtube_id_1_0="new-youtube-video",
            estimated_time_video_url="https://youtu.be/old-youtube-video",
            estimated_time_video_duration=125,
        )

        self.assertEqual(estimates.display_minutes(estimates.component_default_estimate(video)), 5)

    def test_video_default_ignores_stale_stored_aws_duration(self):
        video = Block(
            "video",
            edx_video_id="new-aws-val-video",
            estimated_time_video_url="edxval:old-aws-val-video",
            estimated_time_video_duration=187,
        )

        self.assertEqual(estimates.display_minutes(estimates.component_default_estimate(video)), 5)

    def test_unit_component_aggregation_rounds_once_for_display(self):
        unit = Block(
            "vertical",
            children_list=[
                Block("video", duration=20),
                Block("video", duration=20),
                Block("video", duration=20),
            ],
        )

        payload = estimates.estimate_payload(unit)

        self.assertEqual(payload["estimated_time"], "00:01:00")
        self.assertEqual(payload["estimated_time_minutes"], 1)

    def test_parent_aggregation_uses_display_rounded_unit_estimates(self):
        units = [
            Block("vertical", children_list=[Block("video", duration=331)]),
            Block("vertical", children_list=[Block("video", duration=511)]),
            Block("vertical", children_list=[Block("video", duration=331)]),
        ]
        lesson = Block("sequential", children_list=units)
        course = Block("course", children_list=[lesson])
        context = estimates.EstimateContext()

        unit_minutes = [context.estimate_payload(unit)["estimated_time_minutes"] for unit in units]

        self.assertEqual(unit_minutes, [6, 9, 6])
        self.assertEqual(context.estimate_payload(lesson)["estimated_time_minutes"], 21)
        self.assertEqual(context.estimate_payload(lesson)["estimated_time"], "00:21:00")
        self.assertEqual(context.estimate_payload(course)["estimated_time_minutes"], 21)

    def test_unit_override_precedence_preserves_default_payload(self):
        unit = Block(
            "vertical",
            children_list=[Block("problem"), Block("video")],
            estimated_time=12,
            override_estimated_time=True,
        )
        payload = estimates.estimate_payload(unit)
        self.assertEqual(payload["estimated_time_minutes"], 12)
        self.assertEqual(payload["default_estimated_time_minutes"], 8)
        self.assertTrue(payload["override_estimated_time"])

    def test_course_estimate_sums_effective_unit_estimates(self):
        default_unit = Block("vertical", children_list=[Block("problem")])
        override_unit = Block(
            "vertical",
            children_list=[Block("video")],
            estimated_time=9,
            override_estimated_time=True,
        )
        sequence = Block("sequential", children_list=[default_unit, override_unit])
        course = Block("course", children_list=[sequence])
        self.assertEqual(estimates.display_minutes(estimates.course_estimate(course)), 12)

    def test_stored_override_integer_is_minutes_not_seconds(self):
        block = Block("vertical", estimated_time=2, override_estimated_time=True)

        self.assertEqual(estimates.display_minutes(estimates.effective_estimate(block)), 2)

    def test_stored_override_accepts_legacy_duration_string(self):
        self.assertEqual(estimates.display_minutes(estimates.stored_override_delta("00:06:00")), 6)

    def test_payload_reads_legacy_raw_override_after_field_parse_error(self):
        class FieldData:
            def get(self, _block, name):
                values = {
                    "estimated_time": "00:06:00",
                }
                return values.get(name)

        class LegacyBlock:
            category = "vertical"
            override_estimated_time = True
            show_estimated_time = True
            location = "legacy-block"
            _field_data = FieldData()

            @property
            def estimated_time(self):
                raise ValueError("invalid literal for int() with base 10: '00:06:00'")

            def get_children(self):
                return []

        payload = estimates.estimate_payload(LegacyBlock())

        self.assertEqual(payload["estimated_time_minutes"], 6)
        self.assertTrue(payload["override_estimated_time"])

    def test_display_toggle_is_preserved_in_payload(self):
        block = Block("vertical", children_list=[Block("problem")], show_estimated_time=False)

        payload = estimates.estimate_payload(block)

        self.assertFalse(payload["show_estimated_time"])
        self.assertFalse(payload["showEstimatedTime"])
        self.assertEqual(payload["estimated_time_minutes"], 3)

    def test_estimate_context_memoizes_child_walks(self):
        leaf = Block("problem")
        unit = Block("vertical", children_list=[leaf])
        course = Block("course", children_list=[unit])
        context = estimates.EstimateContext()

        self.assertEqual(context.estimate_payload(course)["estimated_time_minutes"], 3)
        self.assertEqual(context.estimate_payload(course)["estimated_time_minutes"], 3)
        self.assertEqual(estimates.display_minutes(context.effective_estimate(course)), 3)

        self.assertEqual(course.get_children_calls, 1)
        self.assertEqual(unit.get_children_calls, 1)
        self.assertEqual(leaf.get_children_calls, 1)

    def test_estimate_context_preserves_nested_course_behavior(self):
        default_unit = Block("vertical", children_list=[Block("problem")])
        override_unit = Block(
            "vertical",
            children_list=[Block("video")],
            estimated_time=9,
            override_estimated_time=True,
        )
        course = Block(
            "course",
            children_list=[Block("sequential", children_list=[default_unit, override_unit])],
        )
        context = estimates.EstimateContext()

        course_payload = context.estimate_payload(course)
        override_payload = context.estimate_payload(override_unit)

        self.assertEqual(course_payload["estimated_time_minutes"], 12)
        self.assertEqual(override_payload["estimated_time_minutes"], 9)
        self.assertEqual(override_payload["default_estimated_time_minutes"], 5)
        self.assertTrue(override_payload["override_estimated_time"])

    def test_serialized_tree_estimation_preserves_overrides(self):
        course = {
            "id": "course",
            "type": "course",
            "children": [
                {
                    "id": "sequence",
                    "type": "sequential",
                    "children": [
                        {
                            "id": "default-unit",
                            "type": "vertical",
                            "children": [{"id": "problem", "type": "problem"}],
                        },
                        {
                            "id": "override-unit",
                            "type": "vertical",
                            "estimated_time": 9,
                            "override_estimated_time": True,
                            "children": [{"id": "video", "type": "video"}],
                        },
                    ],
                }
            ],
        }

        estimates.estimate_serialized_block_tree(course)

        sequence = course["children"][0]
        default_unit = sequence["children"][0]
        override_unit = sequence["children"][1]
        self.assertEqual(course["estimated_time_minutes"], 12)
        self.assertEqual(sequence["estimated_time_minutes"], 12)
        self.assertEqual(default_unit["estimated_time_minutes"], 3)
        self.assertEqual(override_unit["estimated_time_minutes"], 9)
        self.assertEqual(override_unit["default_estimated_time_minutes"], 5)

    def test_serialized_tree_uses_display_rounded_unit_estimates(self):
        course = {
            "id": "course",
            "type": "course",
            "children": [
                {
                    "id": "sequence",
                    "type": "sequential",
                    "children": [
                        {
                            "id": "unit-1",
                            "type": "vertical",
                            "estimated_time": "00:05:31",
                            "override_estimated_time": True,
                        },
                        {
                            "id": "unit-2",
                            "type": "vertical",
                            "estimated_time": "00:08:31",
                            "override_estimated_time": True,
                        },
                        {
                            "id": "unit-3",
                            "type": "vertical",
                            "estimated_time": "00:05:31",
                            "override_estimated_time": True,
                        },
                    ],
                }
            ],
        }

        estimates.estimate_serialized_block_tree(course)

        sequence = course["children"][0]
        self.assertEqual(
            [unit["estimated_time_minutes"] for unit in sequence["children"]],
            [6, 9, 6],
        )
        self.assertEqual(sequence["estimated_time_minutes"], 21)
        self.assertEqual(course["estimated_time_minutes"], 21)

    def test_serialized_tree_uses_matching_stored_video_duration(self):
        course = {
            "id": "course",
            "type": "course",
            "children": [
                {
                    "id": "unit",
                    "type": "vertical",
                    "children": [
                        {
                            "id": "video",
                            "type": "video",
                            "youtube_id_1_0": "youtube-video",
                            "estimated_time_video_url": "https://youtu.be/youtube-video",
                            "estimated_time_video_duration": 125,
                        },
                    ],
                },
            ],
        }

        estimates.estimate_serialized_block_tree(course)

        unit = course["children"][0]
        video = unit["children"][0]
        self.assertEqual(video["estimated_time_minutes"], 3)
        self.assertEqual(unit["estimated_time_minutes"], 3)

    def test_serialized_tree_uses_matching_stored_val_video_duration(self):
        course = {
            "id": "course",
            "type": "course",
            "children": [
                {
                    "id": "unit",
                    "type": "vertical",
                    "children": [
                        {
                            "id": "video",
                            "type": "video",
                            "edx_video_id": "aws-val-video",
                            "estimated_time_video_url": "edxval:aws-val-video",
                            "estimated_time_video_duration": 187,
                        },
                    ],
                },
            ],
        }

        estimates.estimate_serialized_block_tree(course)

        unit = course["children"][0]
        video = unit["children"][0]
        self.assertEqual(video["estimated_time_minutes"], 4)
        self.assertEqual(unit["estimated_time_minutes"], 4)

    def test_serialized_tree_uses_matching_stored_direct_html5_video_duration(self):
        course = {
            "id": "course",
            "type": "course",
            "children": [
                {
                    "id": "unit",
                    "type": "vertical",
                    "children": [
                        {
                            "id": "video",
                            "type": "video",
                            "html5_sources": [
                                "https://cdn.example.com/videos/clip.mp4?token=secret"
                            ],
                            "estimated_time_video_url": "html5:https://cdn.example.com/videos/clip.mp4",
                            "estimated_time_video_duration": 211,
                        },
                    ],
                },
            ],
        }

        estimates.estimate_serialized_block_tree(course)

        unit = course["children"][0]
        video = unit["children"][0]
        self.assertEqual(video["estimated_time_minutes"], 4)
        self.assertEqual(unit["estimated_time_minutes"], 4)

    def test_serialized_tree_ignores_stale_stored_aws_video_duration(self):
        course = {
            "id": "course",
            "type": "course",
            "children": [
                {
                    "id": "unit",
                    "type": "vertical",
                    "children": [
                        {
                            "id": "video",
                            "type": "video",
                            "edx_video_id": "new-aws-val-video",
                            "estimated_time_video_url": "edxval:old-aws-val-video",
                            "estimated_time_video_duration": 187,
                        },
                    ],
                },
            ],
        }

        estimates.estimate_serialized_block_tree(course)

        unit = course["children"][0]
        video = unit["children"][0]
        self.assertEqual(video["estimated_time_minutes"], 5)
        self.assertEqual(unit["estimated_time_minutes"], 5)


class XBlockMixinFieldTests(unittest.TestCase):
    def test_xblock_mixin_imports_with_integer_field(self):
        module_names = ["xblock", "xblock.fields", "estimated_time_to_complete.xblock"]
        originals = {name: sys.modules.get(name) for name in module_names}
        sys.modules["xblock"] = types.ModuleType("xblock")
        fields = types.ModuleType("xblock.fields")

        class Field:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        class Scope:
            settings = "settings"

        fields.Boolean = Field
        fields.Integer = Field
        fields.Scope = Scope
        fields.String = Field
        sys.modules["xblock.fields"] = fields
        sys.modules.pop("estimated_time_to_complete.xblock", None)

        xblock = importlib.import_module("estimated_time_to_complete.xblock")

        self.assertEqual(
            xblock.EstimatedTimeFieldsMixin.estimated_time.kwargs["default"],
            1,
        )
        self.assertIn("show_estimated_time", xblock.EstimatedTimeFieldsMixin.__dict__)
        self.assertIn("estimated_time_video_url", xblock.EstimatedTimeFieldsMixin.__dict__)
        self.assertIn("estimated_time_video_duration", xblock.EstimatedTimeFieldsMixin.__dict__)
        self.assertIsInstance(
            xblock.EstimatedTimeFieldsMixin.estimated_time.kwargs["display_name"], str
        )
        self.assertIsInstance(xblock.EstimatedTimeFieldsMixin.estimated_time.kwargs["help"], str)
        self.assertIsInstance(
            xblock.EstimatedTimeFieldsMixin.override_estimated_time.kwargs["display_name"], str
        )
        self.assertIsInstance(
            xblock.EstimatedTimeFieldsMixin.override_estimated_time.kwargs["help"], str
        )
        self.assertIsInstance(
            xblock.EstimatedTimeFieldsMixin.show_estimated_time.kwargs["display_name"], str
        )
        self.assertIsInstance(
            xblock.EstimatedTimeFieldsMixin.show_estimated_time.kwargs["help"], str
        )
        self.assertEqual(
            xblock.EstimatedTimeFieldsMixin.estimated_time_video_duration.kwargs["default"], 0
        )
        self.assertEqual(
            xblock.EstimatedTimeFieldsMixin.estimated_time_video_url.kwargs["default"], ""
        )

        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


class RuntimePatchSmokeTests(unittest.TestCase):
    def test_course_block_serializer_patch_adds_supported_fields(self):
        module_names = [
            "lms",
            "lms.djangoapps",
            "lms.djangoapps.course_api",
            "lms.djangoapps.course_api.blocks",
            "lms.djangoapps.course_api.blocks.serializers",
        ]
        originals = {name: sys.modules.get(name) for name in module_names}
        for name in module_names:
            sys.modules[name] = types.ModuleType(name)

        serializers = sys.modules["lms.djangoapps.course_api.blocks.serializers"]

        class SupportedFieldType:
            def __init__(self, block_field_name, *args, **kwargs):
                self.block_field_name = block_field_name
                self.requested_field_name = kwargs.get("requested_field_name", block_field_name)

        class BlockSerializer:
            def to_representation(self, block_key):
                return {"id": str(block_key)}

        serializers.SupportedFieldType = SupportedFieldType
        serializers.SUPPORTED_FIELDS = [SupportedFieldType("display_name")]
        serializers.FIELDS_ALLOWED_IN_AUTH_DENIED_CONTENT = ["display_name"]
        serializers.BlockSerializer = BlockSerializer

        runtime = importlib.import_module("estimated_time_to_complete.runtime")
        runtime._PATCHED = False
        runtime.apply_runtime_patches()

        requested = {field.requested_field_name for field in serializers.SUPPORTED_FIELDS}
        self.assertIn("estimated_time", requested)
        self.assertIn("override_estimated_time", requested)
        self.assertIn("show_estimated_time", requested)
        self.assertIn("estimated_time_video_url", requested)
        self.assertIn("estimated_time_video_duration", requested)
        self.assertIn("youtube_id_1_0", requested)
        self.assertIn("edx_video_id", requested)
        self.assertIn("html5_sources", requested)
        self.assertNotIn("estimated_time_minutes", requested)
        self.assertIn("estimated_time_minutes", serializers.FIELDS_ALLOWED_IN_AUTH_DENIED_CONTENT)

        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def test_runtime_context_caches_modulestore_lookups(self):
        module_names = [
            "opaque_keys",
            "opaque_keys.edx",
            "opaque_keys.edx.keys",
            "xmodule",
            "xmodule.modulestore",
            "xmodule.modulestore.django",
        ]
        originals = {name: sys.modules.get(name) for name in module_names}
        for name in module_names:
            sys.modules[name] = types.ModuleType(name)

        class UsageKey:
            @classmethod
            def from_string(cls, value):
                return value

        blocks = {
            "block-a": Block("problem"),
            "block-b": Block("video"),
        }
        calls = []

        class Store:
            def get_item(self, usage_key):
                calls.append(str(usage_key))
                return blocks[str(usage_key)]

        sys.modules["opaque_keys.edx.keys"].UsageKey = UsageKey
        sys.modules["xmodule.modulestore.django"].modulestore = lambda: Store()

        runtime = importlib.import_module("estimated_time_to_complete.runtime")
        context = runtime.RuntimeEstimateContext()
        first = {"id": "block-a"}
        repeated_first = {"id": "block-a"}
        second = {"id": "block-b"}
        repeated_second = {"id": "block-b"}

        context.annotate_mapping(first)
        context.annotate_mapping(repeated_first)
        context.annotate_mapping(second)
        context.annotate_mapping(repeated_second)

        self.assertEqual(calls, ["block-a", "block-b"])
        self.assertEqual(first["estimated_time_minutes"], 3)
        self.assertEqual(repeated_first["estimated_time_minutes"], 3)
        self.assertEqual(second["estimated_time_minutes"], 5)
        self.assertEqual(repeated_second["estimated_time_minutes"], 5)

        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


class EstimatedTimeAppConfigTests(unittest.TestCase):
    def setUp(self):
        self.original_modules = {
            name: sys.modules.get(name)
            for name in [
                "django",
                "django.apps",
                "django.conf",
                "django.urls",
                "edx_django_utils",
                "edx_django_utils.plugins",
                "edx_django_utils.plugins.constants",
                "estimated_time_to_complete.apps",
                "estimated_time_to_complete.cms_overrides",
                "estimated_time_to_complete.runtime",
            ]
        }

        django = types.ModuleType("django")
        django_apps = types.ModuleType("django.apps")
        django_conf = types.ModuleType("django.conf")
        django_urls = types.ModuleType("django.urls")
        constants = types.ModuleType("edx_django_utils.plugins.constants")

        class AppConfig:
            def __init__(self, *_args, **_kwargs):
                pass

        class PluginURLs:
            CONFIG = "url_config"
            NAMESPACE = "namespace"
            REGEX = "regex"
            RELATIVE_PATH = "relative_path"

        django_apps.AppConfig = AppConfig
        django_conf.settings = types.SimpleNamespace(SERVICE_VARIANT="cms")
        django_urls.include = lambda module_name: module_name

        def path(route, target):
            return types.SimpleNamespace(pattern=route, target=target)

        django_urls.path = path
        constants.PluginURLs = PluginURLs

        sys.modules["django"] = django
        sys.modules["django.apps"] = django_apps
        sys.modules["django.conf"] = django_conf
        sys.modules["django.urls"] = django_urls
        sys.modules["edx_django_utils"] = types.ModuleType("edx_django_utils")
        sys.modules["edx_django_utils.plugins"] = types.ModuleType("edx_django_utils.plugins")
        sys.modules["edx_django_utils.plugins.constants"] = constants

    def tearDown(self):
        for name, original in self.original_modules.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def test_ready_skips_runtime_patches_in_cms(self):
        module_names = ["cms", "cms.urls"]
        originals = {name: sys.modules.get(name) for name in module_names}
        cms = types.ModuleType("cms")
        cms_urls = types.ModuleType("cms.urls")
        cms_urls.urlpatterns = []
        sys.modules["cms"] = cms
        sys.modules["cms.urls"] = cms_urls
        cms_overrides = types.ModuleType("estimated_time_to_complete.cms_overrides")
        cms_calls = []
        cms_overrides.patch_course_metadata_fetch_all = lambda: cms_calls.append("metadata")
        cms_overrides.patch_video_duration_save_hook = lambda: cms_calls.append("video")
        sys.modules["estimated_time_to_complete.cms_overrides"] = cms_overrides
        runtime = types.ModuleType("estimated_time_to_complete.runtime")

        def fail_if_called():
            raise AssertionError("runtime patches should not load in CMS")

        runtime.apply_runtime_patches = fail_if_called
        sys.modules["estimated_time_to_complete.runtime"] = runtime

        apps = importlib.import_module("estimated_time_to_complete.apps")
        apps.EstimatedTimeConfig().ready()
        self.assertEqual(str(cms_urls.urlpatterns[0].pattern), "estimated-time/")
        self.assertEqual(cms_calls, ["metadata", "video"])

        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def test_cms_metadata_patch_excludes_internal_fields(self):
        module_names = [
            "cms",
            "cms.djangoapps",
            "cms.djangoapps.models",
            "cms.djangoapps.models.settings",
            "cms.djangoapps.models.settings.course_metadata",
        ]
        originals = {name: sys.modules.get(name) for name in module_names}
        for name in module_names:
            sys.modules[name] = types.ModuleType(name)

        course_metadata_module = sys.modules["cms.djangoapps.models.settings.course_metadata"]

        class Field:
            def __init__(self, name):
                self.name = name

        class BlockWithFields:
            fields = {
                "display_name": Field("display_name"),
                "estimated_time": Field("estimated_time"),
                "override_estimated_time": Field("override_estimated_time"),
                "show_estimated_time": Field("show_estimated_time"),
                "estimated_time_video_url": Field("estimated_time_video_url"),
                "estimated_time_video_duration": Field("estimated_time_video_duration"),
            }

        class CourseMetadata:
            requested_filter_fields = None

            @classmethod
            def fetch_all(cls, _block, filter_fields=None):
                cls.requested_filter_fields = filter_fields
                return {field_name: {} for field_name in filter_fields}

        course_metadata_module.CourseMetadata = CourseMetadata

        cms_overrides = importlib.import_module("estimated_time_to_complete.cms_overrides")
        cms_overrides.patch_course_metadata_fetch_all()
        result = CourseMetadata.fetch_all(BlockWithFields())

        self.assertEqual(result, {"display_name": {}})
        self.assertEqual(CourseMetadata.requested_filter_fields, ["display_name"])
        self.assertEqual(
            CourseMetadata.fetch_all(
                BlockWithFields(),
                filter_fields=["estimated_time", "show_estimated_time", "estimated_time_video_url"],
            ),
            {},
        )

        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def test_create_xblock_info_does_not_aggregate_estimates(self):
        class BadBlock:
            @property
            def estimated_time(self):
                raise ValueError("should not read estimated fields")

        cms_overrides = importlib.import_module("estimated_time_to_complete.cms_overrides")

        self.assertEqual(
            cms_overrides.create_xblock_info(lambda _block: {"id": "unit"}, BadBlock()),
            {"id": "unit"},
        )

    def test_video_save_hook_calls_original_then_syncs_metadata(self):
        module_names = [
            "xmodule",
            "xmodule.video_block",
            "xmodule.video_block.video_block",
            "estimated_time_to_complete.cache",
            "estimated_time_to_complete.video_duration",
        ]
        originals = {name: sys.modules.get(name) for name in module_names}
        for name in module_names:
            sys.modules[name] = types.ModuleType(name)

        calls = []
        invalidated = []

        class Location:
            course_key = "course-v1:test+course+run"

        class VideoBlock:
            location = Location()

            def editor_saved(self, user, old_metadata, old_content):
                calls.append(("original", user, old_metadata, old_content))
                return "saved"

        sys.modules["xmodule.video_block.video_block"].VideoBlock = VideoBlock
        sys.modules[
            "estimated_time_to_complete.cache"
        ].invalidate_course_outline_cache = invalidated.append

        def sync_video_duration_metadata(block):
            calls.append(("sync", block))
            return types.SimpleNamespace(
                video_url="https://youtu.be/new-video",
                source_key="https://youtu.be/new-video",
                provider="youtube",
                duration_seconds=125,
                lookup_triggered=True,
                cached=False,
                skipped=False,
                failed=False,
                metadata_changed=True,
                reason="refreshed",
            )

        sys.modules[
            "estimated_time_to_complete.video_duration"
        ].sync_video_duration_metadata = sync_video_duration_metadata

        cms_overrides = importlib.import_module("estimated_time_to_complete.cms_overrides")
        cms_overrides.patch_video_duration_save_hook()
        video = VideoBlock()

        self.assertEqual(video.editor_saved("user", {"old": True}, {"data": True}), "saved")
        self.assertEqual(calls[0], ("original", "user", {"old": True}, {"data": True}))
        self.assertEqual(calls[1], ("sync", video))
        self.assertEqual(invalidated, ["course-v1:test+course+run"])

        for name, original in originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def test_ready_applies_runtime_patches_in_lms(self):
        called = []
        sys.modules["django.conf"].settings.SERVICE_VARIANT = "lms"
        runtime = types.ModuleType("estimated_time_to_complete.runtime")
        runtime.apply_runtime_patches = lambda: called.append(True)
        sys.modules["estimated_time_to_complete.runtime"] = runtime

        apps = importlib.import_module("estimated_time_to_complete.apps")
        apps.EstimatedTimeConfig().ready()

        self.assertEqual(called, [True])


if __name__ == "__main__":
    unittest.main()
