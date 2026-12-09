import { useQuery } from '@tanstack/react-query';
import { BookOpen, Database, FileText, Search, Sparkles } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { api } from '../api/provider';
import { ArtifactModal } from '../components/common/ArtifactModal';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import type { KnowledgeArticle } from '../types/contracts';

export function KnowledgeExplorerPage() {
  const [queryInput, setQueryInput] = useState('');
  const [activeQuery, setActiveQuery] = useState('');
  const [serviceFilter, setServiceFilter] = useState('');
  const [selectedArticle, setSelectedArticle] = useState<KnowledgeArticle | null>(null);
  const [artifactId, setArtifactId] = useState<string | null>(null);

  const servicesQuery = useQuery({
    queryKey: ['services'],
    queryFn: () => api.listServices(),
  });

  const listQuery = useQuery({
    queryKey: ['knowledge'],
    queryFn: () => api.listKnowledge({ limit: 50, offset: 0 }),
  });

  const searchQuery = useQuery({
    queryKey: ['knowledge-search', { activeQuery, serviceFilter }],
    queryFn: () =>
      api.searchKnowledge({
        q: activeQuery,
        service: serviceFilter || undefined,
        top_k: 5,
      }),
    enabled: activeQuery.trim().length > 0,
  });

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    setActiveQuery(queryInput.trim());
  };

  const articles = listQuery.data?.items ?? [];
  const searchResults = searchQuery.data ?? [];
  const isSearchMode = activeQuery.trim().length > 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-100">
          Historical Knowledge & Semantic RAG Explorer
        </h1>
        <p className="mt-0.5 text-xs text-slate-400">
          Search ChromaDB-indexed postmortems and operational runbooks using hybrid vector + service-overlap reranking.
        </p>
      </div>

      {/* Search Bar */}
      <form
        onSubmit={handleSearch}
        className="flex flex-wrap items-center gap-3 rounded-xl border border-[#1F2937] bg-[#111827] p-4"
      >
        <div className="relative min-w-[240px] flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-500" />
          <input
            type="text"
            value={queryInput}
            onChange={(e) => setQueryInput(e.target.value)}
            placeholder="Semantic search e.g. 'SQLAlchemy QueuePool exhausted after deployment'..."
            className="w-full rounded-lg border border-[#1F2937] bg-[#0B1120] py-2 pr-3 pl-9 text-xs text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter knowledge by service"
          value={serviceFilter}
          onChange={(e) => setServiceFilter(e.target.value)}
          className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-200 focus:border-cyan-500 focus:outline-none"
        >
          <option value="">All Services</option>
          {(servicesQuery.data ?? []).map((svc) => (
            <option key={svc.id} value={svc.name}>
              {svc.name}
            </option>
          ))}
        </select>

        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Semantic Search
        </button>

        {isSearchMode ? (
          <button
            type="button"
            onClick={() => {
              setQueryInput('');
              setActiveQuery('');
            }}
            className="rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
          >
            Clear
          </button>
        ) : null}
      </form>

      {listQuery.error ? <ErrorBanner error={listQuery.error} /> : null}
      {searchQuery.error ? <ErrorBanner error={searchQuery.error} /> : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: List / Search Hits */}
        <div className="space-y-3 lg:col-span-6">
          {isSearchMode ? (
            searchQuery.isLoading ? (
              <div className="h-40 animate-pulse rounded-xl bg-[#111827]" />
            ) : searchResults.length === 0 ? (
              <EmptyState
                title="No semantic matches found"
                description="Try broader keywords or clear the service filter."
              />
            ) : (
              searchResults.map((hit) => (
                <button
                  key={hit.article.id}
                  type="button"
                  onClick={() => setSelectedArticle(hit.article)}
                  className={`w-full rounded-xl border p-4 text-left transition ${
                    selectedArticle?.id === hit.article.id
                      ? 'border-cyan-500/60 bg-[#161F33]'
                      : 'border-[#1F2937] bg-[#111827] hover:border-slate-600'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono-telemetry rounded border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                      rerank: {hit.rerank_score.toFixed(3)} • sim: {hit.similarity_score.toFixed(3)}
                    </span>
                    <span className="font-mono-telemetry text-[10px] text-slate-400">
                      {hit.article.is_indexed ? 'CHROMADB INDEXED' : 'POSTGRES ONLY'}
                    </span>
                  </div>
                  <h3 className="mt-2 text-sm font-semibold text-slate-100">{hit.article.title}</h3>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-400">{hit.article.summary}</p>
                </button>
              ))
            )
          ) : listQuery.isLoading ? (
            <div className="h-40 animate-pulse rounded-xl bg-[#111827]" />
          ) : articles.length === 0 ? (
            <EmptyState
              title="No knowledge articles indexed yet"
              description="Resolve an incident and generate a postmortem to populate the RAG knowledge base."
            />
          ) : (
            articles.map((art) => (
              <button
                key={art.id}
                type="button"
                onClick={() => setSelectedArticle(art)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selectedArticle?.id === art.id
                    ? 'border-cyan-500/60 bg-[#161F33]'
                    : 'border-[#1F2937] bg-[#111827] hover:border-slate-600'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-telemetry inline-flex items-center gap-1 rounded border border-[#1F2937] bg-[#0B1120] px-2 py-0.5 text-[10px] text-cyan-300">
                    <Database className="h-3 w-3" />
                    {art.is_indexed ? 'Indexed in ChromaDB' : 'Pending Index'}
                  </span>
                  <span className="font-mono-telemetry text-[10px] text-slate-500">
                    {new Date(art.created_at).toLocaleDateString()}
                  </span>
                </div>
                <h3 className="mt-2 text-sm font-semibold text-slate-100">{art.title}</h3>
                <p className="mt-1 line-clamp-2 text-xs text-slate-400">{art.summary}</p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {art.tags_json.map((tag) => (
                    <span
                      key={tag}
                      className="font-mono-telemetry rounded bg-[#0B1120] px-1.5 py-0.5 text-[10px] text-slate-400"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              </button>
            ))
          )}
        </div>

        {/* Right: Article Reader */}
        <div className="rounded-xl border border-[#1F2937] bg-[#111827] p-5 lg:col-span-6">
          {selectedArticle ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#1F2937] pb-3">
                <div>
                  <h2 className="text-base font-bold text-slate-100">{selectedArticle.title}</h2>
                  <p className="mt-1 text-xs text-slate-400">{selectedArticle.summary}</p>
                </div>
                {selectedArticle.raw_artifact_id ? (
                  <button
                    type="button"
                    onClick={() => setArtifactId(selectedArticle.raw_artifact_id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#1F2937] bg-[#0B1120] px-3 py-1.5 text-xs text-cyan-300 hover:border-cyan-500/40"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    Postmortem Markdown
                  </button>
                ) : null}
              </div>

              <div>
                <h3 className="text-xs font-semibold tracking-wider text-slate-300 uppercase">
                  Root Cause Summary
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-200">
                  {selectedArticle.root_cause_summary}
                </p>
              </div>

              <div>
                <h3 className="text-xs font-semibold tracking-wider text-slate-300 uppercase">
                  Verified Resolution
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-emerald-300">
                  {selectedArticle.resolution_summary}
                </p>
              </div>

              <div>
                <h3 className="text-xs font-semibold tracking-wider text-slate-300 uppercase">
                  Prevention Actions
                </h3>
                <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-300">
                  {selectedArticle.prevention_actions_json.map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="flex flex-wrap gap-1.5 border-t border-[#1F2937] pt-3">
                {selectedArticle.affected_services_json.map((svc) => (
                  <span
                    key={svc}
                    className="font-mono-telemetry rounded border border-indigo-500/30 bg-indigo-500/10 px-2 py-0.5 text-[11px] text-indigo-300"
                  >
                    {svc}
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <EmptyState
              title="Select a Knowledge Article"
              description="Choose a runbook or postmortem on the left to read its root cause, resolution, and prevention actions."
              icon={<BookOpen className="h-5 w-5" />}
            />
          )}
        </div>
      </div>

      <ArtifactModal artifactId={artifactId} onClose={() => setArtifactId(null)} />
    </div>
  );
}
