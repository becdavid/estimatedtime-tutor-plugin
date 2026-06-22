"""Runtime patches that expose estimate metadata through existing APIs."""

from __future__ import annotations

from functools import wraps
from importlib import import_module
from typing import Any

from .estimates import (
    ESTIMATE_FIELD_NAMES,
    RAW_ESTIMATE_FIELD_NAMES,
    EstimateContext,
    estimate_serialized_block_tree,
)


_PATCHED = False


def _load_xblock(block_id: Any):
    try:
        from opaque_keys.edx.keys import UsageKey
        from xmodule.modulestore.django import modulestore
    except Exception:
        return None

    try:
        usage_key = block_id if not isinstance(block_id, str) else UsageKey.from_string(block_id)
        return modulestore().get_item(usage_key)
    except Exception:
        return None


class RuntimeEstimateContext:
    """Request-scoped LMS annotation context."""

    def __init__(self):
        self.estimates = EstimateContext()
        self._xblock_cache: dict[str, Any | None] = {}

    def get_xblock(self, block_id: Any):
        if not block_id:
            return None

        cache_key = str(block_id)
        if cache_key not in self._xblock_cache:
            self._xblock_cache[cache_key] = _load_xblock(block_id)
        return self._xblock_cache[cache_key]

    def annotate_mapping(self, data: dict[str, Any], block_id: Any | None = None) -> dict[str, Any]:
        lookup = block_id or data.get("id") or data.get("block_id") or data.get("usage_key")
        xblock = self.get_xblock(lookup)
        if xblock is not None:
            data.update(self.estimates.estimate_payload(xblock))
        return data

    def annotate_tree(self, node: Any):
        if isinstance(node, dict):
            self.annotate_mapping(node)
            for key in ("children", "sections", "sequences", "units", "blocks"):
                value = node.get(key)
                if isinstance(value, list):
                    for child in value:
                        self.annotate_tree(child)
                elif isinstance(value, dict):
                    for child in value.values():
                        self.annotate_tree(child)

    def annotate_serialized_tree(self, node: Any):
        if isinstance(node, dict):
            estimate_serialized_block_tree(node, self.estimates.config)


def _get_xblock(block_id: Any, context: RuntimeEstimateContext | None = None):
    return (context or RuntimeEstimateContext()).get_xblock(block_id)


def _annotate_mapping(
    data: dict[str, Any],
    block_id: Any | None = None,
    context: RuntimeEstimateContext | None = None,
) -> dict[str, Any]:
    return (context or RuntimeEstimateContext()).annotate_mapping(data, block_id)


def _annotate_tree(node: Any, context: RuntimeEstimateContext | None = None):
    (context or RuntimeEstimateContext()).annotate_tree(node)


def _copy_estimate_fields(source: dict[str, Any], target: dict[str, Any]):
    for field_name in ESTIMATE_FIELD_NAMES:
        if field_name in source:
            target[field_name] = source[field_name]


def _patch_course_blocks_serializer():
    try:
        serializers = import_module("lms.djangoapps.course_api.blocks.serializers")
    except Exception:
        return

    supported_field_type = getattr(serializers, "SupportedFieldType", None)
    supported_fields = getattr(serializers, "SUPPORTED_FIELDS", None)
    if supported_field_type is not None and isinstance(supported_fields, list):
        requested_names = {
            getattr(field, "requested_field_name", None)
            for field in supported_fields
        }
        for field_name in (
            *RAW_ESTIMATE_FIELD_NAMES,
        ):
            if field_name not in requested_names:
                supported_fields.append(supported_field_type(field_name))

    allowed_fields = getattr(serializers, "FIELDS_ALLOWED_IN_AUTH_DENIED_CONTENT", None)
    if isinstance(allowed_fields, list):
        for field_name in ("estimated_time", "estimated_time_minutes", "show_estimated_time"):
            if field_name not in allowed_fields:
                allowed_fields.append(field_name)


def _patch_course_outline_tree():
    try:
        utils = import_module("openedx.features.course_experience.utils")
    except Exception:
        return

    get_blocks = getattr(utils, "get_blocks", None)
    if get_blocks and not getattr(get_blocks, "_estimated_time_patched", False):

        @wraps(get_blocks)
        def get_blocks_with_estimate_fields(*args, **kwargs):
            requested_fields = list(kwargs.get("requested_fields") or [])
            for field_name in RAW_ESTIMATE_FIELD_NAMES:
                if field_name not in requested_fields:
                    requested_fields.append(field_name)
            kwargs["requested_fields"] = requested_fields
            return get_blocks(*args, **kwargs)

        get_blocks_with_estimate_fields._estimated_time_patched = True
        utils.get_blocks = get_blocks_with_estimate_fields


def _patch_course_home_outline_serializer():
    try:
        serializers = import_module("lms.djangoapps.course_home_api.outline.serializers")
    except Exception:
        return

    serializer = getattr(serializers, "CourseBlockSerializer", None)
    original = getattr(serializer, "get_blocks", None) if serializer else None
    if not original or getattr(original, "_estimated_time_patched", False):
        return

    @wraps(original)
    def get_blocks(self, block, *args, **kwargs):
        data = original(self, block, *args, **kwargs)
        if isinstance(data, dict) and isinstance(block, dict):
            block_data = data.get(block.get("id"))
            if isinstance(block_data, dict):
                _copy_estimate_fields(block, block_data)
        return data

    get_blocks._estimated_time_patched = True
    serializer.get_blocks = get_blocks


def _patch_sequence_metadata():
    try:
        views = import_module("openedx.core.djangoapps.courseware_api.views")
    except Exception:
        return

    sequence_metadata = getattr(views, "SequenceMetadata", None)
    original = getattr(sequence_metadata, "get", None) if sequence_metadata else None
    if not original or getattr(original, "_estimated_time_patched", False):
        return

    @wraps(original)
    def get(self, request, *args, **kwargs):
        response = original(self, request, *args, **kwargs)
        data = getattr(response, "data", None)
        if isinstance(data, dict):
            context = RuntimeEstimateContext()
            for item in data.get("items", []) or []:
                if isinstance(item, dict):
                    _annotate_mapping(item, context=context)
        return response

    get._estimated_time_patched = True
    sequence_metadata.get = get


def apply_runtime_patches():
    """Patch imported Open edX serializers/views once per process."""

    global _PATCHED
    if _PATCHED:
        return
    _PATCHED = True
    _patch_course_blocks_serializer()
    _patch_course_outline_tree()
    _patch_course_home_outline_serializer()
    _patch_sequence_metadata()
