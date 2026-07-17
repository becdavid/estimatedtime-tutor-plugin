import React from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';

import AuthoringUnitEstimatedTime from './AuthoringUnitEstimatedTime';
import { requestAuthoringUnitEstimateRefresh } from './authoringRefresh';
import * as api from './api';

jest.mock('./api');

describe('AuthoringUnitEstimatedTime', () => {
  let infoSpy;

  beforeEach(() => {
    jest.resetAllMocks();
    infoSpy = jest.spyOn(console, 'info').mockImplementation(() => {});
  });

  afterEach(() => {
    infoSpy.mockRestore();
  });

  it('refetches the unit estimate when an authoring refresh event is requested', async () => {
    api.getUnitEstimate
      .mockResolvedValueOnce({ estimated_time_minutes: 5 })
      .mockResolvedValueOnce({ estimated_time_minutes: 3 });

    render(<AuthoringUnitEstimatedTime blockId="block-v1:unit" />);

    expect(await screen.findByRole('note')).toHaveAccessibleName('Estimated time: 5 minutes');
    expect(api.getUnitEstimate).toHaveBeenCalledTimes(1);

    act(() => {
      requestAuthoringUnitEstimateRefresh({ blockId: 'block-v1:unit', reason: 'test-refresh' });
    });

    await waitFor(() => expect(api.getUnitEstimate).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole('note')).toHaveAccessibleName('Estimated time: 3 minutes');
  });
});
