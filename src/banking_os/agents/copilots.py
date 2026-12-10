"""RM Copilot & Executive Copilot Agent Orchestrators.

Architecture:
    1. Parse role-scoped intent + entity mentions (e.g., CIF IDs, policy questions).
    2. Invoke ONLY authorized deterministic tools (SQL Gold Marts + Hybrid RAG).
    3. Synthesize clear, action-oriented UAE banking answers via LLMAdapter
       (Gemini/OpenAI when API key is set, or zero-hallucination deterministic
       synthesis offline).
    4. Record every interaction in `gold.ai_audit_logs` with PII redacted.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from banking_os.agents.llm_adapter import llm_adapter
from banking_os.agents.tools import (
    diagnose_balance_decline,
    get_customer_360_profile,
    get_executive_overview,
    get_rm_call_list,
    get_rm_cross_sell_opportunities,
    get_rm_portfolio_overview,
    list_all_rms,
    search_bank_policies_tool,
    simulate_retention_action_impact,
)
from banking_os.governance.security import (
    UserContext,
    log_ai_audit,
    mask_customer_dict_for_llm,
)

CIF_REGEX = re.compile(r"\bCIF\d{6}\b", re.IGNORECASE)

POLICY_KEYWORDS = (
    "policy", "cbuae", "dbr", "circular", "sop", "rule", "incentive", "clawback",
    "waiver", "fee", "early settlement", "cooling", "sla", "sharia", "islamic",
    "sukuk", "wakala", "murabaha", "takaful", "kfs", "eligibility", "rate",
)


def run_rm_copilot(
    prompt: str,
    rm_id: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """RM Copilot: answers 'Who should I call?', 'Who is at risk?',
    'What products should I offer?', CIF deep-dives, and bank policy lookups.
    """
    t0 = time.perf_counter()
    user = UserContext(role="RM", actor_id=rm_id, rm_id=rm_id)
    q = prompt.lower()

    tools_called: list[str] = []
    evidence: dict[str, Any] = {}
    citations: list[dict[str, Any]] = []
    sections: list[str] = []

    # 1. Check for specific Customer CIF deep-dive
    cif_match = CIF_REGEX.search(prompt)
    if cif_match:
        cif_id = cif_match.group(0).upper()
        tools_called.append(f"get_customer_360_profile({cif_id})")
        try:
            prof = get_customer_360_profile(cif_id, user=user, db_path=db_path)
            evidence["customer_360"] = mask_customer_dict_for_llm(prof)
            offers_str = (
                ", ".join(
                    f"{o['recommended_product']} (Propensity {o['propensity_score']*100:.0f}%, Exp Rev AED {o['expected_revenue_aed']:,.0f}, RM Incentive AED {o['rm_incentive_aed']:,.0f})"
                    for o in prof["cross_sell_offers"][:2]
                )
                or "None (Service-Recovery-First or CBUAE eligibility restriction)"
            )
            sections.append(
                f"### Customer 360 Brief — {prof['full_name']} ({prof['cif_id']})\n"
                f"- **Profile:** {prof['segment']} | {prof['banking_preference']} | {prof['emirate']} | Income AED {prof['monthly_income_aed']:,.0f}/mo | AECB {prof['aecb_score']} | CBUAE DBR {prof['cbuae_dbr_pct']*100:.1f}% (Cap {prof['cbuae_dbr_cap_pct']*100:.0f}%)\n"
                f"- **Balances & Value:** TRB **AED {prof['trb_aed']:,.0f}** (CASA AED {prof['casa_balance_aed']:,.0f}, 90d Δ {prof['casa_delta_90d_pct']*100:+.1f}%; FD AED {prof['fd_balance_aed']:,.0f}) | Est. Annual Revenue **AED {prof['est_annual_revenue_aed']:,.0f}**\n"
                f"- **Churn Intelligence:** **{prof['churn_risk_tier']} Risk ({prof['churn_probability']*100:.1f}%)** — Urgency: **{prof['churn_urgency_window']}** | TRB at Risk: AED {prof['trb_at_risk_aed']:,.0f}\n"
                f"  - *Top SHAP Drivers:* (1) {prof['churn_driver_1']}; (2) {prof['churn_driver_2']}; (3) {prof['churn_driver_3']}\n"
                f"  - *Recommended Action:* {prof['recommended_retention_action']}\n"
                f"- **Compliant Next-Best-Offers:** {offers_str}"
            )
        except (PermissionError, ValueError) as exc:
            sections.append(f"**Governance Notice:** {exc}")

    # 2. Call List / Who is at risk?
    wants_calls = any(k in q for k in ("call", "risk", "churn", "priority", "today", "urgent", "save", "portfolio", "morning"))
    wants_offers = any(k in q for k in ("offer", "cross", "sell", "product", "pitch", "nbo", "incentive", "revenue", "wealth", "loan", "card"))
    wants_policy = any(k in q for k in POLICY_KEYWORDS)

    # Default RM brief if query is general
    if not (cif_match or wants_calls or wants_offers or wants_policy):
        wants_calls = True
        wants_offers = True

    if wants_calls:
        tools_called.extend([f"get_rm_portfolio_overview({rm_id})", f"get_rm_call_list({rm_id})"])
        overview = get_rm_portfolio_overview(rm_id, db_path=db_path)
        calls = get_rm_call_list(rm_id, limit=5, db_path=db_path)
        evidence["rm_overview"] = overview
        evidence["top_call_list"] = [mask_customer_dict_for_llm(c) for c in calls]

        call_lines = [
            f"### Priority Call List for {overview['rm_name']} ({overview['branch_name']} — {overview['segment_focus']})",
            f"Portfolio Exposure: **{overview['critical_cifs']} Critical** & **{overview['high_cifs']} High-Risk CIFs** | **AED {overview['total_trb_at_risk_aed']/1e6:.2f}M TRB at Risk** | {overview['customers_with_sla_breach']} open CBUAE SLA breaches | {overview['customers_with_wps_stop']} WPS salary stops.",
            "",
        ]
        for idx, c in enumerate(calls, start=1):
            sla_badge = " **[SERVICE RECOVERY FIRST — DO NOT PITCH CREDIT]**" if c["service_recovery_first_flag"] else ""
            call_lines.append(
                f"{idx}. **{c['full_name']} ({c['cif_id']})** — Churn **{c['churn_probability']*100:.0f}% ({c['churn_urgency_window']})** | TRB AED {c['trb_aed']:,.0f}{sla_badge}\n"
                f"   - *Why:* {c['churn_driver_1']}; {c['churn_driver_2']}\n"
                f"   - *Playbook:* {c['recommended_retention_action']}"
            )
        sections.append("\n".join(call_lines))

    if wants_offers:
        tools_called.append(f"get_rm_cross_sell_opportunities({rm_id})")
        offers = get_rm_cross_sell_opportunities(rm_id, limit=5, db_path=db_path)
        evidence["cross_sell_opportunities"] = [mask_customer_dict_for_llm(o) for o in offers]
        offer_lines = [
            "### Top CBUAE-Compliant Cross-Sell Opportunities (Service-Recovery Safe)",
        ]
        for idx, o in enumerate(offers, start=1):
            offer_lines.append(
                f"{idx}. **{o['full_name']} ({o['cif_id']})** → **{o['recommended_product']}** "
                f"(Propensity {o['propensity_score']*100:.0f}% | Exp. Bank Rev AED {o['expected_revenue_aed']:,.0f} | RM Incentive **AED {o['rm_incentive_aed']:,.0f}**)\n"
                f"   - *Why:* {o['offer_rationale']} *(Compliance: {o['cbuae_compliance_note']})*"
            )
        sections.append("\n".join(offer_lines))

    if wants_policy:
        tools_called.append("search_bank_policies")
        rag_res = search_bank_policies_tool(prompt)
        evidence["policy_rag"] = rag_res
        citations = rag_res.get("citations", [])
        sections.append(f"### Policy & Regulatory Guidance\n{rag_res['answer']}")

    fallback = "\n\n".join(sections)
    answer, llm_mode = llm_adapter.synthesize(
        system_prompt=(
            "You are the UAE Banking Intelligence OS RM Copilot. Be concise, commercial, "
            "and strictly CBUAE/Sharia compliant. Highlight who to call, why (SHAP), "
            "what to offer, and cite exact policy tags."
        ),
        user_prompt=prompt,
        grounded_context=evidence,
        fallback_response=fallback,
    )

    latency_ms = (time.perf_counter() - t0) * 1000.0
    log_ai_audit(
        user=user,
        copilot_type="RM_COPILOT",
        prompt=prompt,
        tools_called=tools_called,
        citations_count=len(citations),
        llm_mode=llm_mode,
        latency_ms=latency_ms,
        db_path=db_path,
    )

    return {
        "copilot": "RM Copilot",
        "rm_id": rm_id,
        "answer": answer,
        "tools_called": tools_called,
        "citations": citations,
        "llm_mode": llm_mode,
        "latency_ms": round(latency_ms, 1),
    }


def run_executive_copilot(
    prompt: str,
    actor_id: str = "EXEC_CRO",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Executive Copilot: answers 'Why are balances declining?',
    'Which segments drive growth?', 'What actions should management take?',
    and branch/RM performance reviews.
    """
    t0 = time.perf_counter()
    user = UserContext(role="EXECUTIVE", actor_id=actor_id)
    q = prompt.lower()

    tools_called: list[str] = ["get_executive_overview"]
    overview = get_executive_overview(db_path=db_path)
    h = overview["headline"]
    evidence: dict[str, Any] = {"headline": h, "by_segment": overview["by_segment"]}
    citations: list[dict[str, Any]] = []
    sections: list[str] = []

    wants_decline = any(k in q for k in ("declin", "drop", "balanc", "outflow", "casa", "why", "bleed", "attrition", "churn"))
    wants_growth = any(k in q for k in ("segment", "growth", "drive", "revenue", "cross", "nbo", "penetration", "profit"))
    wants_action = any(k in q for k in ("action", "management", "board", "recommend", "strategy", "save", "impact", "roi", "what should"))
    wants_rm_perf = any(k in q for k in ("rm", "branch", "region", "performance", "team", "dubai", "abu dhabi"))
    wants_policy = any(k in q for k in POLICY_KEYWORDS)

    if not (wants_decline or wants_growth or wants_action or wants_rm_perf or wants_policy):
        wants_decline = wants_growth = wants_action = True

    if wants_decline:
        tools_called.append("diagnose_balance_decline")
        diag = diagnose_balance_decline(db_path=db_path)
        evidence["balance_decline_diagnostics"] = diag

        top_seg_drop = sorted(overview["by_segment"], key=lambda x: x["casa_90d_delta_m_aed"])[0]
        lines = [
            f"### Executive Diagnosis: Why CASA Balances Declined AED {abs(h['casa_net_change_90d_aed'])/1e6:.2f}M ({h['casa_growth_90d_pct']}%) Over 90 Days",
            f"- **Concentration:** **{top_seg_drop['segment']}** accounts for **AED {abs(top_seg_drop['casa_90d_delta_m_aed']):.2f}M** of the CASA decline (Total Bank TRB: AED {h['total_trb_aed']/1e6:.1f}M | TRB at Churn Risk: **AED {h['total_trb_at_risk_aed']/1e6:.1f}M**).",
            "- **Root-Cause Breakdown (Customers Experiencing CASA Outflow):**",
        ]
        for rc in diag["root_causes"][:5]:
            lines.append(
                f"  - **{rc['root_cause']}:** AED {rc['casa_outflow_m_aed']:+.2f}M CASA outflow across {rc['affected_customers']} CIFs (AED {rc['total_trb_exposed_m_aed']:.1f}M TRB exposed)"
            )
        sections.append("\n".join(lines))

    if wants_growth:
        lines = [
            "### Segment Growth & Cross-Sell Revenue Drivers",
            f"- Bank Annualized Revenue: **AED {h['est_annual_revenue_aed']/1e6:.2f}M** | Avg Product Penetration: **{h['avg_product_penetration']}** | Compliant NBO Pipeline: **AED {h['cross_sell_pipeline_aed']/1e6:.2f}M/yr**.",
        ]
        for s in overview["by_segment"]:
            lines.append(
                f"- **{s['segment']}** ({s['customers']} CIFs): TRB AED {s['trb_m_aed']:.1f}M | Rev AED {s['annual_revenue_m_aed']:.2f}M | "
                f"CASA 90d Δ AED {s['casa_90d_delta_m_aed']:+.2f}M | NBO Pipeline **AED {s['nbo_pipeline_m_aed']:.2f}M** | Avg Products {s['avg_products']}"
            )
        sections.append("\n".join(lines))

    if wants_rm_perf:
        tools_called.append("list_all_rms")
        rms = list_all_rms(db_path=db_path)
        worst_rms = sorted(rms, key=lambda r: r["casa_net_change_90d_aed"])[:4]
        evidence["at_risk_rms"] = worst_rms
        lines = ["### Branch & RM Portfolios Requiring Immediate Regional Support"]
        for r in worst_rms:
            lines.append(
                f"- **{r['rm_name']} ({r['branch_name']}, {r['region']})** — {r['segment_focus']}: "
                f"CASA 90d Δ **AED {r['casa_net_change_90d_aed']/1e6:+.2f}M** | TRB at Risk AED {r['trb_at_risk_aed']/1e6:.2f}M | "
                f"{r['customers_with_sla_breach']} SLA breaches | {r['customers_with_wps_stop']} WPS stops"
            )
        sections.append("\n".join(lines))

    if wants_action:
        tools_called.extend(["simulate_retention_action_impact", "search_bank_policies"])
        sim = simulate_retention_action_impact(save_rate_pct=35.0, db_path=db_path)
        rag_ret = search_bank_policies_tool("Priority FD Wakala retention rate bonus WPS cashback CBUAE SLA complaint")
        evidence["retention_simulation"] = sim
        citations = rag_ret.get("citations", [])
        b = sim["action_buckets"]
        sections.append(
            "### Recommended Management Action Plan (30-Day Executive Sprint)\n"
            f"Executing a targeted retention sprint across **{sim['target_high_critical_cifs']} Critical/High-risk CIFs** at a conservative **{sim['assumed_save_rate_pct']:.0f}% save rate** preserves **AED {sim['trb_preserved_m_aed']:.2f}M TRB** and **AED {sim['annual_revenue_preserved_m_aed']:.2f}M annual revenue** (Est. Cost AED {sim['estimated_campaign_cost_m_aed']:.2f}M → **{sim['estimated_roi_multiple']}x ROI**):\n"
            f"1. **FD & Islamic Wakala Maturity Defense Desk:** Deploy authorized +45 bps Priority / +60 bps Private retention pricing [CIR-RET-003 § 1. Fixed Deposit & Islamic Wakala Maturity Defense (Anti-Digital-Bank Outflow)] across **{b['fd_wakala_defense_cifs']} maturing non-auto-renew deposits (AED {b['fd_wakala_pool_m_aed']:.1f}M pool)**.\n"
            f"2. **WPS Salary Rescue Campaign:** Trigger 24-hour RM outreach with AED 750–1,500 cashback [CIR-RET-003 § 2. WPS Salary Transfer Retention Playbook] for **{b['wps_salary_outreach_cifs']} customers with missed WPS credits**.\n"
            f"3. **CBUAE SLA Service Recovery Sprint:** Clear all **{b['cbuae_sla_recovery_cifs']} open complaints >5 days** via Service Recovery Desk fee waivers [SOP-CMP-002 § 3. Authorized Fee Waiver & Goodwill Credit Matrix] before resuming cross-sell.\n"
            f"4. **Capital-Light Cross-Sell Activation:** Mobilize RMs on the **AED {h['cross_sell_pipeline_aed']/1e6:.2f}M** compliant Loan, Wealth/Sukuk, and Bancassurance/Takaful pipeline while enforcing CBUAE DBR & KFS controls [POL-CBUAE-001 § 1. Debt Burden Ratio (DBR) Maximum Caps]."
        )

    if wants_policy and not citations:
        tools_called.append("search_bank_policies")
        rag_res = search_bank_policies_tool(prompt)
        evidence["policy_rag"] = rag_res
        citations = rag_res.get("citations", [])
        sections.append(f"### Regulatory & Policy Reference\n{rag_res['answer']}")

    fallback = "\n\n".join(sections)
    answer, llm_mode = llm_adapter.synthesize(
        system_prompt=(
            "You are the UAE Banking Intelligence OS Executive Copilot advising the CEO, "
            "CFO, and Head of Retail/Wealth. Be board-ready, quantitative (AED), cite "
            "exact root causes and bank policy citations, and recommend concrete actions."
        ),
        user_prompt=prompt,
        grounded_context=evidence,
        fallback_response=fallback,
    )

    latency_ms = (time.perf_counter() - t0) * 1000.0
    log_ai_audit(
        user=user,
        copilot_type="EXECUTIVE_COPILOT",
        prompt=prompt,
        tools_called=tools_called,
        citations_count=len(citations),
        llm_mode=llm_mode,
        latency_ms=latency_ms,
        db_path=db_path,
    )

    return {
        "copilot": "Executive Copilot",
        "answer": answer,
        "tools_called": tools_called,
        "citations": citations,
        "llm_mode": llm_mode,
        "latency_ms": round(latency_ms, 1),
    }
