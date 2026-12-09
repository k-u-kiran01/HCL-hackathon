import { useMutation, useQueryClient } from '@tanstack/react-query';
import { MessageSquarePlus } from 'lucide-react';
import { useState } from 'react';
import { api } from '../../api/provider';
import { canRespond, useAuthStore } from '../../store/authStore';
import type { CommAudience, CommChannel, StakeholderUpdate } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';
import { ErrorBanner } from '../common/ErrorBanner';
import { SafeMarkdown } from '../common/SafeMarkdown';

const AUDIENCES: Array<{ key: CommAudience; label: string }> = [
  { key: 'engineering', label: 'Engineering' },
  { key: 'executive', label: 'Executive' },
  { key: 'customer_status', label: 'Customer Status' },
];

export interface StakeholderCommsPanelProps {
  incidentId: string;
  updates: StakeholderUpdate[];
  isLoading?: boolean;
}

export function StakeholderCommsPanel({
  incidentId,
  updates,
  isLoading = false,
}: StakeholderCommsPanelProps) {
  const user = useAuthStore((s) => s.user);
  const responderAllowed = canRespond(user);
  const queryClient = useQueryClient();

  const [audience, setAudience] = useState<CommAudience>('engineering');
  const [channel, setChannel] = useState<CommChannel>('war_room');

  const generateMutation = useMutation({
    mutationFn: () => api.generateCommunication(incidentId, { audience, channel }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['comms', incidentId] });
      void queryClient.invalidateQueries({ queryKey: ['audit', incidentId] });
    },
  });

  const filtered = updates.filter((u) => u.audience === audience);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-[#1F2937] bg-[#0B1120] p-1">
          {AUDIENCES.map((aud) => (
            <button
              key={aud.key}
              type="button"
              onClick={() => setAudience(aud.key)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                audience === aud.key
                  ? 'bg-cyan-500/20 text-cyan-200'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {aud.label}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Communication channel"
            value={channel}
            onChange={(e) => setChannel(e.target.value as CommChannel)}
            className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-2.5 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
          >
            <option value="war_room">war_room</option>
            <option value="slack_sim">slack_sim</option>
            <option value="status_page">status_page</option>
            <option value="email_sim">email_sim</option>
          </select>

          <button
            type="button"
            disabled={!responderAllowed || generateMutation.isPending}
            title={
              responderAllowed
                ? 'Draft stakeholder communication update'
                : 'Requires responder, approver, or admin role'
            }
            onClick={() => generateMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            {generateMutation.isPending ? 'Generating...' : 'Generate Update'}
          </button>
        </div>
      </div>

      {generateMutation.error ? <ErrorBanner error={generateMutation.error} /> : null}

      {isLoading ? (
        <div className="h-32 animate-pulse rounded-xl bg-slate-800/60" />
      ) : filtered.length === 0 ? (
        <EmptyState
          title={`No ${audience.replace('_', ' ')} updates yet`}
          description="Generate an audience-tailored update grounded in the current incident state and RCA."
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((upd) => (
            <div
              key={upd.id}
              className="rounded-xl border border-[#1F2937] bg-[#0B1120] p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1F2937] pb-2.5">
                <div>
                  <h4 className="text-sm font-semibold text-slate-100">{upd.title}</h4>
                  <div className="font-mono-telemetry mt-0.5 flex flex-wrap gap-2 text-[11px] text-slate-400">
                    <span>channel: {upd.channel}</span>
                    <span>•</span>
                    <span>status: {upd.incident_status_at_time}</span>
                    <span>•</span>
                    <span>by: {upd.generated_by}</span>
                  </div>
                </div>
                <span className="font-mono-telemetry text-[11px] text-slate-500">
                  {new Date(upd.created_at).toLocaleString()}
                </span>
              </div>
              <div className="mt-3">
                <SafeMarkdown content={upd.body_markdown} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
