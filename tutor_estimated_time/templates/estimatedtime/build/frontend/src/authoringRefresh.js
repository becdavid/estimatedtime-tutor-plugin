export const AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT = 'estimated-time:unit-estimate-refresh';

export function requestAuthoringUnitEstimateRefresh(detail = {}) {
  try {
    if (typeof window === 'undefined' || typeof window.dispatchEvent !== 'function') {
      return false;
    }

    window.dispatchEvent(new CustomEvent(AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT, { detail }));
    console.info('[Estimated Time] Requested authoring unit estimate refresh.', detail);
    return true;
  } catch (error) {
    console.error('[Estimated Time] Authoring unit estimate refresh event failed; continuing content flow.', {
      detail,
      error,
    });
    return false;
  }
}
