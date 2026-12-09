import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiClientError } from '../api/client';
import { api } from '../api/provider';
import { ApprovalModal } from '../components/warroom/ApprovalModal';
import { RejectionModal } from '../components/warroom/RejectionModal';
import type { RemediationAction } from '../types/contracts';

const ACTION: RemediationAction = {
  id: 'rem-99',
  incident_id: 'inc-99',
  investigation_run_id: 'run-99',
  hypothesis_id: 'hyp-99',
  action_type: 'rollback_deployment',
  target_service_id: 'svc-checkout-service',
  target_service_name: 'checkout-service',
  title: 'Rollback checkout-service to v2.13.4',
  description: 'Reverts session leak',
  parameters_json: { target_version: 'v2.13.4', reason: 'Session leak' },
  parameters_sha256: 'abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890',
  version: 3,
  risk_level: 'medium',
  rollback_plan_json: { steps: ['Monitor'] },
  expected_impact: 'Restores pool',
  policy_validation_status: 'passed',
  policy_violations_json: [],
  status: 'pending_approval',
  created_at: new Date().toISOString(),
};

describe('ApprovalModal and RejectionModal', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('submits exact action_version and action_parameters_sha256 on Approve', async () => {
    const user = userEvent.setup();
    const approveSpy = vi.spyOn(api, 'approveRemediation').mockResolvedValue({
      id: 'appr-1',
      remediation_action_id: 'rem-99',
      action_version: 3,
      action_parameters_sha256: ACTION.parameters_sha256,
      decision: 'approved',
      decided_by_user_id: 'u1',
      rationale: 'Verified rollback v2.13.4',
      expires_at: new Date().toISOString(),
      decided_at: new Date().toISOString(),
    });
    const onClose = vi.fn();
    const qc = new QueryClient();

    render(
      <QueryClientProvider client={qc}>
        <ApprovalModal action={ACTION} incidentId="inc-99" onClose={onClose} />
      </QueryClientProvider>,
    );

    expect(screen.getByTestId('approval-action-version')).toHaveTextContent('v3');
    expect(screen.getByTestId('approval-parameters-sha256')).toHaveTextContent('abcdef1234567890');

    await user.type(
      screen.getByLabelText(/approval rationale/i),
      'Verified rollback v2.13.4',
    );
    await user.click(screen.getByRole('button', { name: /confirm approval/i }));

    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith('rem-99', {
        action_version: 3,
        action_parameters_sha256: ACTION.parameters_sha256,
        rationale: 'Verified rollback v2.13.4',
      });
    });
    expect(onClose).toHaveBeenCalled();
  });

  it('shows 409 Conflict stale banner when approval version/hash is stale', async () => {
    const user = userEvent.setup();
    vi.spyOn(api, 'approveRemediation').mockRejectedValue(
      new ApiClientError(409, 'STALE_APPROVAL_MISMATCH', 'Version mismatch'),
    );
    const qc = new QueryClient();

    render(
      <QueryClientProvider client={qc}>
        <ApprovalModal action={ACTION} incidentId="inc-99" onClose={vi.fn()} />
      </QueryClientProvider>,
    );

    await user.type(screen.getByLabelText(/approval rationale/i), 'Approve v3');
    await user.click(screen.getByRole('button', { name: /confirm approval/i }));

    expect(await screen.findByText(/409 Conflict — Stale or Expired Proposal/i)).toBeInTheDocument();
  });

  it('requires rationale (>= 5 chars) before submitting RejectionModal', async () => {
    const user = userEvent.setup();
    const rejectSpy = vi.spyOn(api, 'rejectRemediation').mockResolvedValue({
      id: 'appr-2',
      remediation_action_id: 'rem-99',
      action_version: 3,
      action_parameters_sha256: ACTION.parameters_sha256,
      decision: 'rejected',
      decided_by_user_id: 'u1',
      rationale: 'Check security logs first',
      expires_at: new Date().toISOString(),
      decided_at: new Date().toISOString(),
    });
    const qc = new QueryClient();

    render(
      <QueryClientProvider client={qc}>
        <RejectionModal action={ACTION} incidentId="inc-99" onClose={vi.fn()} />
      </QueryClientProvider>,
    );

    const submitBtn = screen.getByRole('button', { name: /reject & reinvestigate/i });
    expect(submitBtn).toBeDisabled();

    await user.type(screen.getByLabelText(/rejection feedback rationale/i), 'abc');
    expect(submitBtn).toBeDisabled();

    await user.clear(screen.getByLabelText(/rejection feedback rationale/i));
    await user.type(
      screen.getByLabelText(/rejection feedback rationale/i),
      'Check security logs first',
    );
    await user.click(screen.getByLabelText(/security agent/i));
    expect(submitBtn).toBeEnabled();

    await user.click(submitBtn);
    await waitFor(() => {
      expect(rejectSpy).toHaveBeenCalledWith('rem-99', {
        rationale: 'Check security logs first',
        target_agents: ['security_agent'],
      });
    });
  });
});
