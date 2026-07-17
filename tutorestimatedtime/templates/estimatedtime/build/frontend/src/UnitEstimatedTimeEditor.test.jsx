import React from 'react';
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';

import UnitEstimatedTimeEditor from './UnitEstimatedTimeEditor';
import * as api from './api';
import {
  AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT,
  AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT,
  requestAuthoringUnitEstimateRefresh,
} from './authoringRefresh';

jest.mock('./api');

describe('UnitEstimatedTimeEditor', () => {
  beforeEach(() => {
    jest.useRealTimers();
    jest.resetAllMocks();
    api.getUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 8,
      default_estimated_time_minutes: 6,
      override_estimated_time: true,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
    });
  });

  afterEach(() => {
    jest.restoreAllMocks();
    jest.useRealTimers();
  });

  it('loads and renders current/default estimates', async () => {
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    expect(await screen.findByText('Default estimate: 6 minutes')).toBeInTheDocument();
    expect(screen.getByText('Current estimate: 8 minutes')).toBeInTheDocument();
    expect(screen.getByLabelText('Custom estimate in minutes')).toHaveValue(8);
    expect(screen.getByLabelText('Display estimated time to learners')).toBeChecked();
    expect(screen.queryByText('Leave blank and clear the override to use the computed default.')).not.toBeInTheDocument();
  });

  it('renders backend-provided AWS-backed video default estimates', async () => {
    api.getUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 7,
      default_estimated_time_minutes: 7,
      override_estimated_time: false,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
      components: [
        {
          id: 'block-v1:video',
          block_type: 'video',
          estimated_time_minutes: 7,
          default_estimated_time_minutes: 7,
        },
      ],
    });

    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);

    expect(await screen.findByText('Default estimate: 7 minutes')).toBeInTheDocument();
    expect(screen.getByText('Current estimate: 7 minutes')).toBeInTheDocument();
  });

  it('reloads sidebar estimates when an authoring refresh event is requested', async () => {
    api.getUnitEstimate
      .mockResolvedValueOnce({
        estimated_time_minutes: 8,
        default_estimated_time_minutes: 6,
        override_estimated_time: false,
        unit_show_estimated_time: true,
        max_override_minutes: 30,
      })
      .mockResolvedValueOnce({
        estimated_time_minutes: 4,
        default_estimated_time_minutes: 4,
        override_estimated_time: false,
        unit_show_estimated_time: true,
        max_override_minutes: 30,
      });

    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);

    expect(await screen.findByText('Default estimate: 6 minutes')).toBeInTheDocument();
    act(() => {
      requestAuthoringUnitEstimateRefresh({ blockId: 'block-v1:unit', reason: 'test-refresh' });
    });

    await waitFor(() => expect(api.getUnitEstimate).toHaveBeenCalledTimes(2));
    expect(await screen.findByText('Default estimate: 4 minutes')).toBeInTheDocument();
    expect(screen.getByText('Current estimate: 4 minutes')).toBeInTheDocument();
  });

  it('validates override minutes before save', async () => {
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    const input = await screen.findByLabelText('Custom estimate in minutes');
    fireEvent.change(input, { target: { value: '31' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Enter a value between 1 and 30 minutes.')).toBeInTheDocument();
    expect(api.patchUnitEstimate).not.toHaveBeenCalled();
  });

  it('saves and clears overrides and requests authoring refreshes', async () => {
    const dispatchEventSpy = jest.spyOn(window, 'dispatchEvent');
    api.patchUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 10,
      default_estimated_time_minutes: 6,
      override_estimated_time: true,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
    });
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    const input = await screen.findByLabelText('Custom estimate in minutes');
    fireEvent.change(input, { target: { value: '10' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(api.patchUnitEstimate).toHaveBeenCalledWith('block-v1:unit', 10, {
      showEstimatedTime: true,
    }));
    await waitFor(() => expect(dispatchEventSpy).toHaveBeenCalledWith(
      expect.objectContaining({ type: AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT }),
    ));
    expect(dispatchEventSpy.mock.calls
      .map(([event]) => event)
      .filter(event => event.type === AUTHORING_UNIT_ESTIMATE_REFRESH_EVENT)[0].detail).toEqual({
      blockId: 'block-v1:unit',
      reason: 'estimated-time-override-saved',
    });
    expect(dispatchEventSpy.mock.calls
      .map(([event]) => event)
      .filter(event => event.type === AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT)[0].detail).toEqual({
      blockId: 'block-v1:unit',
      reason: 'estimated-time-override-saved',
    });

    api.patchUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 6,
      default_estimated_time_minutes: 6,
      override_estimated_time: false,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
    });
    fireEvent.click(screen.getByRole('button', { name: 'Clear override' }));
    await waitFor(() => expect(api.patchUnitEstimate).toHaveBeenCalledWith('block-v1:unit', null, {
      showEstimatedTime: true,
    }));
    await waitFor(() => expect(dispatchEventSpy.mock.calls
      .map(([event]) => event)
      .filter(event => event.type === AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT)).toHaveLength(2));
    expect(dispatchEventSpy.mock.calls
      .map(([event]) => event)
      .filter(event => event.type === AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT)[1].detail).toEqual({
      blockId: 'block-v1:unit',
      reason: 'estimated-time-override-cleared',
    });
  });

  it('shows the save confirmation near the top and dismisses it after ten seconds', async () => {
    api.patchUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 10,
      default_estimated_time_minutes: 6,
      override_estimated_time: true,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
    });
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    const input = await screen.findByLabelText('Custom estimate in minutes');
    jest.useFakeTimers();
    fireEvent.change(input, { target: { value: '10' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await act(async () => {
      await Promise.resolve();
    });

    expect(screen.getByText('Estimated time updated.')).toBeInTheDocument();
    const cardSectionText = screen.getByText('Estimated time updated.').closest('.estimated-time-editor').textContent;
    expect(cardSectionText.indexOf('Estimated time updated.')).toBeLessThan(
      cardSectionText.indexOf('Default estimate: 6 minutes'),
    );

    await act(async () => {
      jest.advanceTimersByTime(10000);
      await Promise.resolve();
    });

    expect(screen.queryByText('Estimated time updated.')).not.toBeInTheDocument();
  });

  it('does not request publish status refresh when save fails', async () => {
    const dispatchEventSpy = jest.spyOn(window, 'dispatchEvent');
    api.patchUnitEstimate.mockRejectedValue({
      response: {
        data: {
          override_estimated_time_minutes: 'Unable to save estimated time.',
        },
      },
    });
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    const input = await screen.findByLabelText('Custom estimate in minutes');
    fireEvent.change(input, { target: { value: '10' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(api.patchUnitEstimate).toHaveBeenCalledWith('block-v1:unit', 10, {
      showEstimatedTime: true,
    }));

    expect(dispatchEventSpy.mock.calls
      .map(([event]) => event)
      .filter(event => event.type === AUTHORING_COURSE_UNIT_STATUS_REFRESH_EVENT)).toHaveLength(0);
  });

  it('saves the learner display toggle', async () => {
    api.getUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 6,
      default_estimated_time_minutes: 6,
      override_estimated_time: false,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
    });
    api.patchUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 6,
      default_estimated_time_minutes: 6,
      override_estimated_time: false,
      unit_show_estimated_time: false,
      max_override_minutes: 30,
    });
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    const checkbox = await screen.findByLabelText('Display estimated time to learners');
    fireEvent.click(checkbox);
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(api.patchUnitEstimate).toHaveBeenCalledWith('block-v1:unit', null, {
      showEstimatedTime: false,
    }));
    expect(screen.getByLabelText('Display estimated time to learners')).not.toBeChecked();
  });

  it('disables editing when read-only', async () => {
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" readOnly />);
    expect(await screen.findByLabelText('Custom estimate in minutes')).toBeDisabled();
    expect(screen.getByLabelText('Display estimated time to learners')).toBeDisabled();
    expect(screen.getByText('You do not have permission to edit this unit.')).toBeInTheDocument();
  });
});
