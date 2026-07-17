"""Refresh cached estimated-time video duration metadata."""

from __future__ import annotations

import logging
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from opaque_keys.edx.keys import CourseKey
from xmodule.modulestore import ModuleStoreEnum
from xmodule.modulestore.django import modulestore

from estimated_time_to_complete.cache import invalidate_course_outline_cache
from estimated_time_to_complete.identifiers import block_id
from estimated_time_to_complete.video_duration import sync_video_duration_metadata

log = logging.getLogger(__name__)

VIDEO_DURATION_METADATA_FIELDS = (
    "estimated_time_video_url",
    "estimated_time_video_duration",
)


class Command(BaseCommand):
    """Backfill cached video durations for existing video blocks."""

    help = "Refresh estimated-time cached video duration metadata for video XBlocks."

    def add_arguments(self, parser):
        parser.add_argument(
            "--course",
            action="append",
            dest="courses",
            help="Limit refresh to one course key. May be supplied more than once.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report changes without persisting XBlock metadata.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Refresh even when the stored video source already matches.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Maximum number of video blocks to scan. Defaults to all videos.",
        )
        parser.add_argument(
            "--sleep-ms",
            type=int,
            default=0,
            help="Milliseconds to sleep between video lookups.",
        )

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])
        force = bool(options["force"])
        limit = max(0, int(options["limit"] or 0))
        sleep_seconds = max(0, int(options["sleep_ms"] or 0)) / 1000.0

        store = modulestore()
        course_keys = self._course_keys(store, options.get("courses") or [])
        stats = {"courses": 0, "videos": 0, "updated": 0, "skipped": 0, "failed": 0}
        affected_courses = set()

        for course_key in course_keys:
            if limit and stats["videos"] >= limit:
                break
            stats["courses"] += 1
            self.stdout.write(f"Scanning {course_key}")

            try:
                videos = store.get_items(course_key, qualifiers={"category": "video"})
            except Exception as exc:
                stats["failed"] += 1
                log.exception("Failed to list video blocks for %s", course_key)
                self.stderr.write(f"Failed to list video blocks for {course_key}: {exc}")
                continue

            for video in videos:
                if limit and stats["videos"] >= limit:
                    break
                stats["videos"] += 1
                snapshot = _snapshot_video_duration_metadata(video)

                try:
                    result = sync_video_duration_metadata(video, force=force)
                except Exception as exc:
                    _restore_video_duration_metadata(video, snapshot)
                    stats["failed"] += 1
                    log.exception(
                        "Failed to refresh video duration for %s", block_id(video, repr(video))
                    )
                    self.stderr.write(f"Failed {block_id(video, repr(video))}: {exc}")
                    continue

                if dry_run:
                    _restore_video_duration_metadata(video, snapshot)

                if result.metadata_changed:
                    stats["updated"] += 1
                    action = "Would update" if dry_run else "Updated"
                    duration = (
                        f"{result.duration_seconds}s"
                        if result.duration_seconds
                        else "fallback default"
                    )
                    source = result.source_key or result.video_url or "no video source"
                    self.stdout.write(
                        f"{action} {block_id(video, repr(video))}: {duration} from {source}"
                    )
                    if not dry_run:
                        store.update_item(video, ModuleStoreEnum.UserID.mgmt_command)
                        affected_courses.add(course_key)
                elif result.failed:
                    stats["failed"] += 1
                    source = result.source_key or result.video_url or "no video source"
                    self.stderr.write(
                        f"Failed {block_id(video, repr(video))}: {result.reason} ({source})"
                    )
                else:
                    stats["skipped"] += 1

                if sleep_seconds:
                    time.sleep(sleep_seconds)

        if not dry_run:
            for course_key in affected_courses:
                invalidate_course_outline_cache(course_key)

        summary = (
            f"Scanned {stats['videos']} videos in {stats['courses']} courses; "
            f"updated {stats['updated']}; skipped {stats['skipped']}; failed {stats['failed']}."
        )
        self.stdout.write(summary)

    def _course_keys(self, store, course_values: list[str]) -> list[Any]:
        """Return requested course keys, or every course key visible to modulestore."""

        if course_values:
            course_keys = []
            for value in course_values:
                try:
                    course_keys.append(CourseKey.from_string(value))
                except Exception as exc:
                    raise CommandError(f"Invalid course key {value!r}: {exc}") from exc
            return course_keys

        try:
            return [course.id for course in store.get_courses()]
        except Exception as exc:
            raise CommandError(f"Unable to list courses: {exc}") from exc


def _snapshot_video_duration_metadata(block: Any) -> dict[str, Any]:
    """Capture mutable video metadata so dry runs and failures can restore it."""

    return {
        field_name: getattr(block, field_name, None)
        for field_name in VIDEO_DURATION_METADATA_FIELDS
    }


def _restore_video_duration_metadata(block: Any, snapshot: dict[str, Any]) -> None:
    """Restore video metadata after dry-run probes or failed refresh attempts."""

    for field_name, value in snapshot.items():
        setattr(block, field_name, value)
