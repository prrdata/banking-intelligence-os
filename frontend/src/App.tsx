import { useEffect, useState } from 'react';
import { Landmark, Users, BookOpen, ShieldCheck, Cpu } from 'lucide-react';
import { api, type HealthResponse } from './api';
import { ExecutiveView } from './components/ExecutiveView';
import { RMWorkbenchView } from './components/RMWorkbenchView';
import { KnowledgeHubView } from './components/KnowledgeHubView';
import { GovernanceView } from './components/GovernanceView';

type Tab = 'executive' | 'rm' | 'knowledge' | 'governance';

export default function App() {
  const [tab, setTab] = useState<Tab>('executive');
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  const navItems: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: 'executive', label: 'Executive Command Center', icon: <Landmark className="w-4 h-4" /> },
    { id: 'rm', label: 'RM Workbench & Customer 360', icon: <Users className="w-4 h-4" /> },
    { id: 'knowledge', label: 'Knowledge Intelligence (RAG)', icon: <BookOpen className="w-4 h-4" /> },
    { id: 'governance', label: 'AI Governance & MRM', icon: <ShieldCheck className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Enterprise OS Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
        <div className="max-w-[1440px] mx-auto px-5 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-emerald-500 to-teal-600 flex items-center justify-center shadow">
              <Cpu className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-bold tracking-tight text-white">Banking Intelligence OS</h1>
                <span className="text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  UAE Edition · AED
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                {health ? `${health.bank_name} · LLM: ${health.llm_mode}` : 'Connecting to FastAPI Backend...'}
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap gap-1.5">
            {navItems.map((item) => (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium transition cursor-pointer ${
                  tab === item.id
                    ? 'bg-emerald-600 text-white shadow'
                    : 'bg-slate-900 text-slate-300 hover:bg-slate-800 border border-slate-800'
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      {/* Main Workspace */}
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-5 py-6">
        {tab === 'executive' && <ExecutiveView />}
        {tab === 'rm' && <RMWorkbenchView />}
        {tab === 'knowledge' && <KnowledgeHubView />}
        {tab === 'governance' && <GovernanceView />}
      </main>
    </div>
  );
}
