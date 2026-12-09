import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api/provider';
import {
  INITIAL_AUDIT_LOGS,
  INITIAL_COMMS,
  INITIAL_EVENTS,
  INITIAL_EVIDENCE,
  INITIAL_HYPOTHESES,
  INITIAL_INCIDENT_ID,
  INITIAL_INCIDENTS,
  INITIAL_INVESTIGATIONS,
  INITIAL_REMEDIATIONS,
  SEED_EDGES,
  SEED_SERVICES,
} from '../mocks/mockData';
import { IncidentWarRoomPage } from '../pages/IncidentWarRoomPage';
import { useAuthStore } from '../store/authStore';

describe('IncidentWarRoomPage', () => {
  beforeEach(() => {
    useAuthStore.getState().setAuth('tok-approver', {
      id: 'u-approver',
      email: 'approver@warroom.local',
      full_name: 'Elena Rostova',
      role: 'approver',
    });

    vi.spyOn(api, 'getIncident').mockResolvedValue(INITIAL_INCIDENTS[0]);
    vi.spyOn(api, 'getIncidentEvents').mockResolvedValue(INITIAL_EVENTS[INITIAL_INCIDENT_ID]);
    vi.spyOn(api, 'listInvestigations').mockResolvedValue(
      INITIAL_INVESTIGATIONS[INITIAL_INCIDENT_ID],
    );
    vi.spyOn(api, 'listEvidence').mockResolvedValue(INITIAL_EVIDENCE[INITIAL_INCIDENT_ID]);
    vi.spyOn(api, 'listHypotheses').mockResolvedValue(INITIAL_HYPOTHESES[INITIAL_INCIDENT_ID]);
    vi.spyOn(api, 'getServiceGraph').mockResolvedValue({
      nodes: SEED_SERVICES,
      edges: SEED_EDGES,
    });
    vi.spyOn(api, 'listRemediations').mockResolvedValue(
      INITIAL_REMEDIATIONS[INITIAL_INCIDENT_ID],
    );
    vi.spyOn(api, 'listExecutions').mockResolvedValue([
      {
        id: 'exec-1',
        incident_id: INITIAL_INCIDENT_ID,
        remediation_action_id: 'rem-scn01-001',
        approval_id: 'appr-1',
        idempotency_key: 'idem-1',
        status: 'succeeded',
        sandbox_target: 'checkout-service',
        command_summary: 'rollback_deployment --service=checkout-service --target=v2.13.4',
        stdout_artifact_id: null,
        result_json: { exit_code: 0 },
        started_at: new Date().toISOString(),
        completed_at: new Date().toISOString(),
        error_message: null,
      },
    ]);
    vi.spyOn(api, 'listVerifications').mockResolvedValue([
      {
        id: 'ver-1',
        incident_id: INITIAL_INCIDENT_ID,
        execution_run_id: 'exec-1',
        status: 'passed',
        checks_json: [
          {
            name: 'orders-db Active Connections',
            passed: true,
            observed: '11/50',
            threshold: '< 15/50',
          },
        ],
        metrics_snapshot_json: {},
        summary: 'All recovery checks passed',
        verified_at: new Date().toISOString(),
      },
    ]);
    vi.spyOn(api, 'listCommunications').mockResolvedValue(INITIAL_COMMS[INITIAL_INCIDENT_ID]);
    vi.spyOn(api, 'listIncidentAuditLogs').mockResolvedValue({
      items: INITIAL_AUDIT_LOGS,
      total: INITIAL_AUDIT_LOGS.length,
      limit: 100,
      offset: 0,
      chain_valid: true,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().clearAuth();
  });

  it('renders 4-agent board, heuristic confidence basis, contradictory evidence, and recovery checks', async () => {
    const user = userEvent.setup();
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={[`/incidents/${INITIAL_INCIDENT_ID}`]}>
          <Routes>
            <Route path="/incidents/:incidentId" element={<IncidentWarRoomPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    // Overview & Agents tab
    expect(await screen.findByText('INC-2026-0001')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-monitoring_agent')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-log_analysis_agent')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-security_agent')).toBeInTheDocument();
    expect(screen.getByTestId('agent-card-knowledge_retrieval_agent')).toBeInTheDocument();

    expect(screen.getAllByText('Heuristic Confidence').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Heuristic score \(uncalibrated\)/i).length).toBeGreaterThan(0);

    // Switch to Timeline & Evidence tab
    await user.click(screen.getByRole('button', { name: /timeline & evidence/i }));
    expect(await screen.findByText('Grounded Evidence Explorer')).toBeInTheDocument();
    expect(screen.getByText('Contradictory')).toBeInTheDocument();

    // Switch to Remediation & Recovery tab
    await user.click(screen.getByRole('button', { name: /remediation & recovery/i }));
    expect(await screen.findByText('Deterministic Recovery Verification')).toBeInTheDocument();
    expect(screen.getByText('orders-db Active Connections')).toBeInTheDocument();
    expect(screen.getByText('PASS')).toBeInTheDocument();
  });
});
