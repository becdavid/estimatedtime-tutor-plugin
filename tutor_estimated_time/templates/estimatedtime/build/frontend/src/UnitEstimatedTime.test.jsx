import React from 'react';
import { render, screen } from '@testing-library/react';

import UnitEstimatedTime from './UnitEstimatedTime';

describe('UnitEstimatedTime', () => {
  it('renders a readable estimate line', () => {
    const unit = { estimatedTimeMinutes: 65, showEstimatedTime: true };

    render(<UnitEstimatedTime unit={unit} />);

    expect(screen.getByRole('note')).toHaveAccessibleName('Estimated time: 1 hour 5 minutes');
    expect(screen.getByText('1 hour 5 minutes')).toBeInTheDocument();
  });

  it('does not render when learner display is disabled', () => {
    const unit = { estimatedTimeMinutes: 65, showEstimatedTime: false };

    const { container } = render(<UnitEstimatedTime unit={unit} />);

    expect(container).toBeEmptyDOMElement();
  });
});
