import {
  coerceMinutes,
  formatDurationCompact,
  formatDurationLong,
  getDefaultEstimateMinutes,
  getEstimateMinutes,
  shouldShowEstimate,
} from './duration';

describe('duration helpers', () => {
  it('formats minute and hour cases in long form', () => {
    expect(formatDurationLong(1)).toEqual('1 minute');
    expect(formatDurationLong(65)).toEqual('1 hour 5 minutes');
    expect(formatDurationLong(120)).toEqual('2 hours');
  });

  it('formats compact inline labels', () => {
    expect(formatDurationCompact(5)).toEqual('5 min');
    expect(formatDurationCompact(75)).toEqual('1 hr 15 min');
  });

  it('normalizes numeric and HH:MM:SS values to minutes', () => {
    expect(coerceMinutes('00:05:00')).toEqual(5);
    expect(coerceMinutes('00:05:01')).toEqual(6);
    expect(coerceMinutes(4.2)).toEqual(5);
  });

  it('reads snake_case and camelCase estimate metadata', () => {
    expect(getEstimateMinutes({ estimated_time_minutes: 9 })).toEqual(9);
    expect(getEstimateMinutes({ estimatedTimeMinutes: 11 })).toEqual(11);
    expect(getDefaultEstimateMinutes({ default_estimated_time_minutes: 7 })).toEqual(7);
    expect(shouldShowEstimate({ estimatedTimeMinutes: 3, showEstimatedTime: true })).toEqual(true);
    expect(shouldShowEstimate({ estimatedTimeMinutes: 3, showEstimatedTime: false })).toEqual(false);
  });
});
