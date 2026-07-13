import React from 'react';
import PropTypes from 'prop-types';

import {
  formatDurationLong,
  getEstimateMinutes,
  shouldShowEstimate,
} from './duration';
import { useEstimatedBlock } from './EstimatedTimeForBlock';

const UnitEstimatedTime = ({ unit, className }) => {
  const estimatedUnit = useEstimatedBlock(unit);
  if (!shouldShowEstimate(estimatedUnit)) {
    return null;
  }
  const minutes = getEstimateMinutes(estimatedUnit);
  const formatted = formatDurationLong(minutes);
  return (
    <p
      className={className}
      role="note"
      aria-label={`Estimated time: ${formatted}`}
    >
      Estimated time: {formatted}
    </p>
  );
};

UnitEstimatedTime.defaultProps = {
  unit: null,
  className: 'estimated-time-unit-title small font-italic text-info-500 mt-n1 mb-3',
};

UnitEstimatedTime.propTypes = {
  unit: PropTypes.shape({}),
  className: PropTypes.string,
};

export default UnitEstimatedTime;
