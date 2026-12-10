import { useEffect, useState } from 'react';
import { Search, BookOpen, CheckCircle2, ShieldOff, FileText } from 'lucide-react';
import { api } from '../api';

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
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
      <div className="xl:col-span-8 space-y-5">
        {/* Hybrid Search Bar */}
        <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-white">Enterprise Hybrid RAG Knowledge Search</h2>
              <p className="text-xs text-slate-400">
                BM25 Lexical + Semantic Vector + Reciprocal Rank Fusion (RRF) with Strict Regulatory Citations & Refusal Gate
              </p>
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              runSearch(query, category);
            }}
            className="flex flex-wrap gap-2"
          >
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search CBUAE circulars, SOPs, product guides, incentive rules..."
              className="flex-1 min-w-[240px] rounded-lg bg-slate-950 border border-slate-700 px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-emerald-500"
            />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-lg bg-slate-950 border border-slate-700 px-3 py-2.5 text-xs text-slate-200"
            >
              <option value="">All Categories</option>
              <option value="Regulatory Policy">Regulatory Policy</option>
              <option value="Standard Operating Procedure">SOP</option>
              <option value="Management Circular">Management Circular</option>
              <option value="Product Guide">Product Guide</option>
              <option value="Incentive Rules">Incentive Rules</option>
            </select>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Search className="w-4 h-4" />
              Search
            </button>
          </form>

          <div className="flex flex-wrap gap-1.5 pt-1">
            {SAMPLE_QUERIES.map((sq) => (
              <button
                key={sq}
                onClick={() => {
                  setQuery(sq);
                  runSearch(sq, category);
                }}
                className="text-[11px] px-2.5 py-1 rounded-md bg-slate-800/80 hover:bg-slate-800 text-slate-300 border border-slate-700 cursor-pointer"
              >
                {sq}
              </button>
            ))}
          </div>
        </div>

        {/* Grounded Answer & Citations */}
        {result && (
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Grounded Policy Answer
              </span>
              {result.grounded ? (
                <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Grounded ({result.citations.length} Citations)
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-rose-500/15 text-rose-300 border border-rose-500/30">
                  <ShieldOff className="w-3.5 h-3.5" /> Compliance Refusal (No Authoritative Source)
                </span>
              )}
            </div>

            <div className="p-4 rounded-lg bg-slate-950 border border-slate-800 text-xs leading-relaxed text-slate-200 whitespace-pre-wrap">
              {result.answer}
            </div>

            {result.citations.length > 0 && (
              <div className="space-y-3">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-300 flex items-center gap-1.5">
                  <BookOpen className="w-4 h-4" /> Retrieved Source Clauses (BM25 + Semantic RRF)
                </h4>
                {result.citations.map((c: any) => (
                  <div key={c.chunk_id} className="p-4 rounded-lg bg-slate-950/80 border border-slate-800 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-xs font-semibold text-white">
                        <span className="text-amber-300 mr-1.5">{c.citation_tag}</span>
                        {c.title}
                      </div>
                      <div className="flex gap-2 text-[10px] text-slate-400">
                        <span className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700">RRF {c.rrf_score}</span>
                        <span className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700">BM25 {c.bm25_score}</span>
                        <span className="px-2 py-0.5 rounded bg-slate-900 border border-slate-700">Sem {c.semantic_score}</span>
                      </div>
                    </div>
                    <p className="text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">{c.content}</p>
                    <div className="text-[10px] text-slate-500">
                      Category: {c.category} · Effective: {c.effective_date} · Source: {c.source_file}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Indexed Policy Library Sidebar */}
      <div className="xl:col-span-4 rounded-xl border border-slate-800 bg-slate-900/90 p-4 space-y-3 h-fit">
        <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
          <FileText className="w-4 h-4 text-emerald-400" />
          <h3 className="text-sm font-semibold text-white">Indexed Bank Policies & Circulars ({docs.length})</h3>
        </div>
        <div className="space-y-2.5">
          {docs.map((d) => (
            <div key={d.doc_id} className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold text-amber-300">{d.doc_id}</span>
                <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-300">{d.category}</span>
              </div>
              <div className="text-xs font-medium text-white">{d.title}</div>
              <div className="text-[10px] text-slate-500">
                Effective {d.effective_date} · {d.sections.length} indexed clauses
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
