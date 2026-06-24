import { getConfig } from '@edx/frontend-platform';
import { getAuthenticatedHttpClient } from '@edx/frontend-platform/auth';

export function getStudioBaseUrl() {
  const config = getConfig();
  return config.STUDIO_BASE_URL || config.CMS_BASE_URL || '';
}

export function getLmsBaseUrl() {
  const config = getConfig();
  return config.LMS_BASE_URL || '';
}

export function unitEstimateUrl(blockId) {
  return `${getStudioBaseUrl()}/estimated-time/api/v1/units/${encodeURIComponent(blockId)}/`;
}

export function courseOutlineEstimateUrl(courseId) {
  return `${getLmsBaseUrl()}/estimated-time/api/v1/courses/${encodeURIComponent(courseId)}/outline/`;
}

export function videoDurationUrl(blockId) {
  return `${getStudioBaseUrl()}/estimated-time/api/v1/videos/${encodeURIComponent(blockId)}/duration/`;
}

export async function getUnitEstimate(blockId) {
  const response = await getAuthenticatedHttpClient().get(unitEstimateUrl(blockId));
  return response.data;
}

export async function getCourseOutlineEstimates(courseId) {
  const response = await getAuthenticatedHttpClient().get(courseOutlineEstimateUrl(courseId));
  return response.data;
}

export async function patchUnitEstimate(blockId, minutes, options = {}) {
  const body = {};
  if (Object.prototype.hasOwnProperty.call(options, 'showEstimatedTime')) {
    body.show_estimated_time = options.showEstimatedTime;
  }
  if (Object.prototype.hasOwnProperty.call(options, 'overrideEstimatedTimeMinutes')) {
    body.override_estimated_time_minutes = options.overrideEstimatedTimeMinutes;
  } else {
    body.override_estimated_time_minutes = minutes;
  }

  const response = await getAuthenticatedHttpClient().patch(
    unitEstimateUrl(blockId),
    body,
  );
  return response.data;
}

export async function syncEstimatedTimeVideoDuration(blockId, videoUrl = '') {
  const context = { blockId, videoUrl };
  console.info('[Estimated Time] Video duration sync requested after video save.', context);

  if (!blockId) {
    console.warn('[Estimated Time] Skipping YouTube duration sync because no video block ID was provided.', context);
    return null;
  }

  try {
    const endpoint = videoDurationUrl(blockId);
    console.info('[Estimated Time] Checking whether a YouTube API lookup is needed.', {
      ...context,
      endpoint,
    });

    const response = await getAuthenticatedHttpClient().post(endpoint, { video_url: videoUrl });
    const data = response.data || {};

    if (data.skipped) {
      console.info('[Estimated Time] YouTube API lookup skipped.', {
        ...context,
        reason: data.reason,
        cached: data.cached,
        storedVideoUrl: data.video_url,
        durationSeconds: data.duration_seconds,
      });
    }

    if (data.cached) {
      console.info('[Estimated Time] Cached video duration metadata reused.', {
        ...context,
        storedVideoUrl: data.video_url,
        durationSeconds: data.duration_seconds,
      });
    }

    if (data.lookup_triggered) {
      console.info('[Estimated Time] Video URL change detected; YouTube API lookup triggered.', {
        ...context,
        storedVideoUrl: data.video_url,
      });
    }

    if (data.lookup_triggered && data.failed) {
      console.warn('[Estimated Time] YouTube API lookup failed or returned no duration.', {
        ...context,
        reason: data.reason,
        storedVideoUrl: data.video_url,
      });
    } else if (data.lookup_triggered) {
      console.info('[Estimated Time] YouTube API lookup succeeded.', {
        ...context,
        storedVideoUrl: data.video_url,
      });
      console.info('[Estimated Time] Parsed YouTube duration value.', {
        ...context,
        durationSeconds: data.duration_seconds,
      });
    }

    if (data.metadata_written) {
      console.info('[Estimated Time] Video duration metadata written.', {
        ...context,
        storedVideoUrl: data.video_url,
        durationSeconds: data.duration_seconds,
      });
    }

    return data;
  } catch (error) {
    console.error('[Estimated Time] Video duration sync request failed; keeping existing estimate fallback.', {
      ...context,
      error,
    });
    return null;
  }
}
