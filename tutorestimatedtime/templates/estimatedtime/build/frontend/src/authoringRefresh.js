export const AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT = 'estimated-time:unit-estimate-refresh';
export const AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT = 'estimated-time:course-unit-status-refresh';

function requestAuthoringRefresh(eventName, label, detail = {}) {
  // Studio surfaces touched by this plugin are patched independently at image
  // build time, so window events provide a small shared refresh bridge.
  try {
    if (typeof window === 'undefined' || typeof window.dispatchEvent !== 'function') {
      return false;
    }

    window.dispatchEvent(new CustomEvent(eventName, { detail }));
    console.info(`[Estimated Time] Requested ${label}.`, detail);
    return true;
  } catch (error) {
    console.error(`[Estimated Time] ${label} event failed; continuing content flow.`, {
      detail,
      error,
    });
    return false;
  }
}

export function requestAuthoringUnitEstimateRefresh(detail = {}) {
  return requestAuthoringRefresh(
    AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT,
    'authoring unit estimate refresh',
    detail,
  );
}

export function requestAuthoringCourseUnitStatusRefresh(detail = {}) {
  return requestAuthoringRefresh(
    AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT,
    'authoring course unit status refresh',
    detail,
  );
}
