import { useState, useRef, useEffect } from 'react';
import { Bot, Send, Wrench, BookOpen, Clock, Trash2, Maximize2, Minimize2 } from 'lucide-react';
import type { CopilotHighlight, CopilotResponse, CopilotTable } from '../api';

interface CopilotPanelProps {
  title: string;
  subtitle: string;
  starterPrompts: string[];
  onSend: (prompt: string) => Promise<CopilotResponse>;
  accent?: 'navy' | 'teal';
}

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
  meta?: CopilotResponse;
}

function renderInline(line: string) {
  const parts = line.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-[#0F2942]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={i} className="italic text-slate-600">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

function FormattedProse({ text }: { text: string }) {
  const lines = text.split('\n');
  return (
    <div className="space-y-2 text-[13.5px] leading-[1.6] text-slate-700">
      {lines.map((rawLine, idx) => {
        const line = rawLine.trimEnd();
        if (!line.trim()) return null;
        if (line.startsWith('### ')) {
          return (
            <h4
              key={idx}
              className="text-[14px] font-semibold text-[#0F2942] tracking-[-0.01em] pt-1 first:pt-0"
            >
              {line.slice(4)}
            </h4>
          );
        }
        if (line.trimStart().startsWith('- ')) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-0.5">
              <span className="mt-2 w-1.5 h-1.5 rounded-full bg-[#0D7C66] shrink-0" />
              <div className="flex-1">{renderInline(line.trimStart().slice(2))}</div>
            </div>
          );
        }
        return <p key={idx}>{renderInline(line)}</p>;
      })}
    </div>
  );
}

function HighlightStrip({ highlights }: { highlights: CopilotHighlight[] }) {
  if (!highlights.length) return null;
  const toneStyles: Record<string, string> = {
    navy: 'bg-slate-50 border-slate-200 text-[#0F2942]',
    teal: 'bg-emerald-50/70 border-emerald-200/80 text-[#0D7C66]',
    amber: 'bg-amber-50/70 border-amber-200/80 text-[#B45309]',
    danger: 'bg-rose-50/70 border-rose-200/80 text-[#BE123C]',
  };
  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mb-3">
      {highlights.map((h, i) => (
        <div
          key={i}
          className={`rounded-lg border px-2.5 py-2 ${toneStyles[h.tone || 'navy']}`}
        >
          <div className="text-[11px] font-medium text-slate-500 truncate">{h.label}</div>
          <div className="text-[13.5px] font-semibold num mt-0.5 truncate">{h.value}</div>
        </div>
      ))}
    </div>
  );
}

