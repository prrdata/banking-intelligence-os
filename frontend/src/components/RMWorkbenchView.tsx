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
    <div className="space-y-6">
      {/* RM Persona Switcher & Portfolio Summary Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_4px_rgba(15,41,66,0.04)]">
        <div className="flex items-center gap-3.5">
          <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200/80 text-[#0D7C66]">
            <UserCheck className="w-5 h-5" />
          </div>
          <div>
            <div className="text-[11.5px] font-medium text-slate-500">
              Active Relationship Manager Scope (RBAC Enforced)
            </div>
            <select
              value={selectedRm}
              onChange={(e) => setSelectedRm(e.target.value)}
              className="mt-1 bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-1.5 text-[13.5px] font-semibold text-[#0F2942] focus:outline-none focus:border-[#0D7C66] focus:bg-white"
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
          <div className="flex flex-wrap gap-3">
            <StatPill label="Portfolio TRB" value={fmtAed(p.total_trb_aed, true)} />
            <StatPill label="TRB at Risk" value={fmtAed(p.total_trb_at_risk_aed, true)} color="text-[#B45309]" />
            <StatPill label="Immediate (<30d)" value={`${p.immediate_call_cifs} CIFs`} color="text-[#BE123C]" />
            <StatPill label="Cross-Sell Pipeline" value={fmtAed(p.cross_sell_pipeline_aed, true)} color="text-[#1D4ED8]" />
            <StatPill label="Est. RM Incentive" value={fmtAed(p.potential_rm_incentive_aed)} color="text-[#0D7C66]" />
          </div>
        )}
      </div>

      {/* Main Split: Priority Call List + RM Copilot */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-7 space-y-6">
          {/* Morning Call List */}
          <div className="rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_4px_rgba(15,41,66,0.04)] overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <PhoneCall className="w-4 h-4 text-[#0D7C66]" />
                <h3 className="text-[14.5px] font-semibold text-[#0F2942]">
                  Prioritized Morning Call List (Who · Why · When)
                </h3>
              </div>
              <span className="text-[12px] text-slate-400">Select any row for Customer 360 & SHAP</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[13px]">
                <thead className="bg-slate-50/80 text-slate-500 border-b border-slate-100 text-[12px]">
                  <tr>
                    <th className="px-4 py-2.5 font-medium">Customer</th>
                    <th className="px-3 py-2.5 font-medium">TRB / 90d Δ</th>
                    <th className="px-3 py-2.5 font-medium">Churn & Timing</th>
                    <th className="px-3 py-2.5 font-medium">Primary SHAP Driver</th>
                    <th className="px-3 py-2.5 font-medium">Action Focus</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(workbench?.call_list || []).map((c: any) => (
                    <tr
                      key={c.cif_id}
                      onClick={() => openCustomer(c.cif_id)}
                      className="hover:bg-slate-50/90 cursor-pointer transition-colors"
                    >
                      <td className="px-4 py-3">
                        <div className="font-semibold text-[#0F2942]">{c.full_name}</div>
                        <div className="text-[11.5px] text-slate-500">
                          {c.cif_id} · {c.banking_preference}
                        </div>
                      </td>
                      <td className="px-3 py-3 num">
                        <div className="font-semibold text-[#0F2942]">{fmtAed(c.trb_aed, true)}</div>
                        <div className={`text-[11.5px] ${c.casa_delta_90d_pct < 0 ? 'text-[#BE123C]' : 'text-[#0D7C66]'}`}>
                          CASA {c.casa_delta_90d_pct >= 0 ? '+' : ''}{(c.casa_delta_90d_pct * 100).toFixed(1)}%
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <span
                          className={`inline-block px-2 py-0.5 rounded-md text-[11.5px] font-semibold num ${
                            c.churn_risk_tier === 'Critical'
                              ? 'bg-rose-50 text-[#BE123C] border border-rose-200'
                              : c.churn_risk_tier === 'High'
                                ? 'bg-amber-50 text-[#B45309] border border-amber-200'
                                : 'bg-slate-100 text-slate-600'
                          }`}
                        >
                          {(c.churn_probability * 100).toFixed(1)}% · {c.churn_risk_tier}
                        </span>
                        <div className="text-[11px] text-slate-400 mt-0.5">{c.churn_urgency_window}</div>
                      </td>
                      <td className="px-3 py-3 text-slate-600 max-w-[210px] text-[12.5px]">{c.churn_driver_1}</td>
                      <td className="px-3 py-3">
                        {c.service_recovery_first_flag ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-rose-50 text-[#BE123C] border border-rose-200 text-[11px] font-medium">
                            <AlertOctagon className="w-3 h-3" /> Service Recovery
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-blue-50 text-[#1D4ED8] border border-blue-200 text-[11px] font-medium">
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

          {/* Top Compliant Cross-Sell Leads */}
          <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)]">
            <div className="flex items-center justify-between mb-3.5">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#1D4ED8]" />
                <h3 className="text-[14.5px] font-semibold text-[#0F2942]">Top CBUAE-Compliant Cross-Sell Leads</h3>
              </div>
              <span className="text-[12px] font-medium text-[#0D7C66]">Sharia & DBR Verified · SLA-Safe</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {(workbench?.cross_sell_opportunities || []).slice(0, 4).map((o: any) => (
                <div
                  key={`${o.cif_id}-${o.recommended_product}`}
                  onClick={() => openCustomer(o.cif_id)}
                  className="p-3.5 rounded-xl border border-slate-200/80 bg-[#FAFBFD] hover:bg-white hover:border-[#0D7C66]/40 hover:shadow-xs cursor-pointer transition"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13px] font-semibold text-[#0F2942]">{o.full_name}</span>
                    <span className="text-[11.5px] font-semibold text-[#0D7C66] bg-emerald-50 px-2 py-0.5 rounded-md border border-emerald-200/70 num">
                      +{fmtAed(o.rm_incentive_aed)} Inc.
                    </span>
                  </div>
                  <div className="text-[13px] text-[#1D4ED8] font-medium mt-1">{o.recommended_product}</div>
                  <div className="text-[12px] text-slate-500 mt-1 line-clamp-2 leading-relaxed">{o.offer_rationale}</div>
                  <div className="text-[11.5px] text-slate-400 mt-2 flex justify-between num">
                    <span>Propensity {(o.propensity_score * 100).toFixed(1)}%</span>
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
            subtitle={`Scoped to ${p?.rm_name || selectedRm} — Call prep, NBOs & CBUAE Policies`}
            accent="teal"
            starterPrompts={[
              'Who should I call today and why are they at risk?',
              'What products should I offer this week for highest RM incentive?',
              'How many customers are in my portfolio and what is my total TRB?',
              'What is the CBUAE DBR cap and fee waiver limit?',
            ]}
            onSend={(prompt) => api.rmCopilot(selectedRm, prompt)}
          />
        </div>
      </div>

      {/* Customer 360 Side Drawer */}
      {(selectedCustomer || loadingCust) && (
        <div className="fixed inset-0 z-50 bg-[#0F2942]/35 backdrop-blur-xs flex justify-end">
          <div className="w-full max-w-2xl bg-white border-l border-slate-200 h-full overflow-y-auto p-6 space-y-5 shadow-2xl">
            {loadingCust ? (
              <div className="text-sm text-slate-500 animate-pulse">Loading Customer 360...</div>
            ) : (
              selectedCustomer && (
                <>
                  <div className="flex items-start justify-between border-b border-slate-100 pb-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-[19px] font-semibold text-[#0F2942]">{selectedCustomer.full_name}</h2>
                        <span className="text-[12px] px-2.5 py-0.5 rounded-md bg-slate-100 text-slate-600 font-medium">
                          {selectedCustomer.cif_id}
                        </span>
                        <span className="text-[12px] px-2.5 py-0.5 rounded-md bg-emerald-50 text-[#0D7C66] border border-emerald-200 font-medium">
                          {selectedCustomer.banking_preference}
                        </span>
                      </div>
                      <p className="text-[12.5px] text-slate-500 mt-1">
                        {selectedCustomer.segment} · {selectedCustomer.residency_status} ({selectedCustomer.nationality_group}) · {selectedCustomer.emirate} · RM: {selectedCustomer.rm_name}
                      </p>
                    </div>
                    <button
                      onClick={() => setSelectedCustomer(null)}
                      className="p-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-500 cursor-pointer"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  {/* Relationship Value & Risk */}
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
                  <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-4 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#B45309]">
                        Churn Intelligence (LightGBM + TreeSHAP)
                      </h4>
                      <span className="text-[13px] font-semibold text-[#BE123C] num">
                        {(selectedCustomer.churn_probability * 100).toFixed(1)}% · {selectedCustomer.churn_urgency_window}
                      </span>
                    </div>
                    <div className="text-[13px] text-slate-700 space-y-1 leading-relaxed">
                      <div>• <strong className="text-[#0F2942]">Driver 1:</strong> {selectedCustomer.churn_driver_1}</div>
                      <div>• <strong className="text-[#0F2942]">Driver 2:</strong> {selectedCustomer.churn_driver_2}</div>
                      <div>• <strong className="text-[#0F2942]">Driver 3:</strong> {selectedCustomer.churn_driver_3}</div>
                    </div>
                    <div className="pt-2.5 border-t border-amber-200/80 text-[13px] text-[#0D7C66]">
                      <strong>Recommended Retention Action:</strong> {selectedCustomer.recommended_retention_action}
                    </div>
                  </div>

                  {/* Cross-Sell Offers */}
                  <div className="space-y-2.5">
                    <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#1D4ED8] flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4" /> Next-Best-Offers (CBUAE & Sharia Filtered)
                    </h4>
                    {(selectedCustomer.cross_sell_offers || []).length === 0 ? (
                      <div className="text-[13px] text-slate-500 p-3.5 rounded-xl bg-slate-50 border border-slate-200">
                        No credit offers eligible (CBUAE DBR / AECB or Service Recovery restriction).
                      </div>
                    ) : (
                      selectedCustomer.cross_sell_offers.map((o: any) => (
                        <div key={o.offer_rank} className="p-3.5 rounded-xl bg-[#FAFBFD] border border-slate-200 text-[13px] space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-[#0F2942]">
                              #{o.offer_rank} {o.recommended_product}
                            </span>
                            <span className="text-[#0D7C66] font-semibold text-[12px] num">
                              Exp Rev {fmtAed(o.expected_revenue_aed)} · RM Inc {fmtAed(o.rm_incentive_aed)}
                            </span>
                          </div>
                          <p className="text-slate-600 text-[12.5px]">{o.offer_rationale}</p>
                          <p className="text-[11.5px] text-[#1D4ED8]">{o.cbuae_compliance_note}</p>
                        </div>
                      ))
                    )}
                  </div>

                  {/* Complaints */}
                  {(selectedCustomer.complaints || []).length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-[12px] font-semibold uppercase tracking-wider text-[#BE123C]">
                        Recent Complaints & CBUAE 5-Day SLA Status
                      </h4>
                      {selectedCustomer.complaints.map((cmp: any) => (
                        <div key={cmp.complaint_id} className="p-3.5 rounded-xl bg-rose-50/70 border border-rose-200 text-[13px] flex justify-between items-center">
                          <div>
                            <div className="font-semibold text-[#0F2942]">{cmp.category} ({cmp.severity})</div>
                            <div className="text-[12px] text-slate-500">
                              {cmp.complaint_id} · Open {cmp.days_open} days · CSAT {cmp.csat_score}/5
                            </div>
                          </div>
                          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${cmp.sla_breached_flag && !cmp.is_resolved ? 'bg-[#BE123C] text-white' : 'bg-white text-slate-600 border border-slate-200'}`}>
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

function StatPill({ label, value, color = 'text-[#0F2942]' }: { label: string; value: string; color?: string }) {
  return (
    <div className="px-3.5 py-2 rounded-xl bg-[#FAFBFD] border border-slate-200/80">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className={`text-[14px] font-semibold num mt-0.5 ${color}`}>{value}</div>
    </div>
  );
}

function MiniMetric({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="p-3 rounded-xl bg-[#FAFBFD] border border-slate-200/80">
      <div className="text-[11.5px] text-slate-500">{label}</div>
      <div className="text-[15px] font-semibold text-[#0F2942] num mt-0.5">{value}</div>
      {sub && <div className="text-[11px] text-slate-400">{sub}</div>}
    </div>
  );
}
