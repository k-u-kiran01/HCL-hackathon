import { useMutation } from '@tanstack/react-query';
import { KeyRound, ShieldAlert, TerminalSquare, UserCheck } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { api } from '../api/provider';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { MockModeBanner } from '../components/layout/MockModeBanner';
import { useAuthStore } from '../store/authStore';
import type { UserRole } from '../types/contracts';

const DEMO_ACCOUNTS: Array<{ email: string; role: UserRole; label: string; scope: string }> = [
  {
    email: 'viewer@warroom.local',
    role: 'viewer',
    label: 'Viewer',
    scope: 'Read-only telemetry & audit trail',
  },
  {
    email: 'responder@warroom.local',
    role: 'responder',
    label: 'Responder',
    scope: 'Trigger scenarios, investigations, comms & postmortem',
  },
  {
    email: 'approver@warroom.local',
    role: 'approver',
    label: 'Approver',
    scope: 'Full HITL SHA-256 remediation approve, reject & execute',
  },
  {
    email: 'admin@warroom.local',
    role: 'admin',
    label: 'Admin',
    scope: 'All responder/approver powers + service topology admin',
  },
];

export function LoginPage() {
  const [email, setEmail] = useState('approver@warroom.local');
  const [password, setPassword] = useState('warroom123');
  const setAuth = useAuthStore((s) => s.setAuth);
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from || '/incidents';

  const loginMutation = useMutation({
    mutationFn: ({ userEmail, userPassword }: { userEmail: string; userPassword: string }) =>
      api.login(userEmail, userPassword),
    onSuccess: (data) => {
      setAuth(data.access_token, data.user);
      navigate(from, { replace: true });
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    loginMutation.mutate({ userEmail: email, userPassword: password });
  };

  const quickFill = (demoEmail: string) => {
    setEmail(demoEmail);
    setPassword('warroom123');
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#0B1120] text-slate-100">
      <MockModeBanner />
      <div className="flex flex-1 items-center justify-center p-6">
        <div className="grid w-full max-w-4xl grid-cols-1 overflow-hidden rounded-2xl border border-[#1F2937] bg-[#111827] shadow-2xl md:grid-cols-2">
          {/* Left Panel: Brand & Auth Form */}
          <div className="p-8">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-500/40 bg-cyan-500/15 text-cyan-400">
                <TerminalSquare className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight text-slate-100">
                  Autonomous Incident War Room
                </h1>
                <p className="font-mono-telemetry text-[11px] text-cyan-400">
                  ENTERPRISE SRE COMMAND CENTER
                </p>
              </div>
            </div>

            <form onSubmit={handleSubmit} className="mt-7 space-y-4">
              {loginMutation.error ? (
                <ErrorBanner error={loginMutation.error} title="Authentication Failed" />
              ) : null}

              <div>
                <label
                  htmlFor="login-email"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Operator Email
                </label>
                <input
                  id="login-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="font-mono-telemetry w-full rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                  placeholder="approver@warroom.local"
                />
              </div>

              <div>
                <label
                  htmlFor="login-password"
                  className="mb-1.5 block text-xs font-medium text-slate-300"
                >
                  Password
                </label>
                <input
                  id="login-password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="font-mono-telemetry w-full rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
                  placeholder="••••••••"
                />
              </div>

              <button
                type="submit"
                disabled={loginMutation.isPending}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
              >
                <KeyRound className="h-4 w-4" />
                {loginMutation.isPending ? 'Authenticating...' : 'Enter War Room'}
              </button>
            </form>

            <div className="mt-6 flex items-start gap-2 rounded-lg border border-[#1F2937] bg-[#0B1120] p-3 text-[11px] text-slate-400">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <span>
                RBAC is strictly enforced. Only <strong className="text-slate-200">approver</strong>{' '}
                and <strong className="text-slate-200">admin</strong> roles can sign off or execute
                allowlisted remediations.
              </span>
            </div>
          </div>

          {/* Right Panel: Demo Quick-Fill Accounts */}
          <div className="border-t border-[#1F2937] bg-[#0B1120]/70 p-8 md:border-t-0 md:border-l">
            <div className="flex items-center gap-2 text-xs font-semibold tracking-wider text-slate-300 uppercase">
              <UserCheck className="h-4 w-4 text-cyan-400" />
              Seeded RBAC Demo Accounts
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Click any role below to quick-fill credentials (password:{' '}
              <code className="font-mono-telemetry text-cyan-300">warroom123</code>).
            </p>

            <div className="mt-4 space-y-2.5">
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.email}
                  type="button"
                  onClick={() => quickFill(acct.email)}
                  className="w-full rounded-lg border border-[#1F2937] bg-[#111827] p-3 text-left transition hover:border-cyan-500/50 hover:bg-[#161F33]"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-slate-100">{acct.label}</span>
                    <span className="font-mono-telemetry text-[11px] text-cyan-300">
                      {acct.email}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-400">{acct.scope}</p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
