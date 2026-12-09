import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from '@xyflow/react';
import { useMemo, useState } from 'react';
import type { ServiceEdge, ServiceNode } from '../../types/contracts';
import { EmptyState } from '../common/EmptyState';

export interface ServiceTopologyGraphProps {
  nodes: ServiceNode[];
  edges: ServiceEdge[];
  primaryServiceId?: string | null;
  affectedServiceIds?: string[];
  heightClass?: string;
}

export function ServiceTopologyGraph({
  nodes,
  edges,
  primaryServiceId = null,
  affectedServiceIds = [],
  heightClass = 'h-80',
}: ServiceTopologyGraphProps) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const affectedSet = useMemo(() => new Set(affectedServiceIds), [affectedServiceIds]);

  const flowNodes: Node[] = useMemo(() => {
    const tierColumn: Record<string, number> = {
      tier0: 0,
      tier1: 1,
      tier2: 2,
      tier3: 3,
    };
    const rowCounters: Record<number, number> = { 0: 0, 1: 0, 2: 0, 3: 0 };

    return nodes.map((svc) => {
      const col = tierColumn[svc.tier] ?? 1;
      const row = rowCounters[col] ?? 0;
      rowCounters[col] = row + 1;

      const isPrimary = svc.id === primaryServiceId;
      const isAffected = !isPrimary && affectedSet.has(svc.id);

      return {
        id: svc.id,
        position: { x: col * 240 + 20, y: row * 105 + 20 },
        data: {
          label: (
            <div className="text-left">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono-telemetry text-xs font-bold text-slate-100">
                  {svc.name}
                </span>
                <span className="font-mono-telemetry rounded bg-slate-900 px-1 py-0.5 text-[9px] text-slate-400 uppercase">
                  {svc.tier}
                </span>
              </div>
              <div className="font-mono-telemetry mt-1 text-[10px] text-slate-400">
                {svc.current_version} • {svc.replicas}x
              </div>
            </div>
          ),
        },
        style: {
          width: 195,
          borderRadius: 10,
          padding: 10,
          background: isPrimary ? '#2A1215' : isAffected ? '#291F0D' : '#111827',
          border: isPrimary
            ? '2px solid #EF4444'
            : isAffected
              ? '2px solid #F59E0B'
              : '1px solid #1F2937',
          color: '#F1F5F9',
          boxShadow: isPrimary
            ? '0 0 16px rgba(239, 68, 68, 0.35)'
            : isAffected
              ? '0 0 12px rgba(245, 158, 11, 0.25)'
              : 'none',
        },
      };
    });
  }, [nodes, primaryServiceId, affectedSet]);

  const flowEdges: Edge[] = useMemo(() => {
    return edges.map((edge) => {
      const touchesBlast =
        edge.source_service_id === primaryServiceId ||
        edge.target_service_id === primaryServiceId ||
        affectedSet.has(edge.source_service_id) ||
        affectedSet.has(edge.target_service_id);

      return {
        id: edge.id,
        source: edge.source_service_id,
        target: edge.target_service_id,
        label: edge.dependency_type,
        animated: touchesBlast,
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: touchesBlast ? '#06B6D4' : '#475569',
        },
        style: {
          stroke: touchesBlast ? '#06B6D4' : edge.is_critical ? '#64748B' : '#334155',
          strokeWidth: touchesBlast ? 2 : 1.25,
        },
        labelStyle: {
          fill: '#94A3B8',
          fontSize: 9,
          fontFamily: 'JetBrains Mono, monospace',
        },
        labelBgStyle: {
          fill: '#0B1120',
          fillOpacity: 0.85,
        },
      };
    });
  }, [edges, primaryServiceId, affectedSet]);

  if (nodes.length === 0) {
    return (
      <EmptyState
        title="No Service Topology Loaded"
        description="Register services and dependencies to visualize blast radius."
      />
    );
  }

  const selectedService = nodes.find((n) => n.id === selectedNodeId);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full bg-red-500" />
            Primary Service
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
            Affected Blast Radius
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-400">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-600" />
            Healthy
          </span>
        </div>
        {selectedService ? (
          <div className="font-mono-telemetry rounded border border-cyan-500/30 bg-[#0B1120] px-2.5 py-1 text-[11px] text-cyan-200">
            {selectedService.display_name} ({selectedService.owner_team}) •{' '}
            {selectedService.current_version} • {selectedService.replicas} replicas
          </div>
        ) : (
          <span className="text-[11px] text-slate-500">Click any service node to inspect</span>
        )}
      </div>

      <div className={`w-full overflow-hidden rounded-xl border border-[#1F2937] bg-[#0B1120] ${heightClass}`}>
        <ReactFlow
          nodes={flowNodes}
          edges={flowEdges}
          fitView
          onNodeClick={(_evt, node) => setSelectedNodeId(node.id)}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="#1F2937" gap={18} />
          <Controls />
          <MiniMap nodeColor="#1E293B" maskColor="rgba(11, 17, 32, 0.8)" />
        </ReactFlow>
      </div>
    </div>
  );
}
