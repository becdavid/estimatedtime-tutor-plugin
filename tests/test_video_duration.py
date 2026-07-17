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

video_duration = importlib.import_module("estimated_time_to_complete.video_duration")


@dataclass
class VideoBlock:
    category: str = "video"
    youtube_id_1_0: str = "youtube-video"
    edx_video_id: str = ""
    html5_sources: list[str] = field(default_factory=list)
    estimated_time_video_url: str = ""
    estimated_time_video_duration: int = 0


def _mp4_box(name: bytes, payload: bytes) -> bytes:
    return (len(payload) + 8).to_bytes(4, "big") + name + payload


def _mp4_with_mvhd_duration(seconds: int, timescale: int = 1000) -> bytes:
    mvhd_payload = (
        b"\x00\x00\x00\x00"
        + (0).to_bytes(4, "big")
        + (0).to_bytes(4, "big")
        + timescale.to_bytes(4, "big")
        + (seconds * timescale).to_bytes(4, "big")
    )
    return _mp4_box(b"ftyp", b"isom") + _mp4_box(b"moov", _mp4_box(b"mvhd", mvhd_payload))


class VideoDurationTests(unittest.TestCase):
    def test_parses_youtube_duration_values(self):
        self.assertEqual(video_duration.parse_youtube_iso8601_duration("PT1H2M3S"), 3723)
        self.assertEqual(video_duration.parse_youtube_iso8601_duration("PT15M"), 900)
        self.assertEqual(video_duration.parse_youtube_iso8601_duration("PT45S"), 45)
        self.assertEqual(video_duration.parse_youtube_iso8601_duration("not-a-duration"), 0)

    def test_normalizes_youtube_urls_and_ids(self):
        self.assertEqual(
            video_duration.canonical_youtube_url(
                video_duration.youtube_id_from_value("https://www.youtube.com/watch?v=abc123")
            ),
            "https://youtu.be/abc123",
        )
        self.assertEqual(
            video_duration.canonical_youtube_url(
                video_duration.youtube_id_from_value("https://youtu.be/xyz789?t=12")
            ),
            "https://youtu.be/xyz789",
        )
        self.assertEqual(
            video_duration.youtube_id_from_value("abc123", allow_plain_id=True), "abc123"
        )

    def test_url_change_triggers_lookup_once_and_persists_metadata(self):
        calls = []
        block = VideoBlock(youtube_id_1_0="new-video")

        first = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda youtube_id: calls.append(youtube_id) or 125,
        )
        second = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda youtube_id: calls.append(youtube_id) or 200,
        )

        self.assertEqual(calls, ["new-video"])
        self.assertTrue(first.lookup_triggered)
        self.assertTrue(first.metadata_written)
        self.assertEqual(block.estimated_time_video_url, "https://youtu.be/new-video")
        self.assertEqual(block.estimated_time_video_duration, 125)
        self.assertTrue(second.cached)
        self.assertTrue(second.skipped)
        self.assertEqual(second.duration_seconds, 125)

    def test_same_url_after_failed_lookup_skips_repeated_youtube_call(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="new-video",
            estimated_time_video_url="https://youtu.be/new-video",
            estimated_time_video_duration=0,
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda youtube_id: calls.append(youtube_id) or 125,
        )

        self.assertEqual(calls, [])
        self.assertTrue(result.skipped)
        self.assertEqual(result.reason, "previous-lookup-failed")

    def test_force_refresh_bypasses_cached_duration(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="new-video",
            estimated_time_video_url="https://youtu.be/new-video",
            estimated_time_video_duration=125,
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda youtube_id: calls.append(youtube_id) or 200,
            force=True,
        )

        self.assertEqual(calls, ["new-video"])
        self.assertTrue(result.lookup_triggered)
        self.assertTrue(result.metadata_written)
        self.assertEqual(block.estimated_time_video_duration, 200)

    def test_failed_lookup_stores_current_url_and_clears_stale_duration(self):
        block = VideoBlock(
            youtube_id_1_0="new-video",
            estimated_time_video_url="https://youtu.be/old-video",
            estimated_time_video_duration=91,
        )

        result = video_duration.sync_video_duration_metadata(block, fetcher=lambda _youtube_id: 0)

        self.assertTrue(result.lookup_triggered)
        self.assertTrue(result.failed)
        self.assertTrue(result.metadata_written)
        self.assertEqual(block.estimated_time_video_url, "https://youtu.be/new-video")
        self.assertEqual(block.estimated_time_video_duration, 0)

    def test_val_managed_video_resolves_duration_from_edxval(self):
        calls = []
        block = VideoBlock(youtube_id_1_0="", edx_video_id="aws-val-video")

        result = video_duration.sync_video_duration_metadata(
            block,
            val_fetcher=lambda edx_video_id: calls.append(edx_video_id) or 187,
        )

        self.assertEqual(calls, ["aws-val-video"])
        self.assertTrue(result.lookup_triggered)
        self.assertTrue(result.metadata_written)
        self.assertEqual(result.provider, "edxval")
        self.assertEqual(block.estimated_time_video_url, "edxval:aws-val-video")
        self.assertEqual(block.estimated_time_video_duration, 187)

    def test_direct_aws_html5_url_resolves_duration_with_normalized_source_key(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="",
            html5_sources=["https://cdn.example.com/videos/clip.mp4?token=secret#fragment"],
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            html5_fetcher=lambda url: calls.append(url) or 211,
        )

        self.assertEqual(calls, ["https://cdn.example.com/videos/clip.mp4?token=secret#fragment"])
        self.assertTrue(result.lookup_triggered)
        self.assertTrue(result.metadata_written)
        self.assertEqual(result.provider, "html5")
        self.assertEqual(
            block.estimated_time_video_url, "html5:https://cdn.example.com/videos/clip.mp4"
        )
        self.assertEqual(block.estimated_time_video_duration, 211)

    def test_direct_cloudfront_html5_source_can_be_object_shaped(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="",
            html5_sources=[
                {
                    "url": "https://d111111abcdef8.cloudfront.net/private/video?Policy=secret",
                    "type": "video/mp4",
                },
            ],
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            html5_fetcher=lambda url: calls.append(url) or 211,
        )

        self.assertEqual(
            calls, ["https://d111111abcdef8.cloudfront.net/private/video?Policy=secret"]
        )
        self.assertEqual(result.provider, "html5")
        self.assertEqual(
            block.estimated_time_video_url,
            "html5:https://d111111abcdef8.cloudfront.net/private/video",
        )
        self.assertEqual(block.estimated_time_video_duration, 211)

    def test_direct_cloudfront_html5_source_can_be_json_shaped(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="",
            html5_sources='[{"url": "https://d111111abcdef8.cloudfront.net/video.mp4?Signature=secret"}]',
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            html5_fetcher=lambda url: calls.append(url) or 211,
        )

        self.assertEqual(
            calls, ["https://d111111abcdef8.cloudfront.net/video.mp4?Signature=secret"]
        )
        self.assertEqual(result.provider, "html5")
        self.assertEqual(
            block.estimated_time_video_url, "html5:https://d111111abcdef8.cloudfront.net/video.mp4"
        )

    def test_youtube_remains_primary_when_aws_sources_exist(self):
        youtube_calls = []
        val_calls = []
        html5_calls = []
        block = VideoBlock(
            youtube_id_1_0="youtube-video",
            edx_video_id="aws-val-video",
            html5_sources=["https://cdn.example.com/videos/clip.mp4"],
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda youtube_id: youtube_calls.append(youtube_id) or 125,
            val_fetcher=lambda edx_video_id: val_calls.append(edx_video_id) or 187,
            html5_fetcher=lambda url: html5_calls.append(url) or 211,
        )

        self.assertEqual(youtube_calls, ["youtube-video"])
        self.assertEqual(val_calls, [])
        self.assertEqual(html5_calls, [])
        self.assertEqual(result.provider, "youtube")
        self.assertEqual(block.estimated_time_video_url, "https://youtu.be/youtube-video")
        self.assertEqual(block.estimated_time_video_duration, 125)

    def test_youtube_failure_falls_back_to_val_then_html5_sources(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="youtube-video",
            edx_video_id="aws-val-video",
            html5_sources=["https://cdn.example.com/videos/clip.mp4"],
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda youtube_id: calls.append(("youtube", youtube_id)) or 0,
            val_fetcher=lambda edx_video_id: calls.append(("edxval", edx_video_id)) or 187,
            html5_fetcher=lambda url: calls.append(("html5", url)) or 211,
        )

        self.assertEqual(calls, [("youtube", "youtube-video"), ("edxval", "aws-val-video")])
        self.assertEqual(result.provider, "edxval")
        self.assertEqual(block.estimated_time_video_url, "edxval:aws-val-video")
        self.assertEqual(block.estimated_time_video_duration, 187)

    def test_val_failure_falls_back_to_direct_html5_source(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="",
            edx_video_id="aws-val-video",
            html5_sources=["https://cdn.example.com/videos/clip.mp4"],
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            val_fetcher=lambda edx_video_id: calls.append(("edxval", edx_video_id)) or 0,
            html5_fetcher=lambda url: calls.append(("html5", url)) or 211,
        )

        self.assertEqual(
            calls,
            [("edxval", "aws-val-video"), ("html5", "https://cdn.example.com/videos/clip.mp4")],
        )
        self.assertEqual(result.provider, "html5")
        self.assertEqual(
            block.estimated_time_video_url, "html5:https://cdn.example.com/videos/clip.mp4"
        )
        self.assertEqual(block.estimated_time_video_duration, 211)

    def test_same_direct_source_after_failed_lookup_skips_repeated_call(self):
        calls = []
        block = VideoBlock(
            youtube_id_1_0="",
            html5_sources=["https://cdn.example.com/videos/clip.mp4?token=secret"],
            estimated_time_video_url="html5:https://cdn.example.com/videos/clip.mp4",
            estimated_time_video_duration=0,
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            html5_fetcher=lambda url: calls.append(url) or 211,
        )

        self.assertEqual(calls, [])
        self.assertTrue(result.skipped)
        self.assertEqual(result.reason, "previous-lookup-failed")

    def test_missing_direct_source_metadata_stores_zero_and_uses_safe_failure(self):
        block = VideoBlock(
            youtube_id_1_0="",
            html5_sources=["https://cdn.example.com/videos/clip.mp4?token=secret"],
            estimated_time_video_url="html5:https://cdn.example.com/videos/old.mp4",
            estimated_time_video_duration=91,
        )

        result = video_duration.sync_video_duration_metadata(block, html5_fetcher=lambda _url: 0)

        self.assertTrue(result.lookup_triggered)
        self.assertTrue(result.failed)
        self.assertTrue(result.metadata_written)
        self.assertEqual(
            block.estimated_time_video_url, "html5:https://cdn.example.com/videos/clip.mp4"
        )
        self.assertEqual(block.estimated_time_video_duration, 0)

    def test_sample_youtube_id_is_ignored_when_aws_source_present(self):
        block = VideoBlock(
            youtube_id_1_0="3_yD_cEKoCk",
            edx_video_id="aws-val-video",
        )

        result = video_duration.sync_video_duration_metadata(
            block,
            fetcher=lambda _youtube_id: self.fail("placeholder YouTube ID should not be fetched"),
            val_fetcher=lambda _edx_video_id: 187,
        )

        self.assertEqual(result.provider, "edxval")
        self.assertEqual(block.estimated_time_video_url, "edxval:aws-val-video")

    def test_fetch_youtube_duration_reads_content_details(self):
        original_settings = video_duration.settings
        original_requests = sys.modules.get("requests")
        calls = []
        requests = types.ModuleType("requests")

        class Response:
            status_code = 200

            def json(self):
                return {"items": [{"contentDetails": {"duration": "PT2M5S"}}]}

        def get(url, params, timeout, headers):
            calls.append((url, params, timeout, headers))
            return Response()

        requests.get = get
        sys.modules["requests"] = requests
        video_duration.settings = types.SimpleNamespace(
            YOUTUBE_API_KEY="api-key",
            YOUTUBE={"METADATA_URL": "youtube.example/metadata", "TEST_TIMEOUT": 1500},
        )

        try:
            self.assertEqual(video_duration.fetch_youtube_duration_seconds("youtube-video"), 125)
            self.assertEqual(calls[0][0], "https://youtube.example/metadata")
            self.assertEqual(calls[0][1]["id"], "youtube-video")
            self.assertEqual(calls[0][1]["part"], "contentDetails")
        finally:
            video_duration.settings = original_settings
            if original_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = original_requests

    def test_fetch_edxval_duration_reads_video_info(self):
        original_edxval = sys.modules.get("edxval")
        original_edxval_api = sys.modules.get("edxval.api")
        edxval = types.ModuleType("edxval")
        edxval.__path__ = []
        edxval_api = types.ModuleType("edxval.api")
        calls = []
        edxval_api.get_video_info = lambda video_id: calls.append(video_id) or {"duration": 188}
        sys.modules["edxval"] = edxval
        sys.modules["edxval.api"] = edxval_api

        try:
            self.assertEqual(video_duration.fetch_edxval_duration_seconds("aws-val-video"), 188)
            self.assertEqual(calls, ["aws-val-video"])
        finally:
            if original_edxval is None:
                sys.modules.pop("edxval", None)
            else:
                sys.modules["edxval"] = original_edxval
            if original_edxval_api is None:
                sys.modules.pop("edxval.api", None)
            else:
                sys.modules["edxval.api"] = original_edxval_api

    def test_fetch_hls_duration_sums_extinf_values(self):
        original_requests = sys.modules.get("requests")
        requests = types.ModuleType("requests")
        manifest = b"#EXTM3U\n#EXTINF:4.5,\nsegment-1.ts\n#EXTINF:5.25,\nsegment-2.ts\n"

        class Response:
            status_code = 200
            headers = {"Content-Length": str(len(manifest))}

            def iter_content(self, chunk_size=65536):
                yield manifest

        requests.get = lambda *args, **kwargs: Response()
        sys.modules["requests"] = requests

        try:
            self.assertEqual(
                video_duration.fetch_hls_duration_seconds("https://cdn.example.com/video.m3u8"), 10
            )
        finally:
            if original_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = original_requests

    def test_fetch_mp4_duration_reads_bounded_range_metadata(self):
        original_requests = sys.modules.get("requests")
        requests = types.ModuleType("requests")
        mp4_data = _mp4_with_mvhd_duration(211)
        calls = []

        class Response:
            status_code = 206
            headers = {
                "Content-Range": f"bytes 0-{len(mp4_data) - 1}/{len(mp4_data)}",
                "Content-Length": str(len(mp4_data)),
            }

            def iter_content(self, chunk_size=65536):
                yield mp4_data

        def get(url, timeout, headers, stream):
            calls.append((url, timeout, headers, stream))
            return Response()

        requests.get = get
        sys.modules["requests"] = requests

        try:
            self.assertEqual(
                video_duration.fetch_mp4_duration_seconds("https://cdn.example.com/video.mp4"), 211
            )
            self.assertEqual(
                calls[0][2]["Range"], f"bytes=0-{video_duration.DIRECT_VIDEO_RANGE_BYTES - 1}"
            )
        finally:
            if original_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = original_requests

    def test_fetch_extensionless_cloudfront_mp4_duration_reads_bounded_metadata(self):
        original_requests = sys.modules.get("requests")
        requests = types.ModuleType("requests")
        mp4_data = _mp4_with_mvhd_duration(211)
        calls = []

        class Response:
            status_code = 206
            headers = {
                "Content-Range": f"bytes 0-{len(mp4_data) - 1}/{len(mp4_data)}",
                "Content-Length": str(len(mp4_data)),
                "Content-Type": "video/mp4",
            }

            def iter_content(self, chunk_size=65536):
                yield mp4_data

        def get(url, timeout, headers, stream):
            calls.append((url, timeout, headers, stream))
            return Response()

        requests.get = get
        sys.modules["requests"] = requests

        try:
            self.assertEqual(
                video_duration.fetch_html5_duration_seconds(
                    "https://d111111abcdef8.cloudfront.net/private/video"
                ),
                211,
            )
            self.assertEqual(
                calls[0][2]["Range"], f"bytes=0-{video_duration.DIRECT_VIDEO_RANGE_BYTES - 1}"
            )
        finally:
            if original_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = original_requests

    def test_fetch_extensionless_cloudfront_hls_duration_reads_manifest(self):
        original_requests = sys.modules.get("requests")
        requests = types.ModuleType("requests")
        manifest = b"#EXTM3U\n#EXTINF:10.1,\nsegment-1.ts\n#EXTINF:9.4,\nsegment-2.ts\n"

        class Response:
            status_code = 200
            headers = {
                "Content-Length": str(len(manifest)),
                "Content-Type": "application/vnd.apple.mpegurl",
            }

            def iter_content(self, chunk_size=65536):
                yield manifest

        requests.get = lambda *args, **kwargs: Response()
        sys.modules["requests"] = requests

        try:
            self.assertEqual(
                video_duration.fetch_html5_duration_seconds(
                    "https://d111111abcdef8.cloudfront.net/private/playlist"
                ),
                20,
            )
        finally:
            if original_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = original_requests