function ResultTable({ table }: { table: CopilotTable }) {
  return (
    <div className="mt-3 rounded-lg border border-slate-200 overflow-hidden bg-white">
      <div className="px-3 py-2 bg-slate-50/90 border-b border-slate-200 text-[11.5px] font-semibold text-slate-600 uppercase tracking-wide">
        {table.title}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-[12.5px]">
          <thead className="bg-white border-b border-slate-100 text-slate-500">
            <tr>
              {table.columns.map((col, idx) => (
                <th
                  key={idx}
                  className={`px-3 py-2 font-medium ${idx > 0 ? 'text-right' : 'text-left'}`}
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {table.rows.map((row, rIdx) => (
              <tr key={rIdx} className="hover:bg-slate-50/70 transition-colors">
                {row.map((cell, cIdx) => (
                  <td
                    key={cIdx}
                    className={`px-3 py-2 num ${
                      cIdx === 0 ? 'font-medium text-[#0F2942]' : 'text-right text-slate-700'
                    }`}
                  >
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function CopilotPanel({
  title,
  subtitle,
  starterPrompts,
  onSend,
  accent = 'teal',
}: CopilotPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  async function submit(promptText: string) {
    const trimmed = promptText.trim();
    if (!trimmed || loading) return;
    setMessages((prev) => [...prev, { role: 'user', text: trimmed }]);
    setInput('');
    setLoading(true);
    try {
      const resp = await onSend(trimmed);
      setMessages((prev) => [...prev, { role: 'assistant', text: resp.answer, meta: resp }]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: `Error: ${err?.message || 'Unable to reach Copilot API.'}` },
      ]);
    } finally {
      setLoading(false);
    }
  }

  const badgeBg =
    accent === 'navy'
      ? 'bg-gradient-to-br from-[#0F2942] to-[#1D4E7A]'
      : 'bg-gradient-to-br from-[#0D7C66] to-[#0F5F59]';

  const panelBody = (
    <div
      className={`flex flex-col rounded-2xl border border-slate-200/90 bg-white shadow-[0_2px_12px_rgba(15,41,66,0.06)] overflow-hidden ${
        expanded ? 'w-full max-w-4xl h-[85vh]' : 'h-[620px]'
      }`}
    >
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-100 bg-white">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-xl ${badgeBg} text-white shadow-xs`}>
            <Bot className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-[14.5px] font-semibold text-[#0F2942] tracking-[-0.01em]">{title}</h3>
            <p className="text-[12px] text-slate-500">{subtitle}</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          {messages.length > 0 && (
            <button
              onClick={() => setMessages([])}
              title="Clear conversation"
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          )}
          <button
            onClick={() => setExpanded((e) => !e)}
            title={expanded ? 'Exit focus view' : 'Expand Copilot'}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition cursor-pointer"
          >
            {expanded ? <Minimize2 className="w-4 h-4" /> : <Maximize2 className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4 bg-[#FAFBFD]">
        {messages.length === 0 && (
          <div className="space-y-3.5 py-2">
            <p className="text-[13px] text-slate-500 leading-relaxed">
              Ask any question on customer counts, balances, churn risk, cross-sell offers, or CBUAE policies:
            </p>
            <div className="flex flex-col gap-2">
              {starterPrompts.map((p) => (
                <button
                  key={p}
                  onClick={() => submit(p)}
                  className="text-left text-[13px] px-3.5 py-2.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-200/90 hover:border-[#0D7C66]/40 text-[#0F2942] shadow-[0_1px_2px_rgba(15,41,66,0.03)] transition cursor-pointer"
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, idx) => (
          <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            {m.role === 'user' ? (
              <div className="max-w-[82%] rounded-2xl rounded-br-sm px-4 py-2.5 bg-[#0F2942] text-white text-[13.5px] leading-relaxed shadow-xs">
                {m.text}
              </div>
            ) : (
              <div className="w-full rounded-2xl rounded-tl-sm p-4 bg-white border border-slate-200/90 shadow-[0_1px_4px_rgba(15,41,66,0.04)]">
                {m.meta?.highlights && m.meta.highlights.length > 0 && (
                  <HighlightStrip highlights={m.meta.highlights} />
                )}
                <FormattedProse text={m.text} />
                {m.meta?.tables &&
                  m.meta.tables.map((tbl, tIdx) => <ResultTable key={tIdx} table={tbl} />)}
                {m.meta && (
                  <div className="mt-3.5 pt-2.5 border-t border-slate-100 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-50 border border-slate-200/80 text-slate-600">
                      <Wrench className="w-3 h-3 text-[#0D7C66]" />
                      {m.meta.tools_called.length ? m.meta.tools_called.join(' · ') : 'clarification'}
                    </span>
                    {m.meta.citations.length > 0 && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#FBF6EA] border border-[#EAD7AD] text-[#9A6B16]">
                        <BookOpen className="w-3 h-3" />
                        {m.meta.citations.map((c) => c.doc_id).join(', ')}
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1 ml-auto num">
                      <Clock className="w-3 h-3" />
                      {m.meta.latency_ms}ms
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-[12.5px] text-slate-500 animate-pulse">
            Querying verified Gold warehouse & UAE policy index...
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(input);
        }}
        className="p-3.5 border-t border-slate-100 bg-white flex gap-2"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question (e.g., Customer base by region, Top 5 by TRB)..."
          className="flex-1 rounded-xl bg-slate-50 border border-slate-200 px-3.5 py-2.5 text-[13.5px] text-[#0F2942] placeholder-slate-400 focus:outline-none focus:bg-white focus:border-[#0D7C66] focus:ring-2 focus:ring-[#0D7C66]/15 transition"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-[#0F2942] hover:bg-[#173A5C] disabled:opacity-40 text-white text-[13px] font-medium inline-flex items-center gap-1.5 shadow-xs transition cursor-pointer"
        >
          <Send className="w-3.5 h-3.5" />
          Send
        </button>
      </form>
    </div>
  );

  if (expanded) {
    return (
      <div className="fixed inset-0 z-50 bg-[#0F2942]/40 backdrop-blur-xs flex items-center justify-center p-4">
        {panelBody}
      </div>
    );
  }
  return panelBody;
}
