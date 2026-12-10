import { useEffect, useState } from 'react';
import { PhoneCall, AlertOctagon, Sparkles, UserCheck, X, ShieldCheck } from 'lucide-react';
import { api, fmtAed } from '../api';
import { CopilotPanel } from './CopilotPanel';

export function RMWorkbenchView() {
  const [rms, setRms] = useState<any[]>([]);
  const [selectedRm, setSelectedRm] = useState('RM014');
  const [workbench, setWorkbench] = useState<any>(null);
  const [selectedCustomer, setSelectedCustomer] = useState<any>(null);
  const [loadingCust, setLoadingCust] = useState(false);

  useEffect(() => {
    api.rms().then((list) => {
      setRms(list);
      if (list.length && !list.some((r) => r.rm_id === selectedRm)) {
        setSelectedRm(list[0].rm_id);
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedRm) return;
    setSelectedCustomer(null);
    api.rmWorkbench(selectedRm).then(setWorkbench);
  }, [selectedRm]);

  async function openCustomer(cifId: string) {
    setLoadingCust(true);
    try {
      const prof = await api.customer360(cifId, 'RM', selectedRm);
      setSelectedCustomer(prof);
    } finally {
      setLoadingCust(false);
    }
  }

  const p = workbench?.portfolio;

  return (
    <div className="space-y-5">
      {/* RM Persona Switcher & Portfolio Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/90 p-4">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
            <UserCheck className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs text-slate-400">Active Relationship Manager Scope (RBAC Enforced)</div>
            <select
              value={selectedRm}
              onChange={(e) => setSelectedRm(e.target.value)}
              className="mt-0.5 bg-slate-950 border border-slate-700 rounded-lg px-3 py-1.5 text-sm font-medium text-white focus:outline-none focus:border-emerald-500"
            >
              {rms.map((r) => (
                <option key={r.rm_id} value={r.rm_id}>
                  {r.rm_name} ({r.rm_id}) — {r.segment_focus} · {r.branch_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {p && (
          <div className="flex flex-wrap gap-4 text-xs">
            <StatPill label="Portfolio TRB" value={fmtAed(p.total_trb_aed, true)} />
            <StatPill label="TRB at Risk" value={fmtAed(p.total_trb_at_risk_aed, true)} color="text-amber-400" />
            <StatPill label="Immediate Calls (<30d)" value={`${p.immediate_call_cifs} CIFs`} color="text-rose-400" />
            <StatPill label="Cross-Sell Pipeline" value={fmtAed(p.cross_sell_pipeline_aed, true)} color="text-sky-400" />
            <StatPill label="Potential RM Incentive" value={fmtAed(p.potential_rm_incentive_aed)} color="text-emerald-400" />
          </div>
        )}
      </div>

      {/* Main Grid: Priority Call List + RM Copilot */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        <div className="xl:col-span-7 space-y-5">
          {/* Prioritized Daily Call List */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <PhoneCall className="w-4 h-4 text-amber-400" />
                <h3 className="text-sm font-semibold text-white">Prioritized Morning Call List (Who · Why · When)</h3>
              </div>
              <span className="text-[11px] text-slate-400">Click any customer for Customer 360 & SHAP</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-950/60 text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="px-3.5 py-2.5">Customer</th>
                    <th className="px-3 py-2.5">TRB / 90d Δ</th>
                    <th className="px-3 py-2.5">Churn Risk & When</th>
                    <th className="px-3 py-2.5">Primary SHAP Driver (Why)</th>
                    <th className="px-3 py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {(workbench?.call_list || []).map((c: any) => (
                    <tr
                      key={c.cif_id}
                      onClick={() => openCustomer(c.cif_id)}
                      className="hover:bg-slate-800/60 cursor-pointer transition"
                    >
                      <td className="px-3.5 py-2.5">
                        <div className="font-medium text-white">{c.full_name}</div>
                        <div className="text-[11px] text-slate-400">
                          {c.cif_id} · {c.banking_preference}
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-slate-200">{fmtAed(c.trb_aed, true)}</div>
                        <div className={`text-[11px] ${c.casa_delta_90d_pct < 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
                          CASA {(c.casa_delta_90d_pct * 100).toFixed(0)}%
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-[11px] font-semibold ${
                            c.churn_risk_tier === 'Critical'
                              ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                              : c.churn_risk_tier === 'High'
                                ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {(c.churn_probability * 100).toFixed(0)}% · {c.churn_risk_tier}
                        </span>
                        <div className="text-[10px] text-slate-400 mt-0.5">{c.churn_urgency_window}</div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-300 max-w-[220px]">{c.churn_driver_1}</td>
                      <td className="px-3 py-2.5">
                        {c.service_recovery_first_flag ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-rose-950 text-rose-300 border border-rose-700/60 text-[10px] font-medium">
                            <AlertOctagon className="w-3 h-3" /> Service Recovery
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-sky-950 text-sky-300 border border-sky-800/60 text-[10px]">
                            <Sparkles className="w-3 h-3" /> {c.top_nbo_category || 'Retention'}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Top Compliant Cross-Sell Queue */}
          <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-4">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-sky-400" />
                <h3 className="text-sm font-semibold text-white">Top CBUAE-Compliant Cross-Sell Leads</h3>
              </div>
              <span className="text-[11px] text-emerald-400">Sharia & DBR Verified · SLA-Safe</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {(workbench?.cross_sell_opportunities || []).slice(0, 4).map((o: any) => (
                <div
                  key={`${o.cif_id}-${o.recommended_product}`}
                  onClick={() => openCustomer(o.cif_id)}
                  className="p-3 rounded-lg border border-slate-800 bg-slate-950/70 hover:border-sky-700/60 cursor-pointer transition"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-white">{o.full_name}</span>
                    <span className="text-[11px] font-semibold text-emerald-400">
                      +{fmtAed(o.rm_incentive_aed)} RM Inc.
                    </span>
                  </div>
                  <div className="text-xs text-sky-300 font-medium mt-0.5">{o.recommended_product}</div>
                  <div className="text-[11px] text-slate-400 mt-1 line-clamp-2">{o.offer_rationale}</div>
                  <div className="text-[10px] text-slate-500 mt-1.5 flex justify-between">
                    <span>Propensity {(o.propensity_score * 100).toFixed(0)}%</span>
                    <span>Exp Rev {fmtAed(o.expected_revenue_aed)}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Live RM Copilot */}
        <div className="xl:col-span-5">
          <CopilotPanel
            title="RM Copilot"
            subtitle={`Scoped to ${p?.rm_name || selectedRm} — Call prep, NBOs & UAE Policy Citations`}
            starterPrompts={[
              'Who should I call today and why are they at risk?',
              'What products should I offer this week for highest RM incentive?',
              'What is the CBUAE DBR cap and fee waiver limit for my Priority clients?',
            ]}
            onSend={(prompt) => api.rmCopilot(selectedRm, prompt)}
          />
        </div>
      </div>

      {/* Customer 360 Deep-Dive Modal / Drawer */}
      {(selectedCustomer || loadingCust) && (
        <div className="fixed inset-0 z-50 bg-black/70 flex justify-end">
          <div className="w-full max-w-2xl bg-slate-950 border-l border-slate-800 h-full overflow-y-auto p-6 space-y-5">
            {loadingCust ? (
              <div className="text-sm text-slate-400 animate-pulse">Loading Customer 360...</div>
            ) : (
              selectedCustomer && (
                <>
                  <div className="flex items-start justify-between border-b border-slate-800 pb-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="text-lg font-bold text-white">{selectedCustomer.full_name}</h2>
                        <span className="text-xs px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                          {selectedCustomer.cif_id}
                        </span>
                        <span className="text-xs px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800/60">
                          {selectedCustomer.banking_preference}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-1">
                        {selectedCustomer.segment} · {selectedCustomer.residency_status} ({selectedCustomer.nationality_group}) · {selectedCustomer.emirate} · RM: {selectedCustomer.rm_name}
                      </p>
                    </div>
                    <button
                      onClick={() => setSelectedCustomer(null)}
                      className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-slate-400 cursor-pointer"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  {/* Relationship Value & CBUAE Risk Grid */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <MiniMetric label="Total TRB" value={fmtAed(selectedCustomer.trb_aed, true)} />
                    <MiniMetric label="Est. Annual Rev" value={fmtAed(selectedCustomer.est_annual_revenue_aed)} />
                    <MiniMetric
                      label="CBUAE DBR"
                      value={`${(selectedCustomer.cbuae_dbr_pct * 100).toFixed(1)}%`}
                      sub={`Cap ${(selectedCustomer.cbuae_dbr_cap_pct * 100).toFixed(0)}%`}
                    />
                    <MiniMetric label="AECB Score" value={`${selectedCustomer.aecb_score}`} sub={selectedCustomer.aecb_band} />
                  </div>

                  {/* Churn Intelligence Block */}
                  <div className="rounded-xl border border-amber-800/50 bg-amber-950/20 p-4 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                        Churn Intelligence (LightGBM + TreeSHAP)
                      </h4>
                      <span className="text-xs font-bold text-rose-300">
                        {(selectedCustomer.churn_probability * 100).toFixed(1)}% · {selectedCustomer.churn_urgency_window}
                      </span>
                    </div>
                    <div className="text-xs text-slate-200 space-y-1">
                      <div>• <strong>Driver 1:</strong> {selectedCustomer.churn_driver_1}</div>
                      <div>• <strong>Driver 2:</strong> {selectedCustomer.churn_driver_2}</div>
                      <div>• <strong>Driver 3:</strong> {selectedCustomer.churn_driver_3}</div>
                    </div>
                    <div className="pt-2 border-t border-amber-900/40 text-xs text-emerald-300">
                      <strong>Recommended Retention Action:</strong> {selectedCustomer.recommended_retention_action}
                    </div>
                  </div>

                  {/* Top 3 CBUAE-Compliant Cross-Sell Offers */}
                  <div className="space-y-2.5">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4" /> Next-Best-Offers (CBUAE & Sharia Filtered)
                    </h4>
                    {(selectedCustomer.cross_sell_offers || []).length === 0 ? (
                      <div className="text-xs text-slate-400 p-3 rounded-lg bg-slate-900 border border-slate-800">
                        No credit offers eligible (CBUAE DBR / AECB or Service Recovery restriction).
                      </div>
                    ) : (
                      selectedCustomer.cross_sell_offers.map((o: any) => (
                        <div key={o.offer_rank} className="p-3 rounded-lg bg-slate-900 border border-slate-800 text-xs space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-white">
                              #{o.offer_rank} {o.recommended_product}
                            </span>
                            <span className="text-emerald-400 font-medium">
                              Exp Rev {fmtAed(o.expected_revenue_aed)} · RM Inc {fmtAed(o.rm_incentive_aed)}
                            </span>
                          </div>
                          <p className="text-slate-300">{o.offer_rationale}</p>
                          <p className="text-[11px] text-sky-400">{o.cbuae_compliance_note}</p>
                        </div>
                      ))
                    )}
                  </div>

                  {/* Complaints History */}
                  {(selectedCustomer.complaints || []).length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-rose-300">
                        Recent Complaints & CBUAE 5-Day SLA Status
                      </h4>
                      {selectedCustomer.complaints.map((cmp: any) => (
                        <div key={cmp.complaint_id} className="p-3 rounded-lg bg-rose-950/25 border border-rose-900/50 text-xs flex justify-between">
                          <div>
                            <div className="font-medium text-white">{cmp.category} ({cmp.severity})</div>
                            <div className="text-slate-400">
                              {cmp.complaint_id} · Open {cmp.days_open} days · CSAT {cmp.csat_score}/5
                            </div>
                          </div>
                          <span className={`self-center px-2 py-0.5 rounded text-[11px] ${cmp.sla_breached_flag && !cmp.is_resolved ? 'bg-rose-600 text-white' : 'bg-slate-800 text-slate-300'}`}>
                            {cmp.is_resolved ? 'Resolved' : cmp.sla_breached_flag ? 'SLA BREACHED' : 'Open'}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function StatPill({ label, value, color = 'text-white' }: { label: string; value: string; color?: string }) {
  return (
    <div className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800">
      <div className="text-[10px] text-slate-400">{label}</div>
      <div className={`text-sm font-bold ${color}`}>{value}</div>
    </div>
  );
}

function MiniMetric({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
      <div className="text-[11px] text-slate-400">{label}</div>
      <div className="text-sm font-bold text-white mt-0.5">{value}</div>
      {sub && <div className="text-[10px] text-slate-500">{sub}</div>}
    </div>
  );
}
