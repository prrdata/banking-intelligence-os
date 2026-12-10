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
      {/* Model Risk Management (CBUAE MRM) Card */}
      {mc && vm && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
            <div className="flex items-center gap-2">
              <FileCheck2 className="w-5 h-5 text-emerald-400" />
              <div>
                <h2 className="text-sm font-semibold text-white">CBUAE Model Risk Management (MRM) Governance Card</h2>
                <p className="text-xs text-slate-400">
                  {mc.model_name} · Trained on {mc.training_rows.toLocaleString()} non-leaked historical CIFs · Scored {mc.live_scored_rows.toLocaleString()} live CIFs
                </p>
              </div>
            </div>
            <span className="text-xs px-2.5 py-1 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
              Exact TreeSHAP Explainable
            </span>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <MetricBox label="Validation ROC-AUC" value={vm.roc_auc.toFixed(4)} />
            <MetricBox label="Validation PR-AUC" value={vm.pr_auc.toFixed(4)} />
            <MetricBox label="Brier Score (Calibration)" value={vm.brier_score.toFixed(4)} />
            <MetricBox label="Top-Decile Lift" value={`${vm.top_decile_lift}x`} accent="text-emerald-400" />
            <MetricBox label="Top-20% Churn Capture" value={`${(vm.top_20pct_churn_capture * 100).toFixed(1)}%`} accent="text-sky-400" />
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">
              Top Global SHAP Feature Attributions (Mean |SHAP|)
            </h4>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
              {(mc.top_global_shap_drivers || []).map((d: any) => (
                <div key={d.feature} className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-800 flex justify-between text-xs">
                  <span className="text-slate-300 truncate">{d.feature}</span>
                  <span className="font-mono text-amber-300 ml-2">{d.mean_abs_shap}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Immutable AI Audit Trail */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/90 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-sky-400" />
            <h3 className="text-sm font-semibold text-white">Immutable AI Copilot Audit Log (UAE PDPL PII-Redacted)</h3>
          </div>
          <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400">
            <ShieldCheck className="w-3.5 h-3.5" /> Emirates ID, Phone & Email Auto-Masked
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-950/60 text-slate-400 border-b border-slate-800">
              <tr>
                <th className="px-3.5 py-2.5">Timestamp (UTC)</th>
                <th className="px-3 py-2.5">Actor / Role</th>
                <th className="px-3 py-2.5">Copilot</th>
                <th className="px-3 py-2.5">Prompt (PII Redacted)</th>
                <th className="px-3 py-2.5">Tools Invoked</th>
                <th className="px-3 py-2.5">Mode / Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No Copilot audit events yet. Send a message in RM Copilot or Executive Copilot to see live audit rows.
                  </td>
                </tr>
              ) : (
                logs.map((l, idx) => (
                  <tr key={idx} className="hover:bg-slate-800/40">
                    <td className="px-3.5 py-2 text-slate-400 font-mono text-[11px]">
                      {String(l.timestamp_utc).slice(0, 19).replace('T', ' ')}
                    </td>
                    <td className="px-3 py-2 text-white">
                      {l.actor_id} <span className="text-slate-400">({l.role})</span>
                    </td>
                    <td className="px-3 py-2 text-sky-300">{l.copilot_type}</td>
                    <td className="px-3 py-2 text-slate-300 max-w-xs truncate">{l.prompt_redacted}</td>
                    <td className="px-3 py-2 text-slate-400 font-mono text-[11px] max-w-xs truncate">{l.tools_called}</td>
                    <td className="px-3 py-2 text-slate-400 text-[11px]">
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

function MetricBox({ label, value, accent = 'text-white' }: { label: string; value: string; accent?: string }) {
  return (
    <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
      <div className="text-[11px] text-slate-400">{label}</div>
      <div className={`text-lg font-bold mt-0.5 ${accent}`}>{value}</div>
    </div>
  );
}
