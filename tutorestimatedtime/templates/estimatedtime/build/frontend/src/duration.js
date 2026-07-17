export function coerceMinutes(value) {
  if (value === null || value === undefined || value === '') {
    return null;
  }
  if (typeof value === 'string') {
    const durationMatch = value.match(/^(\d+):([0-5]?\d):([0-5]?\d)$/);
    if (durationMatch) {
      const hours = Number(durationMatch[1]);
      const minutes = Number(durationMatch[2]);
      const seconds = Number(durationMatch[3]);
      const totalMinutes = Math.ceil(((hours * 3600) + (minutes * 60) + seconds) / 60);
      return totalMinutes > 0 ? totalMinutes : null;
    }
  }
  const numberValue = Number(value);
  if (!Number.isFinite(numberValue)) {
    return null;
  }
  const minutes = Math.ceil(numberValue);
  return minutes > 0 ? minutes : null;
}

export function formatDurationLong(value) {
  const minutes = coerceMinutes(value);
  if (!minutes) {
    return '';
  }
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;
  const parts = [];

  if (hours) {
    parts.push(`${hours} ${hours === 1 ? 'hour' : 'hours'}`);
  }
  if (remainingMinutes) {
    parts.push(`${remainingMinutes} ${remainingMinutes === 1 ? 'minute' : 'minutes'}`);
  }
  return parts.join(' ');
}

export function formatDurationCompact(value) {
  const minutes = coerceMinutes(value);
  if (!minutes) {
    return '';
  }
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;
  const parts = [];

  if (hours) {
    parts.push(`${hours} hr`);
  }
  if (remainingMinutes) {
    parts.push(`${remainingMinutes} min`);
  }
  return parts.join(' ');
}

export function getEstimateMinutes(source) {
  if (!source) {
    return null;
  }
  return coerceMinutes(
    source.estimatedTimeMinutes
    ?? source.estimated_time_minutes
    ?? source.effortTime
    ?? source.effort_time
    ?? source.estimatedTime
    ?? source.estimated_time,
  );
}

export function getDefaultEstimateMinutes(source) {
  if (!source) {
    return null;
  }
  return coerceMinutes(
    source.defaultEstimatedTimeMinutes
    ?? source.default_estimated_time_minutes
    ?? source.defaultEstimatedTime
    ?? source.default_estimated_time,
  );
}

export function shouldShowEstimate(source) {
  if (!source) {
    return false;
  }
  const flag = source.showEstimatedTime ?? source.show_estimated_time;
  return flag !== false && Boolean(getEstimateMinutes(source));
}
