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
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
      <div className="xl:col-span-8 space-y-6">
        {/* Hybrid Search Box */}
        <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-3.5">
          <div>
            <h2 className="text-[16px] font-semibold text-[#0F2942]">Enterprise Hybrid RAG Knowledge Search</h2>
            <p className="text-[12.5px] text-slate-500 mt-0.5">
              BM25 Lexical + Semantic Vector + Reciprocal Rank Fusion (RRF) with Strict CBUAE Citations & Compliance Refusal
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
              placeholder="Search CBUAE circulars, SOPs, product guides, incentive rules..."
              className="flex-1 min-w-[240px] rounded-xl bg-slate-50 border border-slate-200 px-4 py-2.5 text-[13.5px] text-[#0F2942] focus:outline-none focus:bg-white focus:border-[#0D7C66] focus:ring-2 focus:ring-[#0D7C66]/15"
            />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-2.5 text-[13px] text-[#0F2942]"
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
              className="px-4 py-2.5 rounded-xl bg-[#0F2942] hover:bg-[#173A5C] text-white text-[13px] font-medium inline-flex items-center gap-1.5 cursor-pointer"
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
                className="text-[12px] px-3 py-1 rounded-lg bg-slate-50 hover:bg-slate-100 text-slate-600 border border-slate-200/80 cursor-pointer transition"
              >
                {sq}
              </button>
            ))}
          </div>
        </div>

        {/* Grounded Answer & Citations */}
        {result && (
          <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">
                Grounded Policy Answer
              </span>
              {result.grounded ? (
                <span className="inline-flex items-center gap-1.5 text-[12px] font-medium px-3 py-1 rounded-full bg-emerald-50 text-[#0D7C66] border border-emerald-200">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Grounded ({result.citations.length} Citations)
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-[12px] font-medium px-3 py-1 rounded-full bg-rose-50 text-[#BE123C] border border-rose-200">
                  <ShieldOff className="w-3.5 h-3.5" /> Compliance Refusal (No Authoritative Source)
                </span>
              )}
            </div>

            <div className="p-4 rounded-xl bg-[#FAFBFD] border border-slate-200/80 text-[13.5px] leading-[1.65] text-slate-700 whitespace-pre-wrap">
              {result.answer}
            </div>

            {result.citations.length > 0 && (
              <div className="space-y-3">
                <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#9A6B16] flex items-center gap-1.5">
                  <BookOpen className="w-4 h-4" /> Retrieved Source Clauses (BM25 + Semantic RRF)
                </h4>
                {result.citations.map((c: any) => (
                  <div key={c.chunk_id} className="p-4 rounded-xl bg-white border border-slate-200 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-[13.5px] font-semibold text-[#0F2942]">
                        <span className="text-[#9A6B16] mr-1.5">{c.citation_tag}</span>
                        {c.title}
                      </div>
                      <div className="flex gap-1.5 text-[11px] text-slate-500 num">
                        <span className="px-2 py-0.5 rounded-md bg-slate-100">RRF {c.rrf_score}</span>
                        <span className="px-2 py-0.5 rounded-md bg-slate-100">BM25 {c.bm25_score}</span>
                        <span className="px-2 py-0.5 rounded-md bg-slate-100">Sem {c.semantic_score}</span>
                      </div>
                    </div>
                    <p className="text-[13px] text-slate-600 whitespace-pre-wrap leading-relaxed">{c.content}</p>
                    <div className="text-[11.5px] text-slate-400">
                      Category: {c.category} · Effective: {c.effective_date} · Source: {c.source_file}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Policy Library Sidebar */}
      <div className="xl:col-span-4 rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-3.5 h-fit">
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <FileText className="w-4 h-4 text-[#0D7C66]" />
          <h3 className="text-[14.5px] font-semibold text-[#0F2942]">Indexed Bank Policies ({docs.length})</h3>
        </div>
        <div className="space-y-2.5">
          {docs.map((d) => (
            <div key={d.doc_id} className="p-3.5 rounded-xl bg-[#FAFBFD] border border-slate-200/80 space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-[11.5px] font-semibold text-[#9A6B16]">{d.doc_id}</span>
                <span className="text-[11px] px-2 py-0.5 rounded-md bg-white border border-slate-200 text-slate-600">{d.category}</span>
              </div>
              <div className="text-[13px] font-medium text-[#0F2942]">{d.title}</div>
              <div className="text-[11.5px] text-slate-400">
                Effective {d.effective_date} · {d.sections.length} indexed clauses
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
