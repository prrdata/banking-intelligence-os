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
import { TrendingDown, ShieldAlert, Landmark, Sparkles, AlertTriangle, ArrowUpRight } from 'lucide-react';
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
      <div className="p-6 rounded-2xl border border-rose-200 bg-rose-50 text-rose-800 text-sm">
        Failed to load Executive Command Center: {error}. Ensure the FastAPI backend is running on port 8000.
      </div>
    );
  }
  if (!data) {
    return <div className="p-6 text-sm text-slate-500 animate-pulse">Loading Executive Command Center...</div>;
  }

  const h = data.headline;
  const sim = data.retention_simulation;
  const declineRows = (data.balance_decline?.root_causes || []).map((r: any) => ({
    name: r.root_cause
      .replace('Unresolved CBUAE SLA Complaint Friction', 'CBUAE SLA Breaches')
      .replace('Maturing FD/Wakala Rate Shopping', 'Maturing FD / Wakala')
      .replace('External Outflow to Rival UAE Banks', 'Rival Bank Outflow')
      .replace('Expat Visa/EID Expiry & Relocation', 'Expat EID / Relocation')
      .replace('Normal Liquidity Fluctuation / Other', 'Normal Fluctuation'),
    outflow: Math.abs(r.casa_outflow_m_aed),
    cifs: r.affected_customers,
  }));

  return (
    <div className="space-y-6">
      {/* Executive KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-6 gap-3.5">
        <KpiCard
          label="Total Relationship Balance"
          value={fmtAed(h.total_trb_aed, true)}
          sub={`${h.total_customers.toLocaleString()} Active CIFs`}
          icon={<Landmark className="w-4 h-4 text-[#0F2942]" />}
          iconBg="bg-slate-100"
        />
        <KpiCard
          label="CASA 90-Day Change"
          value={fmtAed(h.casa_net_change_90d_aed, true)}
          sub={`${h.casa_growth_90d_pct}% vs 90d ago`}
          accent="text-[#BE123C]"
          icon={<TrendingDown className="w-4 h-4 text-[#BE123C]" />}
          iconBg="bg-rose-50"
        />
        <KpiCard
          label="TRB at Churn Risk"
          value={fmtAed(h.total_trb_at_risk_aed, true)}
          sub={`${h.critical_churn_cifs} Critical · ${h.high_churn_cifs} High`}
          accent="text-[#B45309]"
          icon={<ShieldAlert className="w-4 h-4 text-[#B45309]" />}
          iconBg="bg-amber-50"
        />
        <KpiCard
          label="Annual Revenue at Risk"
          value={fmtAed(h.total_revenue_at_risk_aed, true)}
          sub={`Of ${fmtAed(h.est_annual_revenue_aed, true)} Total Rev`}
          accent="text-[#9A6B16]"
          icon={<ArrowUpRight className="w-4 h-4 text-[#9A6B16]" />}
          iconBg="bg-[#FBF6EA]"
        />
        <KpiCard
          label="NBO Cross-Sell Pipeline"
          value={fmtAed(h.cross_sell_pipeline_aed, true)}
          sub={`Avg ${h.avg_product_penetration} Prods / CIF`}
          accent="text-[#0D7C66]"
          icon={<Sparkles className="w-4 h-4 text-[#0D7C66]" />}
          iconBg="bg-emerald-50"
        />
        <KpiCard
          label="CBUAE SLA & WPS Alerts"
          value={`${h.sla_breached_cifs} SLA`}
          sub={`${h.wps_stop_cifs} WPS Salary Stops`}
          accent="text-[#BE123C]"
          icon={<AlertTriangle className="w-4 h-4 text-[#BE123C]" />}
          iconBg="bg-rose-50"
        />
      </div>

      {/* Main Split: Executive Visual Analytics + Executive Copilot */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-7 space-y-6">
          {/* Segment TRB vs Churn Exposure */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)]">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-[15px] font-semibold text-[#0F2942] tracking-[-0.01em]">
                  Segment TRB vs. Churn Risk Exposure (AED M)
                </h3>
                <p className="text-[12.5px] text-slate-500 mt-0.5">
                  Priority & Private portfolios hold the largest absolute AED balance exposure
                </p>
              </div>
              <div className="flex items-center gap-3 text-[11.5px] text-slate-500">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#0F2942]" /> Total TRB
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-sm bg-[#D99B26]" /> TRB at Risk
                </span>
              </div>
            </div>
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.by_segment} margin={{ top: 6, right: 12, left: 0, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#EDF1F7" vertical={false} />
                  <XAxis dataKey="segment" tick={{ fill: '#475569', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      border: '1px solid #E2E8F0',
                      borderRadius: '12px',
                      boxShadow: '0 4px 16px rgba(15,41,66,0.08)',
                      fontSize: 12.5,
                      color: '#0F2942',
                    }}
                  />
                  <Bar dataKey="trb_m_aed" name="Total TRB (AED M)" fill="#0F2942" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="trb_at_risk_m_aed" name="TRB at Risk (AED M)" fill="#D99B26" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Root-Cause Decline + 30-Day Management Sprint ROI */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)]">
              <h3 className="text-[14.5px] font-semibold text-[#0F2942]">CASA Decline Root Causes (AED M)</h3>
              <p className="text-[12px] text-slate-500 mt-0.5 mb-4">90-day outflow attribution across declining CIFs</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={declineRows} layout="vertical" margin={{ top: 0, right: 14, left: 6, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EDF1F7" horizontal={false} />
                    <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis dataKey="name" type="category" width={128} tick={{ fill: '#334155', fontSize: 11.5 }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        border: '1px solid #E2E8F0',
                        borderRadius: '10px',
                        boxShadow: '0 4px 14px rgba(15,41,66,0.08)',
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="outflow" name="CASA Outflow (AED M)" radius={[0, 6, 6, 0]}>
                      {declineRows.map((_: any, i: number) => (
                        <Cell
                          key={i}
                          fill={i === 0 ? '#BE123C' : i === 1 ? '#D97706' : i === 2 ? '#1D4ED8' : '#64748B'}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-2xl border border-[#0F2942]/15 bg-gradient-to-br from-[#0F2942] via-[#133657] to-[#0E4A53] text-white p-5 shadow-[0_6px_20px_rgba(15,41,66,0.14)] flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-[14.5px] font-semibold text-white">30-Day Retention Sprint ROI</h3>
                  <span className="text-[12px] font-semibold px-2.5 py-0.5 rounded-full bg-[#F6D38B]/20 text-[#F6D38B] border border-[#F6D38B]/30 num">
                    {sim.estimated_roi_multiple}x ROI
                  </span>
                </div>
                <p className="text-[12px] text-slate-300 mt-1">
                  Targeting {sim.target_high_critical_cifs} Critical/High-Risk CIFs @ {sim.assumed_save_rate_pct}% save rate:
                </p>
                <div className="grid grid-cols-2 gap-3 mt-4">
                  <div className="p-3 rounded-xl bg-white/10 border border-white/15">
                    <div className="text-[11px] text-slate-300">TRB Preserved</div>
                    <div className="text-[17px] font-semibold text-white num mt-0.5">
                      AED {sim.trb_preserved_m_aed}M
                    </div>
                  </div>
                  <div className="p-3 rounded-xl bg-white/10 border border-white/15">
                    <div className="text-[11px] text-slate-300">Annual Rev Saved</div>
                    <div className="text-[17px] font-semibold text-[#7CE8C8] num mt-0.5">
                      AED {sim.annual_revenue_preserved_m_aed}M
                    </div>
                  </div>
                </div>
              </div>
              <ul className="mt-4 space-y-2 text-[12.5px] text-slate-200 border-t border-white/15 pt-3.5">
                <li className="flex justify-between">
                  <span className="text-slate-300">FD / Wakala Defense</span>
                  <strong className="num font-medium">{sim.action_buckets.fd_wakala_defense_cifs} deposits (AED {sim.action_buckets.fd_wakala_pool_m_aed}M)</strong>
                </li>
                <li className="flex justify-between">
                  <span className="text-slate-300">WPS Salary Rescue</span>
                  <strong className="num font-medium">{sim.action_buckets.wps_salary_outreach_cifs} CIFs</strong>
                </li>
                <li className="flex justify-between">
                  <span className="text-slate-300">CBUAE SLA Desk</span>
                  <strong className="num font-medium">{sim.action_buckets.cbuae_sla_recovery_cifs} overdue tickets</strong>
                </li>
              </ul>
            </div>
          </div>
        </div>

        {/* Live Executive Copilot */}
        <div className="xl:col-span-5">
          <CopilotPanel
            title="Executive Copilot"
            subtitle="Instant customer metrics, balance diagnostics & board action plans"
            accent="navy"
            starterPrompts={[
              'What is the total customer base segment wise?',
              'Why are balances declining and what actions should management take?',
              'Which segments drive growth and cross-sell revenue?',
              'Top 5 customers by TRB',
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
  accent = 'text-[#0F2942]',
  icon,
  iconBg = 'bg-slate-100',
}: {
  label: string;
  value: string;
  sub: string;
  accent?: string;
  icon?: React.ReactNode;
  iconBg?: string;
}) {
  return (
    <div className="rounded-2xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_3px_rgba(15,41,66,0.04)] hover:shadow-[0_4px_12px_rgba(15,41,66,0.06)] transition-shadow">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[12px] font-medium text-slate-500 leading-tight">{label}</span>
        {icon && <div className={`p-1.5 rounded-lg ${iconBg} shrink-0`}>{icon}</div>}
      </div>
      <div className={`text-[20px] font-semibold tracking-[-0.02em] num mt-2 ${accent}`}>{value}</div>
      <div className="text-[11.5px] text-slate-400 mt-1">{sub}</div>
    </div>
  );
}
