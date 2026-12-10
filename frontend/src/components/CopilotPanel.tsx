import { useState, useRef, useEffect } from 'react';
import { Bot, Send, Wrench, BookOpen, Clock } from 'lucide-react';
import type { CopilotResponse } from '../api';

interface CopilotPanelProps {
  title: string;
  subtitle: string;
  starterPrompts: string[];
  onSend: (prompt: string) => Promise<CopilotResponse>;
  accentClass?: string;
}

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
  meta?: CopilotResponse;
}

function renderInlineFormatting(line: string) {
  // Split **bold** and *italic* cleanly without raw markdown symbols
  const parts = line.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={i} className="italic text-slate-300">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

function FormattedMarkdown({ text }: { text: string }) {
  const lines = text.split('\n');
  return (
    <div className="space-y-1.5">
      {lines.map((rawLine, idx) => {
        const line = rawLine.trimEnd();
        if (!line.trim()) return <div key={idx} className="h-1" />;
        if (line.startsWith('### ')) {
          return (
            <h4 key={idx} className="text-xs font-bold text-emerald-300 tracking-wide pt-1">
              {line.slice(4)}
            </h4>
          );
        }
        if (line.trimStart().startsWith('- ')) {
          const indent = rawLine.startsWith('  ') ? 'pl-4' : 'pl-1';
          return (
            <div key={idx} className={`flex gap-1.5 ${indent}`}>
              <span className="text-emerald-400 select-none">•</span>
              <div className="flex-1">{renderInlineFormatting(line.trimStart().slice(2))}</div>
            </div>
          );
        }
        return <div key={idx}>{renderInlineFormatting(line)}</div>;
      })}
    </div>
  );
}

export function CopilotPanel({
  title,
  subtitle,
  starterPrompts,
  onSend,
  accentClass = 'from-emerald-500 to-teal-600',
}: CopilotPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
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

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/90 shadow-lg overflow-hidden h-[560px]">
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800 bg-slate-900">
        <div className="flex items-center gap-2.5">
          <div className={`p-2 rounded-lg bg-gradient-to-br ${accentClass} text-white`}>
            <Bot className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-white">{title}</h3>
            <p className="text-xs text-slate-400">{subtitle}</p>
          </div>
        </div>
        <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded bg-slate-800 text-emerald-400 border border-slate-700">
          Tool-Grounded & Audited
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.length === 0 && (
          <div className="space-y-3">
            <p className="text-xs text-slate-400">
              Ask any portfolio, customer count, segment, churn, NBO, or CBUAE policy question:
            </p>
            <div className="flex flex-wrap gap-2">
              {starterPrompts.map((p) => (
                <button
                  key={p}
                  onClick={() => submit(p)}
                  className="text-left text-xs px-3 py-2 rounded-lg bg-slate-800/80 hover:bg-slate-800 border border-slate-700 text-slate-200 transition cursor-pointer"
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, idx) => (
          <div
            key={idx}
            className={`rounded-lg p-3.5 text-xs leading-relaxed ${
              m.role === 'user'
                ? 'bg-emerald-950/60 border border-emerald-800/60 text-emerald-100 ml-8'
                : 'bg-slate-950/90 border border-slate-800 text-slate-200 mr-1'
            }`}
          >
            {m.role === 'user' ? (
              <div>{m.text}</div>
            ) : (
              <FormattedMarkdown text={m.text} />
            )}
            {m.meta && (
              <div className="mt-3 pt-2.5 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 border border-slate-700 text-sky-300">
                  <Wrench className="w-3 h-3" />
                  {m.meta.tools_called.length ? m.meta.tools_called.join(' · ') : 'clarification'}
                </span>
                {m.meta.citations.length > 0 && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 border border-amber-800/60 text-amber-300">
                    <BookOpen className="w-3 h-3" />
                    {m.meta.citations.map((c) => c.doc_id).join(', ')}
                  </span>
                )}
                <span className="inline-flex items-center gap-1 ml-auto text-slate-500">
                  <Clock className="w-3 h-3" />
                  {m.meta.latency_ms}ms · {m.meta.llm_mode}
                </span>
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="text-xs text-slate-400 animate-pulse px-2">
            Executing RBAC-scoped warehouse tools & verifying policy citations...
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(input);
        }}
        className="p-3 border-t border-slate-800 bg-slate-900 flex gap-2"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask your Copilot..."
          className="flex-1 rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white text-xs font-medium inline-flex items-center gap-1.5 transition cursor-pointer"
        >
          <Send className="w-3.5 h-3.5" />
          Send
        </button>
      </form>
    </div>
  );
}
