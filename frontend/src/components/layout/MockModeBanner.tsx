import { AlertTriangle } from 'lucide-react';
import { isMockMode } from '../../sse/sseClient';

export interface MockModeBannerProps {
  forceShow?: boolean;
}

export function MockModeBanner({ forceShow }: MockModeBannerProps) {
  const active = forceShow ?? isMockMode();
  if (!active) {
    return null;
  }

  return (
    <div
      role="status"
      data-testid="mock-mode-banner"
      className="flex items-center justify-center gap-2.5 border-b border-amber-500/40 bg-amber-500/15 px-4 py-2 text-xs font-semibold tracking-wide text-amber-300"
    >
      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
      <span className="font-mono-telemetry uppercase">
        MOCK DATA MODE — Simulated responses active (not connected to live backend)
      </span>
    </div>
  );
}
