import React, { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Spinner, Stack } from '@openedx/paragon';

import { getUnitEstimate } from './api';
import { formatDurationLong, getEstimateMinutes } from './duration';

const AuthoringUnitEstimatedTime = ({ blockId, className }) => {
  const [minutes, setMinutes] = useState(null);
  const [loading, setLoading] = useState(Boolean(blockId));
  const estimateClassName = [
    className,
    'small',
    'font-italic',
    'text-info-500',
  ].filter(Boolean).join(' ');

  useEffect(() => {
    let active = true;
    if (!blockId) {
      setLoading(false);
      setMinutes(null);
      return undefined;
    }

    setLoading(true);
    getUnitEstimate(blockId)
      .then((data) => {
        if (active) {
          setMinutes(getEstimateMinutes(data));
        }
      })
      .catch(() => {
        if (active) {
          setMinutes(null);
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [blockId]);

  if (loading) {
    return (
      <Stack direction="horizontal" gap={2} className={estimateClassName}>
        <Spinner animation="border" screenReaderText="Loading estimated time" size="sm" />
        <span>Loading estimated time</span>
      </Stack>
    );
  }

  if (!minutes) {
    return null;
  }

  const formatted = formatDurationLong(minutes);
  return (
    <p className={estimateClassName} role="note" aria-label={`Estimated time: ${formatted}`}>
      Estimated time: {formatted}
    </p>
  );
};

AuthoringUnitEstimatedTime.defaultProps = {
  blockId: null,
  className: 'estimated-time-authoring-unit-title mt-n6 pt-5 mb-3',
};

AuthoringUnitEstimatedTime.propTypes = {
  blockId: PropTypes.string,
  className: PropTypes.string,
};

export default AuthoringUnitEstimatedTime;
