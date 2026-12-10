import { useEffect, useState } from 'react';
import { ShieldCheck, Activity, FileCheck2 } from 'lucide-react';
import { api } from '../api';

export function GovernanceView() {
  const [execData, setExecData] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);

  useEffect(() => {
    api.executiveOverview().then(setExecData);
    api.auditLogs().then(setLogs);
  }, []);

  const mc = execData?.model_card;
  const vm = mc?.validation_metrics;

  return (
    <div className="space-y-6">
      {/* CBUAE Model Risk Management Card */}
      {mc && vm && (
        <div className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_4px_rgba(15,41,66,0.04)] space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3.5">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-xl bg-emerald-50 text-[#0D7C66]">
                <FileCheck2 className="w-5 h-5" />
              </div>
              <div>
                <h2 className="text-[15px] font-semibold text-[#0F2942]">
                  CBUAE Model Risk Management (MRM) Governance Card
                </h2>
                <p className="text-[12.5px] text-slate-500">
                  {mc.model_name} · Trained on {mc.training_rows.toLocaleString()} non-leaked historical CIFs · Scored {mc.live_scored_rows.toLocaleString()} live CIFs
                </p>
              </div>
            </div>
            <span className="text-[12px] font-medium px-3 py-1 rounded-full bg-emerald-50 text-[#0D7C66] border border-emerald-200">
              Exact TreeSHAP Explainable
            </span>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-3.5">
            <MetricBox label="Validation ROC-AUC" value={vm.roc_auc.toFixed(4)} />
            <MetricBox label="Validation PR-AUC" value={vm.pr_auc.toFixed(4)} />
            <MetricBox label="Brier Score (Calibration)" value={vm.brier_score.toFixed(4)} />
            <MetricBox label="Top-Decile Lift" value={`${vm.top_decile_lift}x`} accent="text-[#0D7C66]" />
            <MetricBox label="Top-20% Churn Capture" value={`${(vm.top_20pct_churn_capture * 100).toFixed(1)}%`} accent="text-[#1D4ED8]" />
          </div>

          <div>
            <h4 className="text-[12px] font-semibold uppercase tracking-wider text-slate-500 mb-2.5">
              Top Global SHAP Feature Attributions (Mean |SHAP|)
            </h4>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
              {(mc.top_global_shap_drivers || []).map((d: any) => (
                <div key={d.feature} className="px-3.5 py-2.5 rounded-xl bg-[#FAFBFD] border border-slate-200/80 flex justify-between text-[12.5px]">
                  <span className="text-slate-700 truncate font-medium">{d.feature}</span>
                  <span className="num text-[#9A6B16] font-semibold ml-2">{d.mean_abs_shap}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Immutable AI Audit Trail */}
      <div className="rounded-2xl border border-slate-200/90 bg-white shadow-[0_1px_4px_rgba(15,41,66,0.04)] overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-[#1D4ED8]" />
            <h3 className="text-[14.5px] font-semibold text-[#0F2942]">
              Immutable AI Copilot Audit Log (UAE PDPL PII-Redacted)
            </h3>
          </div>
          <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#0D7C66]">
            <ShieldCheck className="w-4 h-4" /> Emirates ID, Phone & Email Auto-Masked
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[12.5px]">
            <thead className="bg-slate-50/80 text-slate-500 border-b border-slate-100 text-[12px]">
              <tr>
                <th className="px-4 py-2.5 font-medium">Timestamp (UTC)</th>
                <th className="px-3 py-2.5 font-medium">Actor / Role</th>
                <th className="px-3 py-2.5 font-medium">Copilot</th>
                <th className="px-3 py-2.5 font-medium">Prompt (PII Redacted)</th>
                <th className="px-3 py-2.5 font-medium">Tools Invoked</th>
                <th className="px-3 py-2.5 font-medium">Mode / Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                    No Copilot audit events yet. Send a message in RM Copilot or Executive Copilot to see live audit rows.
                  </td>
                </tr>
              ) : (
                logs.map((l, idx) => (
                  <tr key={idx} className="hover:bg-slate-50/70">
                    <td className="px-4 py-2.5 text-slate-500 num text-[12px]">
                      {String(l.timestamp_utc).slice(0, 19).replace('T', ' ')}
                    </td>
                    <td className="px-3 py-2.5 text-[#0F2942] font-medium">
                      {l.actor_id} <span className="text-slate-400 font-normal">({l.role})</span>
                    </td>
                    <td className="px-3 py-2.5 text-[#1D4ED8] font-medium">{l.copilot_type}</td>
                    <td className="px-3 py-2.5 text-slate-700 max-w-xs truncate">{l.prompt_redacted}</td>
                    <td className="px-3 py-2.5 text-slate-500 text-[11.5px] max-w-xs truncate">{l.tools_called}</td>
                    <td className="px-3 py-2.5 text-slate-500 num text-[12px]">
                      {l.llm_mode} · {l.latency_ms}ms
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function MetricBox({ label, value, accent = 'text-[#0F2942]' }: { label: string; value: string; accent?: string }) {
  return (
    <div className="p-3.5 rounded-xl bg-[#FAFBFD] border border-slate-200/80">
      <div className="text-[11.5px] text-slate-500">{label}</div>
      <div className={`text-[19px] font-semibold num mt-1 ${accent}`}>{value}</div>
    </div>
  );
}
