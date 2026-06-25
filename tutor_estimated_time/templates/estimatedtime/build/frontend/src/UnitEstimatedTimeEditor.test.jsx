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
import { requestAuthoringUnitEstimateRefresh } from './authoringRefresh';

jest.mock('./api');

describe('UnitEstimatedTimeEditor', () => {
  beforeEach(() => {
    jest.resetAllMocks();
    api.getUnitEstimate.mockResolvedValue({
      estimated_time_minutes: 8,
      default_estimated_time_minutes: 6,
      override_estimated_time: true,
      unit_show_estimated_time: true,
      max_override_minutes: 30,
    });
  });

  it('loads and renders current/default estimates', async () => {
    render(<UnitEstimatedTimeEditor blockId="block-v1:unit" />);
    expect(await screen.findByText('Computed default: 6 minutes')).toBeInTheDocument();
    expect(screen.getByText('Current estimate: 8 minutes')).toBeInTheDocument();
    expect(screen.getByLabelText('Custom estimate in minutes')).toHaveValue(8);
    expect(screen.getByLabelText('Display estimated time to learners')).toBeChecked();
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

    expect(await screen.findByText('Computed default: 6 minutes')).toBeInTheDocument();
    act(() => {
      requestAuthoringUnitEstimateRefresh({ blockId: 'block-v1:unit', reason: 'test-refresh' });
    });

    await waitFor(() => expect(api.getUnitEstimate).toHaveBeenCalledTimes(2));
    expect(await screen.findByText('Computed default: 4 minutes')).toBeInTheDocument();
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

  it('saves and clears overrides', async () => {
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
