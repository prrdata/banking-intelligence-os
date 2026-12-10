import { useEffect, useState } from 'react';
import { Landmark, Users, BookOpen, ShieldCheck, Sparkles } from 'lucide-react';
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
    { id: 'knowledge', label: 'Knowledge Intelligence', icon: <BookOpen className="w-4 h-4" /> },
    { id: 'governance', label: 'AI Governance & MRM', icon: <ShieldCheck className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen bg-[#F6F8FB] text-[#0F2942] flex flex-col">
      {/* Executive Glass Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md shadow-[0_1px_2px_rgba(15,41,66,0.04)]">
        <div className="max-w-[1440px] mx-auto px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[#0F2942] via-[#133A5C] to-[#0D7C66] flex items-center justify-center shadow-sm">
              <Sparkles className="w-5 h-5 text-[#F6D38B]" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-[16px] font-semibold tracking-[-0.015em] text-[#0F2942]">
                  Banking Intelligence OS
                </h1>
                <span className="text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-[#FBF6EA] text-[#9A6B16] border border-[#EAD7AD]">
                  UAE Edition · AED
                </span>
              </div>
              <p className="text-[12px] text-slate-500 mt-0.5">
                {health
                  ? `${health.bank_name} · Engine: ${health.llm_mode === 'deterministic_offline' ? 'Deterministic Gold SQL + RAG' : health.llm_mode}`
                  : 'Connecting to Banking Intelligence API...'}
              </p>
            </div>
          </div>

          <nav className="flex flex-wrap items-center gap-1.5 bg-slate-100/90 p-1 rounded-xl border border-slate-200/70">
            {navItems.map((item) => (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-[13px] font-medium transition-all cursor-pointer ${
                  tab === item.id
                    ? 'bg-[#0F2942] text-white shadow-sm'
                    : 'text-slate-600 hover:text-[#0F2942] hover:bg-white/70'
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
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-6 py-7">
        {tab === 'executive' && <ExecutiveView />}
        {tab === 'rm' && <RMWorkbenchView />}
        {tab === 'knowledge' && <KnowledgeHubView />}
        {tab === 'governance' && <GovernanceView />}
      </main>
    </div>
  );
}
