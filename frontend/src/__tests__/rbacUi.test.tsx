import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { RemediationPanel } from '../components/warroom/RemediationPanel';
import { useAuthStore } from '../store/authStore';
import type { RemediationAction, UserRole } from '../types/contracts';

const SAMPLE_ACTION: RemediationAction = {
  id: 'rem-1',
  incident_id: 'inc-1',
  investigation_run_id: 'run-1',
  hypothesis_id: 'hyp-1',
  action_type: 'rollback_deployment',
  target_service_id: 'svc-checkout-service',
  target_service_name: 'checkout-service',
  title: 'Rollback checkout-service to v2.13.4',
  description: 'Reverts session leak regression.',
  parameters_json: { target_version: 'v2.13.4', reason: 'Session leak' },
  parameters_sha256: '4f8d2b6c9e1a3057b4e2d8f0c1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4',
  version: 1,
  risk_level: 'medium',
  rollback_plan_json: { steps: ['Verify pool'] },
  expected_impact: 'Drops pool connections < 15',
  policy_validation_status: 'passed',
  policy_violations_json: [],
  status: 'pending_approval',
  approvals: [],
  created_at: new Date().toISOString(),
};

function renderWithRole(role: UserRole, action: RemediationAction = SAMPLE_ACTION) {
  cleanup();
  useAuthStore.getState().setAuth(`tok-${role}`, {
    id: `user-${role}`,
    email: `${role}@warroom.local`,
    full_name: role.toUpperCase(),
    role,
  });

  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <RemediationPanel incidentId="inc-1" remediations={[action]} canProposeNow />
    </QueryClientProvider>,
  );
}

describe('RBAC UI Controls in RemediationPanel', () => {
  beforeEach(() => {
    useAuthStore.getState().clearAuth();
  });

  it('disables Approve, Reject, and Execute buttons for viewer role', () => {
    renderWithRole('viewer');
    const approveBtn = screen.getByRole('button', { name: /^approve$/i });
    const rejectBtn = screen.getByRole('button', { name: /^reject$/i });
    const executeBtn = screen.getByRole('button', { name: /execute approved action/i });

    expect(approveBtn).toBeDisabled();
    expect(rejectBtn).toBeDisabled();
    expect(executeBtn).toBeDisabled();
    expect(approveBtn).toHaveAttribute('title', 'Requires approver or admin role');
  });

  it('disables Approve, Reject, and Execute buttons for responder role while allowing Propose', () => {
    renderWithRole('responder');
    const proposeBtn = screen.getByRole('button', { name: /propose remediation/i });
    const approveBtn = screen.getByRole('button', { name: /^approve$/i });
    const rejectBtn = screen.getByRole('button', { name: /^reject$/i });

    expect(proposeBtn).toBeEnabled();
    expect(approveBtn).toBeDisabled();
    expect(rejectBtn).toBeDisabled();
  });

  it('enables Approve and Reject for approver role and Execute when action is approved', () => {
    renderWithRole('approver');
    expect(screen.getByRole('button', { name: /^approve$/i })).toBeEnabled();
    expect(screen.getByRole('button', { name: /^reject$/i })).toBeEnabled();
    expect(screen.getByRole('button', { name: /execute approved action/i })).toBeDisabled();

    renderWithRole('admin', { ...SAMPLE_ACTION, status: 'approved' });
    expect(screen.getByRole('button', { name: /execute approved action/i })).toBeEnabled();
  });
});
