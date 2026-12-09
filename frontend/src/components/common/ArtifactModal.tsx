import { useQuery } from '@tanstack/react-query';
import { Copy, Check, FileText, X } from 'lucide-react';
import { useState } from 'react';
import { api } from '../../api/provider';
import { ErrorBanner } from './ErrorBanner';

export interface ArtifactModalProps {
  artifactId: string | null;
  onClose: () => void;
}

export function ArtifactModal({ artifactId, onClose }: ArtifactModalProps) {
  const [copied, setCopied] = useState(false);

  const metaQuery = useQuery({
    queryKey: ['artifact', artifactId],
    queryFn: () => api.getArtifact(artifactId!),
    enabled: Boolean(artifactId),
  });

  const contentQuery = useQuery({
    queryKey: ['artifact-content', artifactId],
    queryFn: () => api.downloadArtifactContent(artifactId!),
    enabled: Boolean(artifactId),
  });

  if (!artifactId) return null;

  const meta = metaQuery.data;
  const rawContent = contentQuery.data ?? meta?.content ?? '';

  const handleCopy = async () => {
    if (!meta?.sha256_checksum) return;
    await navigator.clipboard?.writeText(meta.sha256_checksum);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Raw Artifact Inspector"
    >
      <div className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-xl border border-[#1F2937] bg-[#111827] shadow-2xl">
        <div className="flex items-center justify-between border-b border-[#1F2937] px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            <FileText className="h-4 w-4 text-cyan-400" />
            <div>
              <h2 className="text-sm font-semibold text-slate-100">Raw Artifact Inspector</h2>
              <p className="font-mono-telemetry text-[11px] text-slate-400">{artifactId}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close artifact modal"
            className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5">
          {metaQuery.error ? <ErrorBanner error={metaQuery.error} /> : null}
          {contentQuery.error ? <ErrorBanner error={contentQuery.error} /> : null}

          {metaQuery.isLoading ? (
            <div className="space-y-2">
              <div className="h-4 w-2/3 animate-pulse rounded bg-slate-800" />
              <div className="h-32 w-full animate-pulse rounded bg-slate-800" />
            </div>
          ) : meta ? (
            <div className="grid grid-cols-1 gap-3 rounded-lg border border-[#1F2937] bg-[#0B1120] p-3.5 text-xs sm:grid-cols-2">
              <div>
                <span className="text-slate-400">Artifact Type:</span>{' '}
                <span className="font-mono-telemetry text-cyan-300">{meta.artifact_type}</span>
              </div>
              <div>
                <span className="text-slate-400">Content-Type:</span>{' '}
                <span className="font-mono-telemetry text-slate-200">{meta.content_type}</span>
              </div>
              <div>
                <span className="text-slate-400">Byte Size:</span>{' '}
                <span className="font-mono-telemetry text-slate-200">{meta.byte_size} bytes</span>
              </div>
              <div>
                <span className="text-slate-400">Storage Path:</span>{' '}
                <span className="font-mono-telemetry break-all text-slate-300">{meta.storage_path}</span>
              </div>
              <div className="sm:col-span-2 flex items-center justify-between gap-2 border-t border-[#1F2937] pt-2">
                <div className="min-w-0">
                  <span className="text-slate-400">SHA-256: </span>
                  <span className="font-mono-telemetry break-all text-emerald-300">
                    {meta.sha256_checksum}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleCopy}
                  className="inline-flex shrink-0 items-center gap-1 rounded border border-[#1F2937] bg-[#111827] px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-800"
                >
                  {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
            </div>
          ) : null}

          <div>
            <div className="mb-1.5 text-xs font-medium text-slate-400">Raw Content</div>
            <pre className="font-mono-telemetry max-h-96 overflow-auto rounded-lg border border-[#1F2937] bg-[#0B1120] p-4 text-xs leading-relaxed text-slate-200 whitespace-pre-wrap">
              {contentQuery.isLoading ? 'Loading artifact payload...' : rawContent || '(empty)'}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
}
