import React from 'react';
import PropTypes from 'prop-types';
import { Badge } from '@openedx/paragon';

import { formatDurationCompact, formatDurationLong } from './duration';

const EstimatedTimeBadge = ({ minutes, labelPrefix, className }) => {
  const compact = formatDurationCompact(minutes);
  if (!compact) {
    return null;
  }
  return (
    <Badge
      variant="light"
      className={className}
      aria-label={`${labelPrefix}: ${formatDurationLong(minutes)}`}
    >
      {compact}
    </Badge>
  );
};

EstimatedTimeBadge.defaultProps = {
  labelPrefix: 'Estimated time',
  className: 'estimated-time-badge ml-2',
};

EstimatedTimeBadge.propTypes = {
  minutes: PropTypes.oneOfType([PropTypes.number, PropTypes.string]).isRequired,
  labelPrefix: PropTypes.string,
  className: PropTypes.string,
};

export default EstimatedTimeBadge;
