import * as React from 'react';

export function coerceMinutes(value: unknown): number | null;
export function formatDurationCompact(value: unknown): string;
export function formatDurationLong(value: unknown): string;
export function getDefaultEstimateMinutes(source: unknown): number | null;
export function getEstimateMinutes(source: unknown): number | null;
export function shouldShowEstimate(source: unknown): boolean;
export function syncEstimatedTimeVideoDuration(blockId: string, videoUrl?: string): Promise<Record<string, unknown> | null>;
export const AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT: string;
export function requestAuthoringUnitEstimateRefresh(detail?: { blockId?: string, reason?: string }): boolean;

export interface EstimatedTimeBadgeProps {
  minutes: number | string;
  labelPrefix?: string;
  className?: string;
}

export const EstimatedTimeBadge: React.FC<EstimatedTimeBadgeProps>;
export const EstimatedTimeForBlock: React.FC<{
  block?: Record<string, unknown> | null;
  labelPrefix?: string;
  className?: string;
  display?: 'badge' | 'text';
  textPrefix?: string;
}>;
export const AuthoringUnitEstimatedTime: React.FC<{
  blockId?: string | null;
  className?: string;
  refreshKey?: string | number | boolean | null;
}>;

export interface UnitEstimatedTimeProps {
  unit?: Record<string, unknown> | null;
  className?: string;
}

export const UnitEstimatedTime: React.FC<UnitEstimatedTimeProps>;
export const UnitEstimatedTimeTitleWrapper: React.FC<{
  component: React.ReactNode;
  unit?: Record<string, unknown> | null;
}>;
export const UnitEstimatedTimeTitleWidget: React.FC<{
  unit?: Record<string, unknown> | null;
}>;
export const UnitEstimatedTimeEditor: React.FC<{
  blockId?: string | null;
  isUnitVerticalType?: boolean;
  readOnly?: boolean;
}>;
export const CourseHomeOutlineEstimatedTimeWrapper: React.FC<{
  component: React.ReactNode;
}>;
export const CourseOutlineSidebarEstimatedTimeWrapper: React.FC<{
  component: React.ReactNode;
}>;
