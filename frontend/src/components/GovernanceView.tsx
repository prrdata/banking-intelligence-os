import { useEffect, useState } from 'react';
import { ShieldCheck, Activity, FileCheck2, Lock } from 'lucide-react';
import { api } from '../api';

const FEATURE_LABELS: Record<string, string> = {
  digital_login_delta_pct: 'Mobile App Login Change (30d vs 90d)',
  casa_delta_90d_pct: '90-Day CASA Balance Change',
  casa_delta_30d_pct: '30-Day CASA Balance Change',
  wps_salary_missed_months: 'Missed WPS Salary Cycles',
  cbuae_dbr_pct: 'CBUAE Debt Burden Ratio (DBR)',
  session_drop_off_rate: 'Mobile App Session Drop-Off Rate',
  nearest_fd_maturity_days: 'Days to Fixed / Wakala Maturity',
  remittance_outflow_ratio: 'International Remittance Outflow Share',
  external_outflow_ratio: 'Rival Bank Transfer Outflow Share',
  open_sla_breached_complaints: 'Open CBUAE SLA-Breached Complaints',
  card_spend_delta_pct: 'Card Spend Velocity Change',
  days_since_last_login: 'Days Since Last Digital Login',
  aecb_score: 'AECB Credit Bureau Score',
  tenure_months: 'Customer Relationship Tenure',
};

function formatToolList(raw: string): string[] {
  try {
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) return parsed;
  } catch {
    // fall through
  }
  return raw ? [raw] : [];
}

function prettyToolName(tool: string): string {
  return tool
    .replace('get_portfolio_breakdown', 'Portfolio Breakdown')
    .replace('get_executive_overview', 'Executive Overview')
    .replace('diagnose_balance_decline', 'Balance Decline Diagnosis')
    .replace('simulate_retention_action_impact', 'Retention ROI Simulator')
    .replace('get_rm_portfolio_overview', 'RM Portfolio')
    .replace('get_rm_call_list', 'RM Call Queue')
    .replace('get_rm_cross_sell_opportunities', 'Cross-Sell NBO')
    .replace('get_customer_360_profile', 'Customer 360')
    .replace('get_top_customers', 'Top Customers')
    .replace('search_bank_policies', 'Policy RAG')
    .replace('list_all_rms', 'RM Scorecards');
}

