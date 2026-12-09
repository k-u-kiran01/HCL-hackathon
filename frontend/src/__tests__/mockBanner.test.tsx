import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MockModeBanner } from '../components/layout/MockModeBanner';

describe('MockModeBanner', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('renders prominent warning banner when VITE_USE_MOCKS is true', () => {
    vi.stubEnv('VITE_USE_MOCKS', 'true');
    render(<MockModeBanner />);

    const banner = screen.getByTestId('mock-mode-banner');
    expect(banner).toBeInTheDocument();
    expect(banner).toHaveTextContent(
      'MOCK DATA MODE — Simulated responses active (not connected to live backend)',
    );
  });

  it('does not render banner when VITE_USE_MOCKS is false', () => {
    vi.stubEnv('VITE_USE_MOCKS', 'false');
    render(<MockModeBanner />);

    expect(screen.queryByTestId('mock-mode-banner')).not.toBeInTheDocument();
  });
});
