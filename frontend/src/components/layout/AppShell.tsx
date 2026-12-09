import { useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  BookOpen,
  LogOut,
  Network,
  Radio,
  ShieldCheck,
  TerminalSquare,
} from 'lucide-react';
import { clsx } from 'clsx';
import { useEffect, type ReactNode } from 'react';
import { NavLink, useMatch, useNavigate } from 'react-router-dom';
import { WarRoomSSEClient } from '../../sse/sseClient';
import { useAuthStore } from '../../store/authStore';
import { useWarRoomStore } from '../../store/warRoomStore';
import { RoleBadge } from '../common/StatusBadge';
import { MockModeBanner } from './MockModeBanner';

const NAV_ITEMS = [
  { to: '/incidents', label: 'War Room', icon: Activity },
  { to: '/topology', label: 'Service Graph', icon: Network },
  { to: '/knowledge', label: 'Knowledge RAG', icon: BookOpen },
  { to: '/audit', label: 'Audit Trail', icon: ShieldCheck },
  { to: '/evaluations', label: 'MTTR & Eval', icon: BarChart3 },
];

export function AppShell({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  const token = useAuthStore((s) => s.token);
  const clearAuth = useAuthStore((s) => s.clearAuth);
  const sseStatus = useWarRoomStore((s) => s.sseStatus);
  const reconnectAttempt = useWarRoomStore((s) => s.reconnectAttempt);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const incidentMatch = useMatch('/incidents/:incidentId');
  const incidentId = incidentMatch?.params?.incidentId;

  useEffect(() => {
    if (!token) return;
    const client = new WarRoomSSEClient({
      queryClient,
      incidentId,
    });
    client.start();
    return () => {
      client.stop();
    };
  }, [token, incidentId, queryClient]);

  const handleLogout = () => {
    clearAuth();
    navigate('/login');
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#0B1120] text-slate-100">
      <MockModeBanner />

      <div className="flex flex-1 overflow-hidden">
        {/* Left Navigation Rail */}
        <aside className="flex w-60 shrink-0 flex-col border-r border-[#1F2937] bg-[#111827]">
          <div className="flex items-center gap-2.5 border-b border-[#1F2937] px-4 py-4">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-cyan-500/40 bg-cyan-500/15 text-cyan-400">
              <TerminalSquare className="h-4 w-4" />
            </div>
            <div>
              <div className="text-xs font-bold tracking-wider text-slate-100 uppercase">
                War Room
              </div>
              <div className="font-mono-telemetry text-[10px] text-cyan-400">
                AUTONOMOUS SRE v1
              </div>
            </div>
          </div>

          <nav className="flex-1 space-y-1 p-3" aria-label="Main navigation">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  clsx(
                    'flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition-colors',
                    isActive
                      ? 'border border-cyan-500/30 bg-cyan-500/10 text-cyan-300'
                      : 'border border-transparent text-slate-400 hover:bg-[#161F33] hover:text-slate-200',
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>

          <div className="border-t border-[#1F2937] p-3">
            <div className="rounded-lg border border-[#1F2937] bg-[#0B1120] p-2.5 text-[11px] text-slate-400">
              <div className="font-semibold text-slate-300">Governance Mode</div>
              <div className="mt-0.5 text-[10px] text-slate-500">
                HITL SHA-256 + Version Binding Active
              </div>
            </div>
          </div>
        </aside>

        {/* Main Viewport */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#1F2937] bg-[#111827]/90 px-6">
            <div className="flex items-center gap-3">
              <div
                data-testid="sse-status-pill"
                className={clsx(
                  'font-mono-telemetry inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium',
                  sseStatus === 'connected' &&
                    'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
                  sseStatus === 'reconnecting' &&
                    'border-amber-500/40 bg-amber-500/15 text-amber-300',
                  sseStatus === 'disconnected' &&
                    'border-red-500/40 bg-red-500/10 text-red-300',
                )}
              >
                <Radio
                  className={clsx(
                    'h-3 w-3',
                    sseStatus === 'connected' && 'text-emerald-400',
                    sseStatus === 'reconnecting' && 'animate-pulse text-amber-400',
                    sseStatus === 'disconnected' && 'text-red-400',
                  )}
                />
                <span>
                  SSE:{' '}
                  {sseStatus === 'reconnecting'
                    ? `RECONNECTING (#${reconnectAttempt})`
                    : sseStatus.toUpperCase()}
                </span>
              </div>
              {incidentId ? (
                <span className="font-mono-telemetry text-[11px] text-slate-400">
                  stream:incident/{incidentId.slice(0, 12)}
                </span>
              ) : (
                <span className="font-mono-telemetry text-[11px] text-slate-500">
                  stream:global
                </span>
              )}
            </div>

            {user ? (
              <div className="flex items-center gap-3">
                <div className="text-right">
                  <div className="text-xs font-medium text-slate-200">{user.full_name}</div>
                  <div className="font-mono-telemetry text-[11px] text-slate-400">{user.email}</div>
                </div>
                <RoleBadge role={user.role} />
                <button
                  type="button"
                  onClick={handleLogout}
                  title="Sign out"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#1F2937] bg-[#0B1120] px-2.5 py-1.5 text-xs text-slate-300 hover:border-slate-600 hover:text-white"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : null}
          </header>

          {sseStatus === 'reconnecting' ? (
            <div
              role="status"
              className="border-b border-amber-500/30 bg-amber-500/10 px-6 py-1.5 text-xs text-amber-200"
            >
              SSE stream interrupted. Reconnecting with Last-Event-ID replay (attempt #{reconnectAttempt})...
            </div>
          ) : null}

          <main className="flex-1 overflow-y-auto p-6">{children}</main>
        </div>
      </div>
    </div>
  );
}
