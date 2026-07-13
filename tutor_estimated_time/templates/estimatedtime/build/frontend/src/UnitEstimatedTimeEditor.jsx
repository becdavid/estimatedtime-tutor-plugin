import React, { useEffect, useMemo, useState } from 'react';
import PropTypes from 'prop-types';
import {
  ActionRow,
  Alert,
  Badge,
  Button,
  Card,
  Form,
  Spinner,
  Stack,
} from '@openedx/paragon';

import { getUnitEstimate, patchUnitEstimate } from './api';
import {
  AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT,
  requestAuthoringCourseUnitStatusRefresh,
  requestAuthoringUnitEstimateRefresh,
} from './authoringRefresh';
import {
  coerceMinutes,
  formatDurationLong,
  getDefaultEstimateMinutes,
  getEstimateMinutes,
} from './duration';

const REFRESH_DEBOUNCE_MS = 150;
const SUCCESS_MESSAGE_TIMEOUT_MS = 10000;

const useUnitEstimate = (blockId) => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(Boolean(blockId));
  const [error, setError] = useState(null);
  const [refreshNonce, setRefreshNonce] = useState(0);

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
      return undefined;
    }
    const timeoutId = setTimeout(() => {
      if (!active) {
        return;
      }
      setLoading(true);
      setError(null);
      getUnitEstimate(blockId)
        .then((responseData) => {
          if (active) {
            setData(responseData);
          }
        })
        .catch((apiError) => {
          if (active) {
            const detail = apiError?.response?.data?.detail
              || apiError?.response?.data?.usage_key_string;
            setError(detail || 'Unable to load estimated time.');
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
  }, [blockId, refreshNonce]);

  return {
    data,
    error,
    loading,
    setData,
    setError,
  };
};

const UnitEstimatedTimeEditor = ({
  blockId,
  isUnitVerticalType,
  readOnly,
}) => {
  const {
    data,
    error,
    loading,
    setData,
    setError,
  } = useUnitEstimate(blockId);
  const [inputValue, setInputValue] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [displayEstimatedTime, setDisplayEstimatedTime] = useState(true);

  const effectiveMinutes = getEstimateMinutes(data);
  const defaultMinutes = getDefaultEstimateMinutes(data);
  const maxOverrideMinutes = data?.max_override_minutes ?? data?.maxOverrideMinutes ?? 600;
  const hasOverride = Boolean(data?.override_estimated_time ?? data?.overrideEstimatedTime);

  useEffect(() => {
    if (data) {
      setInputValue(hasOverride && effectiveMinutes ? String(effectiveMinutes) : '');
      setDisplayEstimatedTime(
        data.unit_show_estimated_time
        ?? data.unitShowEstimatedTime
        ?? data.show_estimated_time
        ?? data.showEstimatedTime
        ?? true,
      );
      setFieldError('');
    }
  }, [data, effectiveMinutes, hasOverride]);

  useEffect(() => {
    if (!saved) {
      return undefined;
    }

    const timeoutId = setTimeout(() => {
      setSaved(false);
    }, SUCCESS_MESSAGE_TIMEOUT_MS);

    return () => {
      clearTimeout(timeoutId);
    };
  }, [saved]);

  const validationMessage = useMemo(() => {
    if (!inputValue) {
      return '';
    }
    const parsed = Number(inputValue);
    if (!Number.isInteger(parsed)) {
      return 'Enter a whole number of minutes.';
    }
    if (parsed < 1 || parsed > maxOverrideMinutes) {
      return `Enter a value between 1 and ${maxOverrideMinutes} minutes.`;
    }
    return '';
  }, [inputValue, maxOverrideMinutes]);

  if (isUnitVerticalType === false) {
    return null;
  }

  const requestEstimatedTimeAuthoringRefresh = (reason) => {
    try {
      const detail = { blockId, reason };
      requestAuthoringUnitEstimateRefresh(detail);
      requestAuthoringCourseUnitStatusRefresh(detail);
    } catch (refreshError) {
      console.error('[Estimated Time] Failed to request authoring refresh after estimated-time update.', {
        blockId,
        reason,
        error: refreshError,
      });
    }
  };

  const submitOverride = async (event) => {
    event.preventDefault();
    setSaved(false);
    const parsed = coerceMinutes(inputValue);
    const message = validationMessage || (inputValue && !parsed ? 'Enter a whole number of minutes.' : '');
    if (message) {
      setFieldError(message);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const responseData = await patchUnitEstimate(blockId, parsed, {
        showEstimatedTime: displayEstimatedTime,
      });
      setData(responseData);
      setSaved(true);
      requestEstimatedTimeAuthoringRefresh('estimated-time-override-saved');
    } catch (apiError) {
      setError(apiError?.response?.data?.override_estimated_time_minutes || 'Unable to save estimated time.');
    } finally {
      setSaving(false);
    }
  };

  const clearOverride = async () => {
    setSaved(false);
    setSaving(true);
    setError(null);
    try {
      const responseData = await patchUnitEstimate(blockId, null, {
        showEstimatedTime: displayEstimatedTime,
      });
      setData(responseData);
      setInputValue('');
      setSaved(true);
      requestEstimatedTimeAuthoringRefresh('estimated-time-override-cleared');
    } catch (apiError) {
      setError(apiError?.response?.data?.detail || 'Unable to clear estimated time.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="estimated-time-editor-wrapper mt-3" aria-labelledby="estimated-time-editor-heading">
      <Card className="estimated-time-editor">
        <Card.Header
          title={<h3 id="estimated-time-editor-heading" className="h4 mb-0">Estimated time</h3>}
        />
        <Card.Section className="pt-2">
          <Stack gap={3}>
            {saved && (
              <Alert variant="success" className="mb-0">
                Estimated time updated.
              </Alert>
            )}

            {loading && (
              <Stack direction="horizontal" gap={2}>
                <Spinner animation="border" screenReaderText="Loading estimated time" size="sm" />
                <span className="small text-muted">Loading</span>
              </Stack>
            )}

            {!loading && data && (
              <>
                <Stack gap={1}>
                  <span className="small text-muted">
                    Default estimate: {formatDurationLong(defaultMinutes)}
                  </span>
                  <span className="small text-muted">
                    Current estimate: {formatDurationLong(effectiveMinutes)}
                  </span>
                  <span>
                    <Badge variant={hasOverride ? 'primary' : 'light'}>
                      {hasOverride ? 'Custom override' : 'Default estimate'}
                    </Badge>
                  </span>
                </Stack>

                <Form onSubmit={submitOverride}>
                  <Form.Group controlId="estimated-time-display-toggle">
                    <Form.Check
                      type="checkbox"
                      label="Display estimated time to learners"
                      checked={displayEstimatedTime}
                      disabled={readOnly || saving}
                      onChange={(event) => {
                        setDisplayEstimatedTime(event.target.checked);
                        setSaved(false);
                      }}
                    />
                  </Form.Group>

                  <Form.Group controlId="estimated-time-override-minutes">
                    <Form.Label>Custom estimate in minutes</Form.Label>
                    <Form.Control
                      type="number"
                      min="1"
                      max={maxOverrideMinutes}
                      step="1"
                      inputMode="numeric"
                      value={inputValue}
                      disabled={readOnly || saving}
                      isInvalid={Boolean(fieldError || validationMessage)}
                      onChange={(event) => {
                        setInputValue(event.target.value);
                        setFieldError('');
                        setSaved(false);
                      }}
                    />
                    {(fieldError || validationMessage) && (
                      <Form.Control.Feedback type="invalid">
                        {fieldError || validationMessage}
                      </Form.Control.Feedback>
                    )}
                  </Form.Group>

                  <ActionRow>
                    <Button
                      type="submit"
                      variant="primary"
                      disabled={readOnly || saving}
                    >
                      {saving ? 'Saving' : 'Save'}
                    </Button>
                    <Button
                      type="button"
                      variant="outline-primary"
                      disabled={readOnly || saving || !hasOverride}
                      onClick={clearOverride}
                    >
                      Clear override
                    </Button>
                  </ActionRow>
                </Form>
              </>
            )}

            {readOnly && (
              <Alert variant="info" className="mb-0">
                You do not have permission to edit this unit.
              </Alert>
            )}
            {error && (
              <Alert variant="danger" className="mb-0">
                {error}
              </Alert>
            )}
          </Stack>
        </Card.Section>
      </Card>
    </section>
  );
};

UnitEstimatedTimeEditor.defaultProps = {
  blockId: null,
  isUnitVerticalType: true,
  readOnly: false,
};

UnitEstimatedTimeEditor.propTypes = {
  blockId: PropTypes.string,
  isUnitVerticalType: PropTypes.bool,
  readOnly: PropTypes.bool,
};

export default UnitEstimatedTimeEditor;