class BackfillCommandTests(unittest.TestCase):
    def setUp(self):
        self.module_names = [
            "django",
            "django.core",
            "django.core.management",
            "django.core.management.base",
            "opaque_keys",
            "opaque_keys.edx",
            "opaque_keys.edx.keys",
            "xmodule",
            "xmodule.modulestore",
            "xmodule.modulestore.django",
            "estimated_time_to_complete.cache",
            "estimated_time_to_complete.management.commands.refresh_estimated_time_video_durations",
        ]
        self.originals = {name: sys.modules.get(name) for name in self.module_names}
        for name in self.module_names:
            if (
                name
                != "estimated_time_to_complete.management.commands.refresh_estimated_time_video_durations"
            ):
                sys.modules[name] = types.ModuleType(name)
        sys.modules.pop(
            "estimated_time_to_complete.management.commands.refresh_estimated_time_video_durations",
            None,
        )

        class Stream:
            def __init__(self):
                self.lines = []

            def write(self, value):
                self.lines.append(value)

        class BaseCommand:
            def __init__(self):
                self.stdout = Stream()
                self.stderr = Stream()

        class CommandError(Exception):
            pass

        class CourseKey:
            @classmethod
            def from_string(cls, value):
                if value == "invalid":
                    raise ValueError("bad course key")
                return value

        class ModuleStoreEnum:
            class UserID:
                mgmt_command = "mgmt"

        self.invalidated = []
        sys.modules["django.core.management.base"].BaseCommand = BaseCommand
        sys.modules["django.core.management.base"].CommandError = CommandError
        sys.modules["opaque_keys.edx.keys"].CourseKey = CourseKey
        sys.modules["xmodule.modulestore"].ModuleStoreEnum = ModuleStoreEnum
        sys.modules[
            "estimated_time_to_complete.cache"
        ].invalidate_course_outline_cache = self.invalidated.append

    def tearDown(self):
        for name, original in self.originals.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original

    def test_backfill_dry_run_restores_metadata_without_persisting(self):
        video = VideoBlock(youtube_id_1_0="new-video")
        store = self._store_with_videos([video])
        calls = []

        command_module = self._import_command(store)

        def sync(block, force=False):
            calls.append(force)
            block.estimated_time_video_url = "https://youtu.be/new-video"
            block.estimated_time_video_duration = 125
            return types.SimpleNamespace(
                metadata_changed=True,
                duration_seconds=125,
                video_url="https://youtu.be/new-video",
                source_key="https://youtu.be/new-video",
                failed=False,
            )

        command_module.sync_video_duration_metadata = sync
        command = command_module.Command()
        command.handle(dry_run=True, force=False, limit=0, sleep_ms=0, courses=[])

        self.assertEqual(calls, [False])
        self.assertEqual(store.updated, [])
        self.assertEqual(self.invalidated, [])
        self.assertEqual(video.estimated_time_video_url, "")
        self.assertEqual(video.estimated_time_video_duration, 0)

    def test_backfill_persists_changed_metadata_and_invalidates_cache(self):
        video = VideoBlock(youtube_id_1_0="new-video")
        store = self._store_with_videos([video])

        command_module = self._import_command(store)

        def sync(block, force=False):
            block.estimated_time_video_url = "https://youtu.be/new-video"
            block.estimated_time_video_duration = 125
            return types.SimpleNamespace(
                metadata_changed=True,
                duration_seconds=125,
                video_url="https://youtu.be/new-video",
                source_key="https://youtu.be/new-video",
                failed=False,
            )

        command_module.sync_video_duration_metadata = sync
        command = command_module.Command()
        command.handle(
            dry_run=False, force=True, limit=0, sleep_ms=0, courses=["course-v1:test+course+run"]
        )

        self.assertEqual(store.updated, [(video, "mgmt")])
        self.assertEqual(self.invalidated, ["course-v1:test+course+run"])

    def _import_command(self, store):
        sys.modules["xmodule.modulestore.django"].modulestore = lambda: store
        return importlib.import_module(
            "estimated_time_to_complete.management.commands.refresh_estimated_time_video_durations"
        )

    def _store_with_videos(self, videos):
        class Store:
            def __init__(self):
                self.updated = []

            def get_courses(self):
                return [types.SimpleNamespace(id="course-v1:test+course+run")]

            def get_items(self, course_key, qualifiers):
                self.course_key = course_key
                self.qualifiers = qualifiers
                return videos

            def update_item(self, video, user_id):
                self.updated.append((video, user_id))

        return Store()


if __name__ == "__main__":
    unittest.main()
