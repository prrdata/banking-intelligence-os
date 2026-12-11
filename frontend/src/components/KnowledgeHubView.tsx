import { useEffect, useState } from 'react';
import { Search, BookOpen, CheckCircle2, ShieldOff, FileText, Calendar, ChevronDown, ChevronUp } from 'lucide-react';
import { api } from '../api';
import { MarkdownRenderer, renderInlineMarkdown } from './MarkdownRenderer';

const SAMPLE_QUERIES = [
  'What is the CBUAE DBR cap for pensioners and how are credit cards counted?',
  'What is the early settlement fee cap on Islamic Murabaha personal finance?',
  'Can an RM pitch a loan to a customer with an open complaint over 5 days?',
  'What retention rate bonus can we offer Priority Fixed Deposit maturing soon?',
  'What is the RM incentive for Home Mortgage and when is clawback applied?',
];

export function KnowledgeHubView() {
  const [docs, setDocs] = useState<any[]>([]);
  const [query, setQuery] = useState(SAMPLE_QUERIES[0]);
  const [category, setCategory] = useState('');
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [openClauses, setOpenClauses] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api.knowledgeDocuments().then(setDocs);
    runSearch(SAMPLE_QUERIES[0], '');
  }, []);

  async function runSearch(q: string, cat: string) {
    if (!q.trim()) return;
    setLoading(true);
    try {
      const res = await api.knowledgeSearch(q, cat || undefined);
      setResult(res);
      // Automatically expand the top-1 source clause and keep secondary clauses tidy
      const initialOpen: Record<string, boolean> = {};
      if (res.citations?.length) {
        initialOpen[res.citations[0].chunk_id] = true;
      }
      setOpenClauses(initialOpen);
    } finally {
      setLoading(false);
    }
  }

  function toggleClause(id: string) {
    setOpenClauses((prev) => ({ ...prev, [id]: !prev[id] }));
  }

  const maxRrf = result?.citations?.length
    ? Math.max(...result.citations.map((c: any) => c.rrf_score || 0.001))
    : 0.033;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      <div className="xl:col-span-8 space-y-6">
        {/* Hybrid Search Box */}
        <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-4">
          <div>
            <h2 className="text-[16.5px] font-semibold text-[#0F2942] tracking-[-0.015em]">
              Enterprise Knowledge Intelligence (Hybrid RAG)
            </h2>
            <p className="text-[13px] text-slate-500 mt-0.5">
              Instant, citation-verified answers across CBUAE regulatory policies, SOPs, retention circulars, product guides & RM incentive schedules
            </p>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              runSearch(query, category);
            }}
            className="flex flex-wrap gap-2.5"
          >
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask a policy, CBUAE circular, fee cap, or incentive question..."
              className="flex-1 min-w-[260px] rounded-xl bg-slate-50 border border-slate-200 px-4 py-2.5 text-[14px] text-[#0F2942] focus:outline-none focus:bg-white focus:border-[#0D7C66] focus:ring-2 focus:ring-[#0D7C66]/15 transition"
            />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-2.5 text-[13px] text-[#0F2942] font-medium"
            >
              <option value="">All Policy Categories</option>
              <option value="Regulatory Policy">Regulatory Policy</option>
              <option value="Standard Operating Procedure">SOP</option>
              <option value="Management Circular">Management Circular</option>
              <option value="Product Guide">Product Guide</option>
              <option value="Incentive Rules">Incentive Rules</option>
            </select>
            <button
              type="submit"
              disabled={loading}
              className="px-5 py-2.5 rounded-xl bg-[#0F2942] hover:bg-[#173A5C] text-white text-[13.5px] font-medium inline-flex items-center gap-2 shadow-xs transition cursor-pointer"
            >
              <Search className="w-4 h-4" />
              Search
            </button>
          </form>

          <div className="flex flex-wrap gap-2 pt-0.5">
            {SAMPLE_QUERIES.map((sq) => (
              <button
                key={sq}
                onClick={() => {
                  setQuery(sq);
                  runSearch(sq, category);
                }}
                className={`text-[12px] px-3 py-1.5 rounded-lg border transition cursor-pointer ${
                  query === sq
                    ? 'bg-[#0F2942]/5 border-[#0F2942]/30 text-[#0F2942] font-medium'
                    : 'bg-slate-50 hover:bg-slate-100 text-slate-600 border-slate-200/80'
                }`}
              >
                {sq}
              </button>
            ))}
          </div>
        </div>

        {/* Grounded Answer Card */}
        {loading && (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-[13.5px] text-slate-500 animate-pulse">
            Running BM25 lexical + semantic vector retrieval & verifying citations...
          </div>
        )}

        {!loading && result && (
          <div className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3.5 border-b border-slate-100">
              <div>
                <span className="text-[11.5px] font-semibold uppercase tracking-wider text-slate-400">
                  Verified Policy Guidance
                </span>
                <h3 className="text-[15px] font-semibold text-[#0F2942] mt-0.5">
                  {result.query}
                </h3>
              </div>
              {result.grounded ? (
                <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold px-3 py-1 rounded-full bg-emerald-50 text-[#0D7C66] border border-emerald-200">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Grounded · {result.citations.length} Source{result.citations.length > 1 ? 's' : ''}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold px-3 py-1 rounded-full bg-rose-50 text-[#BE123C] border border-rose-200">
                  <ShieldOff className="w-3.5 h-3.5" /> Compliance Refusal (No Verified Policy)
                </span>
              )}
            </div>

            {/* Structured Executive Policy Key Points */}
            {result.grounded && result.key_points?.length > 0 ? (
              <div className="space-y-4">
                {result.key_points.map((kp: any, idx: number) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-slate-200/80 bg-[#FAFBFD] p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded-md bg-[#FBF6EA] border border-[#EAD7AD] text-[#9A6B16] text-[11.5px] font-semibold">
                          {kp.doc_id}
                        </span>
                        <h4 className="text-[14px] font-semibold text-[#0F2942]">{kp.section}</h4>
                      </div>
                      <span className="text-[11.5px] text-slate-400">
                        {kp.category} · Eff. {kp.effective_date}
                      </span>
                    </div>
                    <ul className="space-y-2 text-[13.5px] leading-[1.6] text-slate-700">
                      {kp.bullets.map((b: string, bIdx: number) => (
                        <li key={bIdx} className="flex items-start gap-2.5">
                          <span className="mt-2 w-1.5 h-1.5 rounded-full bg-[#0D7C66] shrink-0" />
                          <span className="flex-1">{renderInlineMarkdown(b)}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-rose-50/60 border border-rose-200/80">
                <MarkdownRenderer text={result.answer} />
              </div>
            )}

            {/* Retrieved Source Clauses Accordion */}
            {result.citations.length > 0 && (
              <div className="space-y-2.5 pt-2">
                <h4 className="text-[12px] font-semibold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                  <BookOpen className="w-4 h-4 text-[#9A6B16]" /> Authoritative Source Clauses (Hybrid BM25 + Semantic Ranking)
                </h4>
                {result.citations.map((c: any, idx: number) => {
                  const isOpen = !!openClauses[c.chunk_id];
                  const matchPct = Math.min(99, Math.round((c.rrf_score / maxRrf) * 96));
                  return (
                    <div
                      key={c.chunk_id}
                      className="rounded-xl border border-slate-200 bg-white overflow-hidden transition"
                    >
                      <button
                        type="button"
                        onClick={() => toggleClause(c.chunk_id)}
                        className="w-full px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-left hover:bg-slate-50/80 transition cursor-pointer"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span className="w-5 h-5 rounded-full bg-[#0F2942] text-white text-[11px] font-semibold flex items-center justify-center shrink-0 num">
                            {idx + 1}
                          </span>
                          <span className="px-2 py-0.5 rounded-md bg-[#FBF6EA] border border-[#EAD7AD] text-[#9A6B16] text-[11px] font-semibold shrink-0">
                            {c.doc_id}
                          </span>
                          <span className="text-[13.5px] font-semibold text-[#0F2942] truncate">
                            {c.section}
                          </span>
                        </div>
                        <div className="flex items-center gap-2.5 shrink-0">
                          <span className="text-[11.5px] font-medium px-2.5 py-0.5 rounded-full bg-emerald-50 text-[#0D7C66] border border-emerald-200/70 num">
                            {matchPct}% Match
                          </span>
                          {isOpen ? (
                            <ChevronUp className="w-4 h-4 text-slate-400" />
                          ) : (
                            <ChevronDown className="w-4 h-4 text-slate-400" />
                          )}
                        </div>
                      </button>
                      {isOpen && (
                        <div className="px-4 pb-4 pt-2 border-t border-slate-100 bg-[#FAFBFD] space-y-3">
                          <MarkdownRenderer text={c.content} compact />
                          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200/70 text-[11.5px] text-slate-400">
                            <span>
                              Document: <strong className="text-slate-600 font-medium">{c.title}</strong> ({c.source_file})
                            </span>
                            <span className="num">
                              Effective {c.effective_date} · BM25 {c.bm25_score.toFixed(2)} · Semantic {(Math.max(0, c.semantic_score) * 100).toFixed(1)}%
                            </span>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Policy Library Sidebar */}
      <div className="xl:col-span-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-3.5 h-fit">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-[#0D7C66]" />
            <h3 className="text-[14.5px] font-semibold text-[#0F2942]">Approved Policy Repository</h3>
          </div>
          <span className="text-[11.5px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 num">
            {docs.length} Docs
          </span>
        </div>
        <div className="space-y-2.5">
          {docs.map((d) => (
            <div
              key={d.doc_id}
              onClick={() => {
                setQuery(d.title);
                runSearch(d.title, '');
              }}
              className="p-3.5 rounded-xl bg-[#FAFBFD] hover:bg-white border border-slate-200/80 hover:border-[#0D7C66]/40 cursor-pointer transition space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11.5px] font-semibold text-[#9A6B16]">{d.doc_id}</span>
                <span className="text-[11px] px-2 py-0.5 rounded-md bg-white border border-slate-200 text-slate-600">
                  {d.category}
                </span>
              </div>
              <div className="text-[13px] font-semibold text-[#0F2942] leading-snug">{d.title}</div>
              <div className="flex items-center gap-3 text-[11.5px] text-slate-400">
                <span className="inline-flex items-center gap-1">
                  <Calendar className="w-3 h-3" /> {d.effective_date}
                </span>
                <span className="num">{d.sections.length} indexed clauses</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
