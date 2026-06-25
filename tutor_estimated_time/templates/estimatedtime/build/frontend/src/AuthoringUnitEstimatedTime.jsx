import React, { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import { Spinner, Stack } from '@openedx/paragon';

import { getUnitEstimate } from './api';
import { AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT } from './authoringRefresh';
import { formatDurationLong, getEstimateMinutes } from './duration';

const REFRESH_DEBOUNCE_MS = 150;

const AuthoringUnitEstimatedTime = ({ blockId, className, refreshKey }) => {
  const [minutes, setMinutes] = useState(null);
  const [loading, setLoading] = useState(Boolean(blockId));
  const [refreshNonce, setRefreshNonce] = useState(0);
  const estimateClassName = [
    className,
    'small',
    'font-italic',
    'text-info-500',
  ].filter(Boolean).join(' ');

  useEffect(() => {
    if (typeof window === 'undefined') {
      return undefined;
    }

    const handleEstimateRefresh = () => {
      setRefreshNonce(value => value + 1);
    };

    window.addEventListener(AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT, handleEstimateRefresh);
    return () => {
      window.removeEventListener(AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT, handleEstimateRefresh);
    };
  }, []);

  useEffect(() => {
    let active = true;
    if (!blockId) {
      setLoading(false);
      setMinutes(null);
      return undefined;
    }

    const timeoutId = setTimeout(() => {
      if (!active) {
        return;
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
    }, REFRESH_DEBOUNCE_MS);

    return () => {
      active = false;
      clearTimeout(timeoutId);
    };
  }, [blockId, refreshKey, refreshNonce]);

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
  refreshKey: null,
};

AuthoringUnitEstimatedTime.propTypes = {
  blockId: PropTypes.string,
  className: PropTypes.string,
  refreshKey: PropTypes.oneOfType([
    PropTypes.number,
    PropTypes.string,
    PropTypes.bool,
  ]),
};

export default AuthoringUnitEstimatedTime;
