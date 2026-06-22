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
