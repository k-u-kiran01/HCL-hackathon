import { AlertCircle, RefreshCw } from 'lucide-react';
import { ApiClientError } from '../../api/client';

export interface ErrorBannerProps {
  error: unknown;
  onRetry?: () => void;
  title?: string;
}

export function ErrorBanner({ error, onRetry, title }: ErrorBannerProps) {
  if (!error) return null;

  let code = 'REQUEST_ERROR';
  let message = 'An unexpected error occurred.';
  let requestId: string | undefined;

  if (error instanceof ApiClientError) {
    code = error.code;
    message = error.message;
    requestId = error.requestId;
  } else if (error instanceof Error) {
    message = error.message;
  } else if (typeof error === 'string') {
    message = error;
  }

  return (
    <div
      role="alert"
      className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-200"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
        <div>
          <div className="flex items-center gap-2">
            <span className="font-semibold text-red-200">{title ?? 'Operation Failed'}</span>
            <span className="font-mono-telemetry rounded border border-red-500/40 bg-red-950/60 px-1.5 py-0.5 text-[10px] text-red-300">
              {code}
            </span>
          </div>
          <p className="mt-1 text-xs text-red-200/90">{message}</p>
          {requestId ? (
            <p className="font-mono-telemetry mt-1 text-[10px] text-red-300/70">
              request_id: {requestId}
            </p>
          ) : null}
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded border border-red-500/40 bg-red-500/15 px-2.5 py-1 text-xs font-medium text-red-200 hover:bg-red-500/25"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      ) : null}
    </div>
  );
}
