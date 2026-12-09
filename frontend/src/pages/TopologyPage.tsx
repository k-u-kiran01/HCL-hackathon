import { useQuery } from '@tanstack/react-query';
import { Layers, Server } from 'lucide-react';
import { api } from '../api/provider';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { ServiceTopologyGraph } from '../components/warroom/ServiceTopologyGraph';

export function TopologyPage() {
  const graphQuery = useQuery({
    queryKey: ['service-graph'],
    queryFn: () => api.getServiceGraph(),
  });

  const activeIncidentsQuery = useQuery({
    queryKey: ['incidents', { activeOnly: true }],
    queryFn: () => api.listIncidents({ limit: 20, offset: 0 }),
  });

  const activeIncidents = (activeIncidentsQuery.data?.items ?? []).filter(
    (i) => i.status !== 'resolved' && i.status !== 'closed',
  );
  const primaryServiceId = activeIncidents[0]?.primary_service_id ?? null;
  const affectedIds = activeIncidents
    .map((i) => i.primary_service_id)
    .filter((id): id is string => Boolean(id));

  const nodes = graphQuery.data?.nodes ?? [];
  const edges = graphQuery.data?.edges ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-100">
            Global Service Dependency Graph
          </h1>
          <p className="mt-0.5 text-xs text-slate-400">
            Directed microservice topology used by deterministic event correlation and blast-radius analysis.
          </p>
        </div>
        <div className="font-mono-telemetry flex items-center gap-3 text-xs text-slate-300">
          <span className="rounded border border-[#1F2937] bg-[#111827] px-2.5 py-1">
            {nodes.length} services
          </span>
          <span className="rounded border border-[#1F2937] bg-[#111827] px-2.5 py-1">
            {edges.length} edges
          </span>
        </div>
      </div>

      {graphQuery.error ? (
        <ErrorBanner error={graphQuery.error} onRetry={() => void graphQuery.refetch()} />
      ) : null}

      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        {graphQuery.isLoading ? (
          <div className="h-[460px] animate-pulse rounded-xl bg-slate-800/60" />
        ) : (
          <ServiceTopologyGraph
            nodes={nodes}
            edges={edges}
            primaryServiceId={primaryServiceId}
            affectedServiceIds={affectedIds}
            heightClass="h-[460px]"
          />
        )}
      </div>

      <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-100">
          <Server className="h-4 w-4 text-cyan-400" />
          Registered Service Inventory
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#1F2937] text-[11px] text-slate-400 uppercase">
                <th className="py-2 pr-3">Service</th>
                <th className="py-2 pr-3">Tier</th>
                <th className="py-2 pr-3">Owner Team</th>
                <th className="py-2 pr-3">Version</th>
                <th className="py-2">Replicas</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1F2937]">
              {nodes.map((svc) => (
                <tr key={svc.id} className="hover:bg-[#161F33]">
                  <td className="py-2.5 pr-3">
                    <div className="font-mono-telemetry font-semibold text-cyan-300">
                      {svc.name}
                    </div>
                    <div className="text-[11px] text-slate-400">{svc.display_name}</div>
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 uppercase text-slate-300">
                    <span className="inline-flex items-center gap-1 rounded border border-slate-700 bg-[#0B1120] px-1.5 py-0.5 text-[10px]">
                      <Layers className="h-3 w-3 text-cyan-400" />
                      {svc.tier}
                    </span>
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 text-slate-300">
                    {svc.owner_team}
                  </td>
                  <td className="font-mono-telemetry py-2.5 pr-3 text-emerald-300">
                    {svc.current_version}
                  </td>
                  <td className="font-mono-telemetry py-2.5 text-slate-200">{svc.replicas}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
