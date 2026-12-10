import { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
} from 'recharts';
import { TrendingDown, ShieldAlert, Landmark, Sparkles, AlertTriangle } from 'lucide-react';
import { api, fmtAed } from '../api';
import { CopilotPanel } from './CopilotPanel';

export function ExecutiveView() {
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.executiveOverview().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) {
    return (
      <div className="p-6 rounded-xl border border-rose-800 bg-rose-950/30 text-rose-200 text-sm">
        Failed to load Executive Command Center: {error}. Ensure the FastAPI backend is running on port 8000.
      </div>
    );
  }
  if (!data) {
    return <div className="p-6 text-sm text-slate-400 animate-pulse">Loading UAE Bank Executive Command Center...</div>;
  }

  const h = data.headline;
  const sim = data.retention_simulation;
  const declineRows = (data.balance_decline?.root_causes || []).map((r: any) => ({
    name: r.root_cause.replace('Unresolved CBUAE SLA Complaint Friction', 'CBUAE SLA Breaches').replace('Maturing FD/Wakala Rate Shopping', 'Maturing FD/Wakala').replace('External Outflow to Rival UAE Banks', 'Rival Bank Outflow'),
    outflow: Math.abs(r.casa_outflow_m_aed),
    cifs: r.affected_customers,
  }));

  return (
    <div className="space-y-6">
      {/* Executive KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3">
        <KpiCard label="Total TRB" value={fmtAed(h.total_trb_aed, true)} sub={`${h.total_customers.toLocaleString()} Active CIFs`} icon={<Landmark className="w-4 h-4 text-emerald-400" />} />
        <KpiCard
          label="CASA 90d Change"
          value={fmtAed(h.casa_net_change_90d_aed, true)}
          sub={`${h.casa_growth_90d_pct}% vs 90d ago`}
          accent="text-rose-400"
          icon={<TrendingDown className="w-4 h-4 text-rose-400" />}
        />
        <KpiCard
          label="TRB at Churn Risk"
          value={fmtAed(h.total_trb_at_risk_aed, true)}
          sub={`${h.critical_churn_cifs} Critical · ${h.high_churn_cifs} High`}
          accent="text-amber-400"
          icon={<ShieldAlert className="w-4 h-4 text-amber-400" />}
        />
        <KpiCard
          label="Annual Rev at Risk"
          value={fmtAed(h.total_revenue_at_risk_aed, true)}
          sub={`Of ${fmtAed(h.est_annual_revenue_aed, true)} Total Rev`}
          accent="text-amber-300"
        />
        <KpiCard
          label="NBO Cross-Sell Pipeline"
          value={fmtAed(h.cross_sell_pipeline_aed, true)}
          sub={`Avg ${h.avg_product_penetration} Prods / CIF`}
          accent="text-sky-400"
          icon={<Sparkles className="w-4 h-4 text-sky-400" />}
        />
        <KpiCard
          label="CBUAE SLA & WPS Alerts"
          value={`${h.sla_breached_cifs} SLA`}
          sub={`${h.wps_stop_cifs} WPS Salary Stops`}
          accent="text-rose-300"
          icon={<AlertTriangle className="w-4 h-4 text-rose-400" />}
        />
      </div>

      {/* Main Split: Diagnostics Charts + Live Executive Copilot */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-7 space-y-5">
          {/* Segment TRB vs Churn Exposure */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h3 className="text-sm font-semibold text-white">Segment TRB vs. Churn Risk Exposure (AED M)</h3>
                <p className="text-xs text-slate-400">Priority & Private concentrate the highest absolute AED balance exposure</p>
              </div>
            </div>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.by_segment} margin={{ top: 5, right: 16, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="segment" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', fontSize: 12 }} />
                  <Bar dataKey="trb_m_aed" name="Total TRB (AED M)" fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="trb_at_risk_m_aed" name="TRB at Risk (AED M)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Root-Cause Balance Decline Attribution */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
              <h3 className="text-sm font-semibold text-white mb-1">CASA Decline Root Causes (AED M Outflow)</h3>
              <p className="text-xs text-slate-400 mb-3">Attributed across declining CIFs over last 90 days</p>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={declineRows} layout="vertical" margin={{ top: 0, right: 12, left: 10, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                    <YAxis dataKey="name" type="category" width={120} tick={{ fill: '#cbd5e1', fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', fontSize: 12 }} />
                    <Bar dataKey="outflow" name="CASA Outflow (AED M)" radius={[0, 4, 4, 0]}>
                      {declineRows.map((_: any, i: number) => (
                        <Cell key={i} fill={i === 0 ? '#f43f5e' : i === 1 ? '#fb923c' : '#38bdf8'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* 30-Day Management Retention Action Impact */}
            <div className="rounded-xl border border-emerald-900/60 bg-gradient-to-br from-slate-900 to-emerald-950/30 p-4 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-emerald-300">30-Day Retention Sprint ROI</h3>
                  <span className="text-xs font-bold px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                    {sim.estimated_roi_multiple}x ROI
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Targeting {sim.target_high_critical_cifs} Critical/High-Risk CIFs @ {sim.assumed_save_rate_pct}% save rate:
                </p>
                <div className="grid grid-cols-2 gap-2.5 mt-3">
                  <div className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800">
                    <div className="text-[11px] text-slate-400">TRB Preserved</div>
                    <div className="text-base font-bold text-white">AED {sim.trb_preserved_m_aed}M</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-950/70 border border-slate-800">
                    <div className="text-[11px] text-slate-400">Annual Rev Saved</div>
                    <div className="text-base font-bold text-emerald-400">AED {sim.annual_revenue_preserved_m_aed}M</div>
                  </div>
                </div>
              </div>
              <ul className="mt-3 space-y-1.5 text-xs text-slate-300">
                <li>• <strong>FD/Wakala Defense:</strong> {sim.action_buckets.fd_wakala_defense_cifs} deposits (AED {sim.action_buckets.fd_wakala_pool_m_aed}M pool)</li>
                <li>• <strong>WPS Salary Rescue:</strong> {sim.action_buckets.wps_salary_outreach_cifs} customers with missed credits</li>
                <li>• <strong>CBUAE SLA Desk:</strong> {sim.action_buckets.cbuae_sla_recovery_cifs} overdue tickets &gt;5 days</li>
              </ul>
            </div>
          </div>
        </div>

        {/* Live Executive Copilot */}
        <div className="xl:col-span-5">
          <CopilotPanel
            title="Executive Copilot"
            subtitle="Board-ready balance diagnostics, segment growth & ROI action plans"
            accentClass="from-sky-500 to-indigo-600"
            starterPrompts={[
              'Why are balances declining and what actions should management take?',
              'Which segments drive growth and cross-sell revenue?',
              'Which RMs and branches need immediate regional support?',
            ]}
            onSend={(prompt) => api.executiveCopilot(prompt)}
          />
        </div>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  accent = 'text-white',
  icon,
}: {
  label: string;
  value: string;
  sub: string;
  accent?: string;
  icon?: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3.5">
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>{label}</span>
        {icon}
      </div>
      <div className={`text-lg font-bold mt-1 ${accent}`}>{value}</div>
      <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>
    </div>
  );
}
