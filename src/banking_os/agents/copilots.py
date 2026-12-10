"""RM Copilot & Executive Copilot Agent Orchestrators.

Architecture:
    1. Parse role-scoped intent, metric targets, filters (segment, region,
       Islamic/Conventional, CIF IDs), and policy keywords.
    2. Invoke ONLY the exact authorized deterministic tools needed to answer
       the user's specific question (SQL Gold Marts + Hybrid RAG).
    3. Never dump an irrelevant canned report when a question is out-of-scope;
       ask for clarification or point to live LLM configuration instead.
    4. Synthesize clear, concise UAE banking answers via LLMAdapter (Gemini /
       OpenAI / On-Prem Ollama / Deterministic Offline) and write every turn
       to `gold.ai_audit_logs` with PII redacted.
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
    get_portfolio_breakdown,
    get_rm_call_list,
    get_rm_cross_sell_opportunities,
    get_rm_portfolio_overview,
    get_top_customers,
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
TOP_N_REGEX = re.compile(r"\btop\s+(\d{1,2})\b", re.IGNORECASE)

POLICY_KEYWORDS = (
    "policy", "cbuae", "dbr cap", "circular", "sop", "rule", "clawback",
    "waiver", "early settlement", "cooling", "sla rule", "kfs", "eligibility",
    "fee cap", "retention bonus", "incentive rule", "incentive payout",
)

SEGMENT_ALIASES = {
    "mass salaried": "Mass Salaried",
    "mass": "Mass Salaried",
    "emerging affluent": "Emerging Affluent",
    "affluent": "Emerging Affluent",
    "priority": "Priority",
    "private": "Private",
    "sme owner": "SME Owner",
    "sme": "SME Owner",
}

REGION_ALIASES = {
    "dubai": "Dubai",
    "abu dhabi": "Abu Dhabi",
    "sharjah": "Sharjah",
    "northern emirates": "Northern Emirates",
}


def _extract_filters(q: str) -> tuple[str | None, str | None, str | None]:
    seg_filter = None
    for alias, canonical in SEGMENT_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q):
            seg_filter = canonical
            break

    reg_filter = None
    for alias, canonical in REGION_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", q):
            reg_filter = canonical
            break

    pref_filter = None
    if re.search(r"\bislamic\b|\bsharia\b", q) and "conventional" not in q:
        pref_filter = "Islamic"
    elif re.search(r"\bconventional\b", q) and "islamic" not in q:
        pref_filter = "Conventional"

    return seg_filter, reg_filter, pref_filter


def _detect_breakdown_dimension(q: str) -> str | None:
    if any(k in q for k in ("region", "emirate", "city", "location", "geography")):
        return "region"
    if any(k in q for k in ("islamic", "conventional", "sharia", "banking preference", "banking mode")):
        return "banking_preference"
    if any(k in q for k in ("residency", "emirati", "uae national", "expat")):
        return "residency_status"
    if any(k in q for k in ("nationality", "nationalities")):
        return "nationality_group"
    if any(k in q for k in ("churn tier", "risk tier", "churn breakdown", "risk breakdown")):
        return "churn_risk_tier"
    if any(k in q for k in ("risk profile", "credit risk")):
        return "risk_profile"
    if any(k in q for k in ("profitability tier", "profit tier")):
        return "profitability_tier"
    if any(k in q for k in ("segment", "tier wise", "segment wise", "by segment")):
        return "segment"
    return None


def _format_aed_compact(val: float) -> str:
    abs_v = abs(val)
    sign = "-" if val < 0 else ""
    if abs_v >= 1e9:
        return f"{sign}AED {abs_v / 1e9:.2f}B"
    if abs_v >= 1e6:
        return f"{sign}AED {abs_v / 1e6:.2f}M"
    return f"{sign}AED {abs_v:,.0f}"


def _build_scope_label(seg: str | None, reg: str | None, pref: str | None, rm_label: str | None = None) -> str:
    parts = [p for p in (rm_label, seg, reg, f"{pref} Banking" if pref else None) if p]
    return " · ".join(parts) if parts else "Total Bank Portfolio"


def run_rm_copilot(
    prompt: str,
    rm_id: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """RM Copilot: answers specific RM questions accurately using RBAC-scoped tools."""
    t0 = time.perf_counter()
    user = UserContext(role="RM", actor_id=rm_id, rm_id=rm_id)
    q = prompt.lower().strip()

    tools_called: list[str] = []
    evidence: dict[str, Any] = {}
    citations: list[dict[str, Any]] = []
    sections: list[str] = []

    seg_filter, reg_filter, pref_filter = _extract_filters(q)

    # 1. Specific Customer CIF deep-dive
    cif_match = CIF_REGEX.search(prompt)
    if cif_match:
        cif_id = cif_match.group(0).upper()
        tools_called.append(f"get_customer_360_profile({cif_id})")
        try:
            prof = get_customer_360_profile(cif_id, user=user, db_path=db_path)
            evidence["customer_360"] = mask_customer_dict_for_llm(prof)
            offers_str = (
                ", ".join(
                    f"{o['recommended_product']} (Propensity {o['propensity_score']*100:.0f}%, Exp Rev AED {o['expected_revenue_aed']:,.0f}, RM Inc AED {o['rm_incentive_aed']:,.0f})"
                    for o in prof["cross_sell_offers"][:2]
                )
                or "None (Service-Recovery-First or CBUAE eligibility restriction)"
            )
            sections.append(
                f"### Customer 360 — {prof['full_name']} ({prof['cif_id']})\n"
                f"- **Profile:** {prof['segment']} | {prof['banking_preference']} | {prof['emirate']} | Income AED {prof['monthly_income_aed']:,.0f}/mo | AECB {prof['aecb_score']} | CBUAE DBR {prof['cbuae_dbr_pct']*100:.1f}% (Cap {prof['cbuae_dbr_cap_pct']*100:.0f}%)\n"
                f"- **Balances & Value:** TRB **AED {prof['trb_aed']:,.0f}** (CASA AED {prof['casa_balance_aed']:,.0f}, 90d Δ {prof['casa_delta_90d_pct']*100:+.1f}%; FD AED {prof['fd_balance_aed']:,.0f}) | Annual Rev **AED {prof['est_annual_revenue_aed']:,.0f}**\n"
                f"- **Churn Intelligence:** **{prof['churn_risk_tier']} ({prof['churn_probability']*100:.1f}%)** — Urgency: **{prof['churn_urgency_window']}** | TRB at Risk: AED {prof['trb_at_risk_aed']:,.0f}\n"
                f"  - *SHAP Drivers:* (1) {prof['churn_driver_1']}; (2) {prof['churn_driver_2']}; (3) {prof['churn_driver_3']}\n"
                f"  - *Playbook:* {prof['recommended_retention_action']}\n"
                f"- **Next-Best-Offers:** {offers_str}"
            )
        except (PermissionError, ValueError) as exc:
            sections.append(f"**Governance Notice:** {exc}")

    # 2. Intent detection
    wants_calls = any(k in q for k in ("call", "at risk", "churn", "urgent", "morning", "priority list", "who should i"))
    wants_offers = any(k in q for k in ("offer", "cross sell", "cross-sell", "pitch", "nbo", "what product", "recommend product", "incentive"))
    wants_top = bool(TOP_N_REGEX.search(q) or any(k in q for k in ("highest", "largest", "biggest", "top customer", "richest")))
    wants_count_or_kpi = any(
        k in q
        for k in (
            "how many", "customer base", "total customer", "count", "breakdown",
            "total trb", "total casa", "total loan", "total deposit", "total fd",
            "portfolio summary", "my portfolio", "average dbr", "avg dbr",
            "sla breach", "wps",
        )
    )
    wants_policy = any(k in q for k in POLICY_KEYWORDS) or ("dbr" in q and "cap" in q)

    if wants_count_or_kpi and not wants_calls:
        dim = _detect_breakdown_dimension(q) or "churn_risk_tier"
        tools_called.append(f"get_rm_portfolio_overview({rm_id})")
        tools_called.append(f"get_portfolio_breakdown(rm={rm_id}, dim={dim})")
        ov = get_rm_portfolio_overview(rm_id, db_path=db_path)
        bd = get_portfolio_breakdown(
            dimension=dim,
            segment_filter=seg_filter,
            region_filter=reg_filter,
            banking_pref_filter=pref_filter,
            rm_id=rm_id,
            db_path=db_path,
        )
        t = bd["totals"]
        evidence["rm_portfolio_breakdown"] = bd
        lines = [
            f"### {ov['rm_name']} ({rm_id}) — Portfolio Answer",
            f"- **Customer Base:** **{t['customer_count']:,} active customers** ({ov['segment_focus']} · {ov['branch_name']})",
            f"- **Balances:** Total TRB **{_format_aed_compact(t['total_trb_aed'])}** | CASA **{_format_aed_compact(t['total_casa_aed'])}** (90d Δ {_format_aed_compact(t['casa_90d_delta_aed'])}) | FD **{_format_aed_compact(t['total_fd_aed'])}** | Loans **{_format_aed_compact(t['total_loans_aed'])}**",
            f"- **Risk & Alerts:** {t['high_risk_cifs']} Critical/High-risk CIFs | TRB at Risk **{_format_aed_compact(t['total_trb_at_risk_aed'])}** | Avg DBR **{t['avg_dbr_pct']}%** | {ov['customers_with_sla_breach']} SLA breaches | {ov['customers_with_wps_stop']} WPS stops",
            f"\n**Breakdown by {dim.replace('_', ' ').title()}:**",
        ]
        for r in bd["breakdown"]:
            lines.append(
                f"- **{r['group_name']}:** {r['customer_count']:,} customers ({r['share_pct']}%) | TRB AED {r['trb_m_aed']:.2f}M"
            )
        sections.append("\n".join(lines))

    if wants_top:
        m = TOP_N_REGEX.search(q)
        top_n = int(m.group(1)) if m else 5
        sort_key = "churn" if "churn" in q else ("revenue" if "revenue" in q else ("loan" if "loan" in q else ("casa" if "casa" in q else "trb")))
        tools_called.append(f"get_top_customers(rm={rm_id}, sort={sort_key}, limit={top_n})")
        top_rows = get_top_customers(sort_key=sort_key, limit=top_n, segment_filter=seg_filter, region_filter=reg_filter, rm_id=rm_id, db_path=db_path)
        evidence["top_customers"] = [mask_customer_dict_for_llm(r) for r in top_rows]
        lines = [f"### Top {len(top_rows)} Customers in Your Portfolio (Ranked by {sort_key.upper()})"]
        for i, c in enumerate(top_rows, start=1):
            lines.append(
                f"{i}. **{c['full_name']} ({c['cif_id']})** — TRB {_format_aed_compact(c['trb_aed'])} | CASA {_format_aed_compact(c['casa_balance_aed'])} | Annual Rev {_format_aed_compact(c['est_annual_revenue_aed'])} | Churn {c['churn_probability']*100:.0f}% ({c['churn_risk_tier']})"
            )
        sections.append("\n".join(lines))

    if wants_calls:
        tools_called.extend([f"get_rm_portfolio_overview({rm_id})", f"get_rm_call_list({rm_id})"])
        overview = get_rm_portfolio_overview(rm_id, db_path=db_path)
        calls = get_rm_call_list(rm_id, limit=5, db_path=db_path)
        evidence["rm_overview"] = overview
        evidence["top_call_list"] = [mask_customer_dict_for_llm(c) for c in calls]
        call_lines = [
            f"### Priority Call List — {overview['rm_name']} ({overview['branch_name']})",
            f"Exposure: **{overview['critical_cifs']} Critical** & **{overview['high_cifs']} High-Risk CIFs** | **{_format_aed_compact(overview['total_trb_at_risk_aed'])} TRB at Risk** | {overview['customers_with_sla_breach']} SLA breaches | {overview['customers_with_wps_stop']} WPS stops.",
        ]
        for idx, c in enumerate(calls, start=1):
            sla_badge = " **[SERVICE RECOVERY FIRST]**" if c["service_recovery_first_flag"] else ""
            call_lines.append(
                f"{idx}. **{c['full_name']} ({c['cif_id']})** — Churn **{c['churn_probability']*100:.0f}% ({c['churn_urgency_window']})** | TRB AED {c['trb_aed']:,.0f}{sla_badge}\n"
                f"   - *Why:* {c['churn_driver_1']}; {c['churn_driver_2']}\n"
                f"   - *Action:* {c['recommended_retention_action']}"
            )
        sections.append("\n".join(call_lines))

    if wants_offers:
        tools_called.append(f"get_rm_cross_sell_opportunities({rm_id})")
        offers = get_rm_cross_sell_opportunities(rm_id, limit=5, db_path=db_path)
        evidence["cross_sell_opportunities"] = [mask_customer_dict_for_llm(o) for o in offers]
        offer_lines = ["### Top CBUAE-Compliant Cross-Sell Opportunities"]
        for idx, o in enumerate(offers, start=1):
            offer_lines.append(
                f"{idx}. **{o['full_name']} ({o['cif_id']})** → **{o['recommended_product']}** "
                f"(Propensity {o['propensity_score']*100:.0f}% | Exp Rev AED {o['expected_revenue_aed']:,.0f} | RM Incentive **AED {o['rm_incentive_aed']:,.0f}**)\n"
                f"   - *Rationale:* {o['offer_rationale']}"
            )
        sections.append("\n".join(offer_lines))

    if wants_policy:
        tools_called.append("search_bank_policies")
        rag_res = search_bank_policies_tool(prompt)
        evidence["policy_rag"] = rag_res
        citations = rag_res.get("citations", [])
        sections.append(f"### Policy & Regulatory Guidance\n{rag_res['answer']}")

    # Try RAG as a graceful secondary check before saying out-of-scope
    if not sections:
        rag_try = search_bank_policies_tool(prompt)
        if rag_try.get("grounded"):
            tools_called.append("search_bank_policies")
            citations = rag_try.get("citations", [])
            evidence["policy_rag"] = rag_try
            sections.append(f"### Policy Guidance\n{rag_try['answer']}")
        else:
            sections.append(
                "I couldn't map that exact question to a specific RM portfolio metric or bank policy in offline mode.\n\n"
                "Try asking directly, for example:\n"
                "- *\"How many customers are in my portfolio and what is my total TRB?\"*\n"
                "- *\"Who should I call today and why are they at risk?\"*\n"
                "- *\"Show my top 5 customers by TRB\"* or *\"Brief me on CIF100603\"*\n"
                "- *\"What products should I offer for highest RM incentive?\"*\n"
                "- *\"What is the CBUAE early settlement fee cap?\"*\n\n"
                "*(Tip: Set `GEMINI_API_KEY`, `OPENAI_API_KEY`, or local `OLLAMA_MODEL` in `.env` to enable open-ended LLM synthesis.)*"
            )

    fallback = "\n\n".join(sections)
    answer, llm_mode = llm_adapter.synthesize(
        system_prompt=(
            "You are the UAE Banking Intelligence OS RM Copilot. Answer ONLY the user's "
            "specific question concisely using the grounded data. Preserve exact AED figures and citations."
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
    """Executive Copilot: answers exact bank KPI/count/breakdown questions,
    balance-decline diagnostics, segment growth, RM reviews, and board action plans.
    """
    t0 = time.perf_counter()
    user = UserContext(role="EXECUTIVE", actor_id=actor_id)
    q = prompt.lower().strip()

    tools_called: list[str] = []
    evidence: dict[str, Any] = {}
    citations: list[dict[str, Any]] = []
    sections: list[str] = []

    seg_filter, reg_filter, pref_filter = _extract_filters(q)
    breakdown_dim = _detect_breakdown_dimension(q)

    # Specific strategic intents (notice we do NOT trigger these blindly!)
    wants_decline = any(k in q for k in ("declin", "drop", "outflow", "bleed", "why are balance", "why is casa", "why are casa", "attrition driver", "churn driver"))
    wants_growth = any(k in q for k in ("drive growth", "driving growth", "growth driver", "cross sell", "cross-sell", "nbo", "penetration", "which segment"))
    wants_action = any(k in q for k in ("action", "management take", "board", "recommend", "strategy", "retention sprint", "roi", "what should", "how to save", "how do we save"))
    wants_rm_perf = any(k in q for k in ("which rm", "rm performance", "branch", "underperform", "regional support", "rm scorecard", "rms need"))
    wants_policy = any(k in q for k in POLICY_KEYWORDS)

    # Direct BI / KPI / Customer Base / Breakdown / Top-N intents
    wants_top = bool(TOP_N_REGEX.search(q) or any(k in q for k in ("top customer", "largest customer", "biggest customer", "highest trb", "highest churn", "highest revenue")))
    wants_direct_kpi = any(
        k in q
        for k in (
            "customer base", "total customer", "how many customer", "count",
            "total trb", "total casa", "total balance", "total loan", "total fd", "total deposit",
            "total revenue", "annual revenue", "average dbr", "avg dbr", "aecb",
            "trb at risk", "revenue at risk", "sla breach", "wps",
            "wise", "breakdown", "split", "distribution", "by segment", "by region", "by emirate",
            "summary", "overview", "kpi",
        )
    ) or (breakdown_dim is not None and not wants_growth) or (seg_filter is not None) or (reg_filter is not None) or (pref_filter is not None)

    # 1. Direct Customer Base / KPI / Dimensional Breakdown (answers "what is the total customer base" directly!)
    if wants_direct_kpi and not (wants_decline and not any(k in q for k in ("customer base", "total customer", "how many", "wise", "breakdown"))):
        dim = breakdown_dim or "segment"
        tools_called.append(f"get_portfolio_breakdown(dim={dim})")
        bd = get_portfolio_breakdown(
            dimension=dim,
            segment_filter=seg_filter,
            region_filter=reg_filter,
            banking_pref_filter=pref_filter,
            db_path=db_path,
        )
        t = bd["totals"]
        evidence["portfolio_breakdown"] = bd
        scope = _build_scope_label(seg_filter, reg_filter, pref_filter)

        # Tailor response concisely to what the user actually asked!
        asks_only_customers = any(k in q for k in ("customer base", "total customer", "how many customer", "customer count")) and not any(
            k in q for k in ("trb", "casa", "loan", "revenue", "dbr", "risk", "deposit", "fd")
        )

        lines = [f"### {scope} — Customer Base & Portfolio Breakdown"]
        if asks_only_customers:
            lines.append(f"Total active customer base: **{t['customer_count']:,} customers**.")
        else:
            lines.append(
                f"- **Active Customers:** **{t['customer_count']:,}** | **Avg Products:** {t['avg_products']} | **Avg DBR:** {t['avg_dbr_pct']}% | **Avg AECB:** {int(t['avg_aecb_score'])}\n"
                f"- **Balances:** Total TRB **{_format_aed_compact(t['total_trb_aed'])}** | CASA **{_format_aed_compact(t['total_casa_aed'])}** (90d Δ {_format_aed_compact(t['casa_90d_delta_aed'])}) | FD/Wakala **{_format_aed_compact(t['total_fd_aed'])}** | Loans **{_format_aed_compact(t['total_loans_aed'])}**\n"
                f"- **Revenue & Risk:** Est. Annual Revenue **{_format_aed_compact(t['est_annual_revenue_aed'])}** | High/Critical Churn: **{t['high_risk_cifs']} CIFs** ({_format_aed_compact(t['total_trb_at_risk_aed'])} TRB at Risk)"
            )

        if len(bd["breakdown"]) > 1:
            lines.append(f"\n**Breakdown by {dim.replace('_', ' ').title()}:**")
            for r in bd["breakdown"]:
                if asks_only_customers:
                    lines.append(f"- **{r['group_name']}:** **{r['customer_count']:,}** customers ({r['share_pct']}%)")
                else:
                    lines.append(
                        f"- **{r['group_name']}:** {r['customer_count']:,} customers ({r['share_pct']}%) | TRB AED {r['trb_m_aed']:.2f}M | CASA AED {r['casa_m_aed']:.2f}M | Rev AED {r['annual_rev_m_aed']:.2f}M"
                    )
        sections.append("\n".join(lines))

    # 2. Top-N Customers query
    if wants_top:
        m = TOP_N_REGEX.search(q)
        top_n = int(m.group(1)) if m else 5
        sort_key = "churn" if "churn" in q else ("revenue" if "revenue" in q else ("loan" if "loan" in q else ("casa" if "casa" in q else "trb")))
        tools_called.append(f"get_top_customers(sort={sort_key}, limit={top_n})")
        top_rows = get_top_customers(sort_key=sort_key, limit=top_n, segment_filter=seg_filter, region_filter=reg_filter, db_path=db_path)
        evidence["top_customers"] = [mask_customer_dict_for_llm(r) for r in top_rows]
        lines = [f"### Top {len(top_rows)} Customers (Ranked by {sort_key.upper()})"]
        for i, c in enumerate(top_rows, start=1):
            lines.append(
                f"{i}. **{c['full_name']} ({c['cif_id']})** — {c['segment']} ({c['region']}) | TRB {_format_aed_compact(c['trb_aed'])} | Rev {_format_aed_compact(c['est_annual_revenue_aed'])} | Churn {c['churn_probability']*100:.0f}% ({c['churn_risk_tier']})"
            )
        sections.append("\n".join(lines))

    # Fetch executive overview only if needed for strategic intents
    overview = None
    if wants_decline or wants_growth or wants_action:
        tools_called.append("get_executive_overview")
        overview = get_executive_overview(db_path=db_path)
        h = overview["headline"]
        evidence["headline"] = h
        evidence["by_segment"] = overview["by_segment"]

    # 3. Balance Decline Root-Cause Diagnosis
    if wants_decline and overview is not None:
        h = overview["headline"]
        tools_called.append("diagnose_balance_decline")
        diag = diagnose_balance_decline(db_path=db_path)
        evidence["balance_decline_diagnostics"] = diag
        top_seg_drop = sorted(overview["by_segment"], key=lambda x: x["casa_90d_delta_m_aed"])[0]
        lines = [
            f"### Why CASA Balances Declined AED {abs(h['casa_net_change_90d_aed'])/1e6:.2f}M ({h['casa_growth_90d_pct']}%) Over 90 Days",
            f"- **Segment Concentration:** **{top_seg_drop['segment']}** accounts for **AED {abs(top_seg_drop['casa_90d_delta_m_aed']):.2f}M** of the CASA drop (Total Bank TRB at Churn Risk: **AED {h['total_trb_at_risk_aed']/1e6:.1f}M**).",
            "- **Root-Cause Breakdown:**",
        ]
        for rc in diag["root_causes"][:5]:
            lines.append(
                f"  - **{rc['root_cause']}:** AED {rc['casa_outflow_m_aed']:+.2f}M CASA outflow across {rc['affected_customers']} CIFs (AED {rc['total_trb_exposed_m_aed']:.1f}M TRB exposed)"
            )
        sections.append("\n".join(lines))

    # 4. Segment Growth & Cross-Sell Drivers
    if wants_growth and overview is not None:
        h = overview["headline"]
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

    # 5. RM & Branch Performance
    if wants_rm_perf:
        tools_called.append("list_all_rms")
        rms = list_all_rms(db_path=db_path)
        worst_rms = sorted(rms, key=lambda r: r["casa_net_change_90d_aed"])[:5]
        evidence["at_risk_rms"] = worst_rms
        lines = ["### Branches & RMs Requiring Immediate Regional Support"]
        for r in worst_rms:
            lines.append(
                f"- **{r['rm_name']} ({r['branch_name']}, {r['region']})** — {r['segment_focus']}: "
                f"CASA 90d Δ **AED {r['casa_net_change_90d_aed']/1e6:+.2f}M** | TRB at Risk AED {r['trb_at_risk_aed']/1e6:.2f}M | "
                f"{r['customers_with_sla_breach']} SLA breaches | {r['customers_with_wps_stop']} WPS stops"
            )
        sections.append("\n".join(lines))

    # 6. Management Action Plan & ROI Simulation
    if wants_action and overview is not None:
        h = overview["headline"]
        tools_called.extend(["simulate_retention_action_impact", "search_bank_policies"])
        sim = simulate_retention_action_impact(save_rate_pct=35.0, db_path=db_path)
        rag_ret = search_bank_policies_tool("Priority FD Wakala retention rate bonus WPS cashback CBUAE SLA complaint")
        evidence["retention_simulation"] = sim
        citations = rag_ret.get("citations", [])
        b = sim["action_buckets"]
        sections.append(
            "### Recommended Management Action Plan (30-Day Executive Sprint)\n"
            f"Targeting **{sim['target_high_critical_cifs']} Critical/High-risk CIFs** at a **{sim['assumed_save_rate_pct']:.0f}% save rate** preserves **AED {sim['trb_preserved_m_aed']:.2f}M TRB** and **AED {sim['annual_revenue_preserved_m_aed']:.2f}M annual revenue** (Est. Cost AED {sim['estimated_campaign_cost_m_aed']:.2f}M → **{sim['estimated_roi_multiple']}x ROI**):\n"
            f"1. **FD & Islamic Wakala Defense Desk:** Authorized +45 bps Priority / +60 bps Private retention pricing [CIR-RET-003 § 1. Fixed Deposit & Islamic Wakala Maturity Defense (Anti-Digital-Bank Outflow)] for **{b['fd_wakala_defense_cifs']} maturing deposits (AED {b['fd_wakala_pool_m_aed']:.1f}M)**.\n"
            f"2. **WPS Salary Rescue:** 24h RM outreach + AED 750–1,500 cashback [CIR-RET-003 § 2. WPS Salary Transfer Retention Playbook] for **{b['wps_salary_outreach_cifs']} missed WPS customers**.\n"
            f"3. **CBUAE SLA Service Recovery:** Clear **{b['cbuae_sla_recovery_cifs']} open complaints >5 days** via Service Recovery fee waivers [SOP-CMP-002 § 3. Authorized Fee Waiver & Goodwill Credit Matrix].\n"
            f"4. **Compliant Cross-Sell Activation:** Mobilize RMs on **AED {h['cross_sell_pipeline_aed']/1e6:.2f}M** pipeline under CBUAE DBR/KFS controls [POL-CBUAE-001 § 1. Debt Burden Ratio (DBR) Maximum Caps]."
        )

    # 7. Policy RAG
    if wants_policy and not citations:
        tools_called.append("search_bank_policies")
        rag_res = search_bank_policies_tool(prompt)
        evidence["policy_rag"] = rag_res
        citations = rag_res.get("citations", [])
        sections.append(f"### Regulatory & Policy Reference\n{rag_res['answer']}")

    # 8. Graceful secondary RAG check or explicit clarification (NEVER dump unrelated essays!)
    if not sections:
        rag_try = search_bank_policies_tool(prompt)
        if rag_try.get("grounded"):
            tools_called.append("search_bank_policies")
            citations = rag_try.get("citations", [])
            evidence["policy_rag"] = rag_try
            sections.append(f"### Policy Reference\n{rag_try['answer']}")
        else:
            sections.append(
                "I couldn't match that question to a bank KPI, diagnostic, or policy in offline deterministic mode.\n\n"
                "Here are questions I can answer immediately from the Gold warehouse & Policy RAG:\n"
                "- *\"What is the total customer base segment wise?\"* or *\"Customer base by region / Islamic vs Conventional\"*\n"
                "- *\"What is total TRB, CASA, and Loans in Dubai?\"* or *\"Top 5 customers by TRB\"*\n"
                "- *\"Why are balances declining and what actions should management take?\"*\n"
                "- *\"Which segments drive growth?\"* or *\"Which RMs and branches need support?\"*\n"
                "- *\"What is the CBUAE DBR cap or early settlement fee?\"*\n\n"
                "*(Tip: Add `GEMINI_API_KEY`, `OPENAI_API_KEY`, or local `OLLAMA_MODEL` in `.env` for free-form LLM synthesis.)*"
            )

    fallback = "\n\n".join(sections)
    answer, llm_mode = llm_adapter.synthesize(
        system_prompt=(
            "You are the UAE Banking Intelligence OS Executive Copilot. Answer ONLY the user's "
            "exact question concisely and quantitatively in AED using GROUNDED_DATA. Preserve policy citations."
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
