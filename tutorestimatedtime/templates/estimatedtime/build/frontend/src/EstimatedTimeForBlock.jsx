import React, { useEffect, useMemo, useState } from 'react';
import PropTypes from 'prop-types';

import { getCourseOutlineEstimates } from './api';
import EstimatedTimeBadge from './EstimatedTimeBadge';
import {
  formatDurationLong,
  getEstimateMinutes,
  shouldShowEstimate,
} from './duration';

const courseEstimateCache = new Map();

export function blockIdentifier(block) {
  return block?.id || block?.blockId || block?.block_id || block?.usageKey || block?.usage_key || null;
}

export function courseIdentifier(block) {
  const explicit = block?.courseId || block?.course_id || block?.courseKey || block?.course_key;
  if (explicit) {
    return explicit;
  }

  const id = blockIdentifier(block);
  if (!id || typeof id !== 'string') {
    return null;
  }
  if (id.startsWith('course-v1:')) {
    return id;
  }

  const blockMatch = id.match(/^block-v1:([^+]+)\+([^+]+)\+([^+]+)\+/);
  if (!blockMatch) {
    return null;
  }
  return `course-v1:${blockMatch[1]}+${blockMatch[2]}+${blockMatch[3]}`;
}

function requestCourseEstimates(courseId) {
  // The LMS outline may render before custom estimate fields are present on every
  // block. Cache one fallback request per course so repeated badges share it.
  if (!courseEstimateCache.has(courseId)) {
    courseEstimateCache.set(
      courseId,
      getCourseOutlineEstimates(courseId).catch(() => null),
    );
  }
  return courseEstimateCache.get(courseId);
}

export function useEstimatedBlock(block) {
  const existingMinutes = getEstimateMinutes(block);
  const blockId = blockIdentifier(block);
  const courseId = courseIdentifier(block);
  const [coursePayload, setCoursePayload] = useState(null);

  useEffect(() => {
    let mounted = true;
    if (existingMinutes || !blockId || !courseId) {
      return undefined;
    }
    requestCourseEstimates(courseId).then((payload) => {
      if (mounted) {
        setCoursePayload(payload);
      }
    });
    return () => {
      mounted = false;
    };
  }, [blockId, courseId, existingMinutes]);

  return useMemo(() => {
    if (!coursePayload) {
      return block;
    }
    const payload = coursePayload.blocks?.[blockId]
      || (blockId === courseId ? coursePayload : null);
    if (!payload) {
      return block;
    }
    return {
      ...block,
      ...payload,
    };
  }, [block, blockId, courseId, coursePayload]);
}

const EstimatedTimeForBlock = ({
  block,
  labelPrefix,
  className,
  display,
  textPrefix,
}) => {
  const estimatedBlock = useEstimatedBlock(block);
  if (!shouldShowEstimate(estimatedBlock)) {
    return null;
  }
  const minutes = getEstimateMinutes(estimatedBlock);
  if (display === 'text') {
    const prefix = textPrefix || labelPrefix || 'Estimated time';
    const formatted = formatDurationLong(minutes);
    return (
      <div className={className} role="note" aria-label={`${prefix}: ${formatted}`}>
        {prefix}: {formatted}
      </div>
    );
  }
  return (
    <EstimatedTimeBadge
      minutes={minutes}
      labelPrefix={labelPrefix || 'Estimated time'}
      className={className}
    />
  );
};

EstimatedTimeForBlock.defaultProps = {
  block: null,
  labelPrefix: 'Estimated time',
  className: 'estimated-time-badge ml-2',
  display: 'badge',
  textPrefix: 'Estimated time',
};

EstimatedTimeForBlock.propTypes = {
  block: PropTypes.shape({}),
  labelPrefix: PropTypes.string,
  className: PropTypes.string,
  display: PropTypes.oneOf(['badge', 'text']),
  textPrefix: PropTypes.string,
};

export default EstimatedTimeForBlock;