export function GovernanceView() {
  const [execData, setExecData] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);

  useEffect(() => {
    api.executiveOverview().then(setExecData);
    api.auditLogs().then(setLogs);
  }, []);

  const mc = execData?.model_card;
  const vm = mc?.validation_metrics;
  const drivers = mc?.top_global_shap_drivers || [];
  const totalShap = drivers.reduce((acc: number, d: any) => acc + (d.mean_abs_shap || 0), 0) || 1;

  return (
    <div className="space-y-6">
      {/* CBUAE Model Risk Management Card */}
      {mc && vm && (
        <div className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200/70 text-[#0D7C66]">
                <FileCheck2 className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-[16px] font-semibold text-[#0F2942] tracking-[-0.015em]">
                  CBUAE Model Risk Management (MRM) Governance Card
                </h2>
                <p className="text-[12.5px] text-slate-500 mt-0.5">
                  Model ID: <strong className="text-[#0F2942] font-medium">{mc.model_name}</strong> · Trained on{' '}
                  <span className="num">{mc.training_rows.toLocaleString()}</span> historical T-90d CIFs · Scored{' '}
                  <span className="num">{mc.live_scored_rows.toLocaleString()}</span> active CIFs · Base Churn Rate{' '}
                  <span className="num font-medium text-[#0F2942]">{(mc.observed_base_churn_rate * 100).toFixed(1)}%</span>
                </p>
              </div>
            </div>
            <span className="text-[12px] font-semibold px-3 py-1 rounded-full bg-emerald-50 text-[#0D7C66] border border-emerald-200">
              Exact TreeSHAP Explainable
            </span>
          </div>

          {/* Executive Formatted Metrics */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3.5">
            <MetricBox
              label="Validation ROC-AUC"
              value={`${(vm.roc_auc * 100).toFixed(1)}%`}
              sub="Discrimination (Target ≥ 75%)"
            />
            <MetricBox
              label="Validation PR-AUC"
              value={`${(vm.pr_auc * 100).toFixed(1)}%`}
              sub={`vs. ${(mc.observed_base_churn_rate * 100).toFixed(1)}% Base Rate`}
            />
            <MetricBox
              label="Probability Calibration"
              value={vm.brier_score.toFixed(3)}
              sub="Brier Score (Lower = Better)"
            />
            <MetricBox
              label="Top-Decile Lift"
              value={`${vm.top_decile_lift.toFixed(2)}×`}
              sub="Over Random Outreach"
              accent="text-[#0D7C66]"
            />
            <MetricBox
              label="Top-20% Churn Capture"
              value={`${(vm.top_20pct_churn_capture * 100).toFixed(1)}%`}
              sub="Of Total 90-Day Attrition"
              accent="text-[#1D4ED8]"
            />
          </div>

          {/* Clean Human-Readable Global SHAP Feature Attribution Bars */}
          <div className="pt-1">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-[12px] font-semibold uppercase tracking-wider text-slate-500">
                Top Global Churn Drivers (Relative SHAP Importance %)
              </h4>
              <span className="text-[11.5px] text-slate-400">
                Normalized contribution share across top 8 model features
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {drivers.map((d: any) => {
                const sharePct = (d.mean_abs_shap / totalShap) * 100;
                const label = FEATURE_LABELS[d.feature] || d.feature.replace(/_/g, ' ');
                return (
                  <div
                    key={d.feature}
                    className="p-3.5 rounded-xl bg-[#FAFBFD] border border-slate-200/80 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2 text-[13px]">
                      <span className="font-medium text-[#0F2942] truncate">{label}</span>
                      <div className="flex items-center gap-2 shrink-0 num">
                        <span className="font-semibold text-[#0F2942]">{sharePct.toFixed(1)}%</span>
                        <span className="text-[11px] text-slate-400">
                          (|SHAP| {d.mean_abs_shap.toFixed(2)})
                        </span>
                      </div>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-slate-200/80 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-[#0F2942] to-[#0D7C66]"
                        style={{ width: `${Math.min(100, sharePct * 2.4)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Immutable AI Audit Trail */}
      <div className="rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_4px_rgba(15,41,66,0.04)] overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Activity className="w-4 h-4 text-[#1D4ED8]" />
            <div>
              <h3 className="text-[14.5px] font-semibold text-[#0F2942]">
                Immutable AI Copilot Audit Trail
              </h3>
              <p className="text-[12px] text-slate-500">
                Every prompt, tool call, citation count, and latency recorded for Internal Audit & CBUAE inspection
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 text-[12px] font-medium px-3 py-1 rounded-full bg-emerald-50 text-[#0D7C66] border border-emerald-200/80">
            <Lock className="w-3.5 h-3.5" /> UAE PDPL: Emirates ID, Phone & Email Auto-Masked
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[13px]">
            <thead className="bg-slate-50/80 text-slate-500 border-b border-slate-100 text-[12px]">
              <tr>
                <th className="px-5 py-3 font-medium">Timestamp (UTC)</th>
                <th className="px-3 py-3 font-medium">Actor / Role</th>
                <th className="px-3 py-3 font-medium">Copilot</th>
                <th className="px-3 py-3 font-medium">Prompt (PII Redacted)</th>
                <th className="px-3 py-3 font-medium">Tools Invoked</th>
                <th className="px-4 py-3 font-medium text-right">Engine & Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-slate-400">
                    No Copilot audit events yet. Ask a question in RM Copilot or Executive Copilot to populate the audit trail.
                  </td>
                </tr>
              ) : (
                logs.map((l, idx) => {
                  const tools = formatToolList(l.tools_called);
                  const copilotLabel =
                    l.copilot_type === 'EXECUTIVE_COPILOT' ? 'Executive Copilot' : 'RM Copilot';
                  const modeLabel =
                    l.llm_mode === 'deterministic_offline' ? 'SQL + RAG' : l.llm_mode;
                  return (
                    <tr key={idx} className="hover:bg-slate-50/70 transition-colors">
                      <td className="px-5 py-3 text-slate-500 num text-[12px] whitespace-nowrap">
                        {String(l.timestamp_utc).slice(0, 19).replace('T', ' ')}
                      </td>
                      <td className="px-3 py-3 text-[#0F2942] font-medium whitespace-nowrap">
                        {l.actor_id}{' '}
                        <span className="text-[11.5px] text-slate-400 font-normal">({l.role})</span>
                      </td>
                      <td className="px-3 py-3 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11.5px] font-medium ${
                            l.copilot_type === 'EXECUTIVE_COPILOT'
                              ? 'bg-blue-50 text-[#1D4ED8] border border-blue-200/70'
                              : 'bg-emerald-50 text-[#0D7C66] border border-emerald-200/70'
                          }`}
                        >
                          <ShieldCheck className="w-3 h-3" /> {copilotLabel}
                        </span>
                      </td>
                      <td className="px-3 py-3 text-slate-700 max-w-xs truncate" title={l.prompt_redacted}>
                        {l.prompt_redacted}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex flex-wrap gap-1 max-w-xs">
                          {tools.slice(0, 3).map((t, tIdx) => (
                            <span
                              key={tIdx}
                              className="px-2 py-0.5 rounded-md bg-slate-100 text-slate-600 text-[11px] font-medium"
                            >
                              {prettyToolName(t)}
                            </span>
                          ))}
                          {tools.length > 3 && (
                            <span className="px-1.5 py-0.5 text-[11px] text-slate-400">
                              +{tools.length - 3}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right text-slate-500 num text-[12px] whitespace-nowrap">
                        <span className="font-medium text-[#0F2942]">{modeLabel}</span> · {Number(l.latency_ms).toFixed(0)}ms
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function MetricBox({
  label,
  value,
  sub,
  accent = 'text-[#0F2942]',
}: {
  label: string;
  value: string;
  sub: string;
  accent?: string;
}) {
  return (
    <div className="p-4 rounded-xl bg-[#FAFBFD] border border-slate-200/80">
      <div className="text-[12px] font-medium text-slate-500">{label}</div>
      <div className={`text-[22px] font-semibold tracking-[-0.02em] num mt-1 ${accent}`}>{value}</div>
      <div className="text-[11.5px] text-slate-400 mt-1">{sub}</div>
    </div>
  );
}
