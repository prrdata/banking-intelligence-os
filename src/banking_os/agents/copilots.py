"""RM Copilot & Executive Copilot Agent Orchestrators.

Returns clean, scannable executive responses with optional structured
`highlights` (KPI callouts) and `table` (tabular breakdown) alongside concise
grounded narrative, tool traces, and CBUAE policy citations.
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
    if abs_v >= 1e3:
        return f"{sign}AED {abs_v / 1e3:.0f}K"
    return f"{sign}AED {abs_v:,.0f}"


def _build_scope_label(seg: str | None, reg: str | None, pref: str | None, rm_label: str | None = None) -> str:
    parts = [p for p in (rm_label, seg, reg, f"{pref} Banking" if pref else None) if p]
    return " · ".join(parts) if parts else "Total Bank Portfolio"


def run_rm_copilot(
    prompt: str,
    rm_id: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """RM Copilot: returns crisp structured call lists, CIF briefs, NBOs & policy citations."""
    t0 = time.perf_counter()
    user = UserContext(role="RM", actor_id=rm_id, rm_id=rm_id)
    q = prompt.lower().strip()

    tools_called: list[str] = []
    evidence: dict[str, Any] = {}
    citations: list[dict[str, Any]] = []
    sections: list[str] = []
    highlights: list[dict[str, str]] = []
    tables: list[dict[str, Any]] = []

    seg_filter, reg_filter, pref_filter = _extract_filters(q)

    # 1. Specific Customer CIF deep-dive
    cif_match = CIF_REGEX.search(prompt)
    if cif_match:
        cif_id = cif_match.group(0).upper()
        tools_called.append(f"get_customer_360_profile({cif_id})")
        try:
            prof = get_customer_360_profile(cif_id, user=user, db_path=db_path)
            evidence["customer_360"] = mask_customer_dict_for_llm(prof)
            highlights.extend(
                [
                    {"label": "Total TRB", "value": _format_aed_compact(prof["trb_aed"]), "tone": "navy"},
                    {"label": "Churn Risk", "value": f"{prof['churn_probability']*100:.0f}% ({prof['churn_risk_tier']})", "tone": "danger"},
                    {"label": "Urgency", "value": prof["churn_urgency_window"], "tone": "amber"},
                    {"label": "CBUAE DBR", "value": f"{prof['cbuae_dbr_pct']*100:.1f}% / {prof['cbuae_dbr_cap_pct']*100:.0f}%", "tone": "teal"},
                ]
            )
            sections.append(
                f"### Customer Brief — {prof['full_name']} ({prof['cif_id']})\n"
                f"**{prof['segment']} · {prof['banking_preference']} · {prof['emirate']}** (Income AED {prof['monthly_income_aed']:,.0f}/mo, AECB {prof['aecb_score']}).\n"
                f"- **Top Churn Drivers:** {prof['churn_driver_1']}; {prof['churn_driver_2']}.\n"
                f"- **Recommended Retention Action:** {prof['recommended_retention_action']}"
            )
            if prof["cross_sell_offers"]:
                tables.append(
                    {
                        "title": "Compliant Next-Best-Offers",
                        "columns": ["Product", "Propensity", "Exp. Revenue", "RM Incentive"],
                        "rows": [
                            [
                                o["recommended_product"],
                                f"{o['propensity_score']*100:.0f}%",
                                f"AED {o['expected_revenue_aed']:,.0f}",
                                f"AED {o['rm_incentive_aed']:,.0f}",
                            ]
                            for o in prof["cross_sell_offers"][:3]
                        ],
                    }
                )
        except (PermissionError, ValueError) as exc:
            sections.append(f"**Governance Notice:** {exc}")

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
        tools_called.extend([f"get_rm_portfolio_overview({rm_id})", f"get_portfolio_breakdown(rm={rm_id}, dim={dim})"])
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
        highlights.extend(
            [
                {"label": "Customers", "value": f"{t['customer_count']:,}", "tone": "navy"},
                {"label": "Portfolio TRB", "value": _format_aed_compact(t["total_trb_aed"]), "tone": "teal"},
                {"label": "TRB at Risk", "value": _format_aed_compact(t["total_trb_at_risk_aed"]), "tone": "amber"},
                {"label": "High/Critical", "value": f"{t['high_risk_cifs']} CIFs", "tone": "danger"},
            ]
        )
        sections.append(
            f"### {ov['rm_name']} ({ov['branch_name']}) — Portfolio Summary\n"
            f"You manage **{t['customer_count']:,} active customers** ({ov['segment_focus']}) with **{_format_aed_compact(t['total_trb_aed'])}** total TRB and **{t['avg_dbr_pct']}%** average CBUAE DBR."
        )
        tables.append(
            {
                "title": f"Breakdown by {dim.replace('_', ' ').title()}",
                "columns": [dim.replace("_", " ").title(), "Customers", "Share", "TRB"],
                "rows": [
                    [r["group_name"], f"{r['customer_count']:,}", f"{r['share_pct']}%", f"AED {r['trb_m_aed']:.2f}M"]
                    for r in bd["breakdown"]
                ],
            }
        )

    if wants_top:
        m = TOP_N_REGEX.search(q)
        top_n = int(m.group(1)) if m else 5
        sort_key = "churn" if "churn" in q else ("revenue" if "revenue" in q else ("loan" if "loan" in q else ("casa" if "casa" in q else "trb")))
        tools_called.append(f"get_top_customers(rm={rm_id}, sort={sort_key}, limit={top_n})")
        top_rows = get_top_customers(sort_key=sort_key, limit=top_n, segment_filter=seg_filter, region_filter=reg_filter, rm_id=rm_id, db_path=db_path)
        evidence["top_customers"] = [mask_customer_dict_for_llm(r) for r in top_rows]
        sections.append(f"### Top {len(top_rows)} Portfolio Customers by {sort_key.upper()}")
        tables.append(
            {
                "title": f"Ranked by {sort_key.upper()}",
                "columns": ["Customer", "TRB", "Annual Rev", "Churn Risk"],
                "rows": [
                    [
                        f"{c['full_name']} ({c['cif_id']})",
                        _format_aed_compact(c["trb_aed"]),
                        _format_aed_compact(c["est_annual_revenue_aed"]),
                        f"{c['churn_probability']*100:.0f}% ({c['churn_risk_tier']})",
                    ]
                    for c in top_rows
                ],
            }
        )

    if wants_calls:
        tools_called.extend([f"get_rm_portfolio_overview({rm_id})", f"get_rm_call_list({rm_id})"])
        overview = get_rm_portfolio_overview(rm_id, db_path=db_path)
        calls = get_rm_call_list(rm_id, limit=5, db_path=db_path)
        evidence["rm_overview"] = overview
        evidence["top_call_list"] = [mask_customer_dict_for_llm(c) for c in calls]
        if not highlights:
            highlights.extend(
                [
                    {"label": "Critical / High", "value": f"{overview['critical_cifs']} / {overview['high_cifs']}", "tone": "danger"},
                    {"label": "TRB at Risk", "value": _format_aed_compact(overview["total_trb_at_risk_aed"]), "tone": "amber"},
                    {"label": "SLA Breaches", "value": f"{overview['customers_with_sla_breach']}", "tone": "danger"},
                    {"label": "WPS Stops", "value": f"{overview['customers_with_wps_stop']}", "tone": "navy"},
                ]
            )
        sections.append(
            f"### Priority Morning Call Queue — {overview['rm_name']}\n"
            f"Focus first on the **5 customers below** ranked by immediate urgency and AED TRB at risk. Resolve any **Service Recovery** tickets before pitching new credit."
        )
        tables.append(
            {
                "title": "Top 5 Outreach Priorities",
                "columns": ["Customer", "TRB", "Risk & Timing", "Primary Driver (SHAP)"],
                "rows": [
                    [
                        f"{c['full_name']} ({c['cif_id']})",
                        _format_aed_compact(c["trb_aed"]),
                        f"{c['churn_probability']*100:.0f}% · {c['churn_urgency_window']}",
                        c["churn_driver_1"],
                    ]
                    for c in calls
                ],
            }
        )

    if wants_offers:
        tools_called.append(f"get_rm_cross_sell_opportunities({rm_id})")
        offers = get_rm_cross_sell_opportunities(rm_id, limit=5, db_path=db_path)
        evidence["cross_sell_opportunities"] = [mask_customer_dict_for_llm(o) for o in offers]
        sections.append(
            "### Top CBUAE-Compliant Cross-Sell Leads\n"
            "All offers below are pre-screened for **CBUAE DBR headroom**, **AECB score**, **Sharia preference**, and **zero open SLA breaches**."
        )
        tables.append(
            {
                "title": "Highest-Value Eligible Offers",
                "columns": ["Customer", "Recommended Product", "Propensity", "RM Incentive"],
                "rows": [
                    [
                        f"{o['full_name']} ({o['cif_id']})",
                        o["recommended_product"],
                        f"{o['propensity_score']*100:.0f}%",
                        f"AED {o['rm_incentive_aed']:,.0f}",
                    ]
                    for o in offers
                ],
            }
        )

    if wants_policy:
        tools_called.append("search_bank_policies")
        rag_res = search_bank_policies_tool(prompt)
        evidence["policy_rag"] = rag_res
        citations = rag_res.get("citations", [])
        sections.append(f"### Policy & Regulatory Guidance\n{rag_res['answer']}")

    if not sections:
        rag_try = search_bank_policies_tool(prompt)
        if rag_try.get("grounded"):
            tools_called.append("search_bank_policies")
            citations = rag_try.get("citations", [])
            evidence["policy_rag"] = rag_try
            sections.append(f"### Policy Guidance\n{rag_try['answer']}")
        else:
            sections.append(
                "I couldn't map that question to a specific portfolio metric or policy in offline mode.\n"
                "- Try: *\"Who should I call today?\"*, *\"How many customers are in my portfolio?\"*, *\"Top 5 customers by TRB\"*, or *\"What is the CBUAE DBR cap?\"*"
            )

    fallback = "\n\n".join(sections)
    answer, llm_mode = llm_adapter.synthesize(
        system_prompt=(
            "You are the UAE Banking Intelligence OS RM Copilot. Give a crisp, executive, "
            "scannable answer (max 6 short bullets) using ONLY GROUNDED_DATA. Preserve citations."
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
        "highlights": highlights[:4],
        "tables": tables,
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
    """Executive Copilot: crisp, boardroom-ready answers with structured KPIs & tables."""
    t0 = time.perf_counter()
    user = UserContext(role="EXECUTIVE", actor_id=actor_id)
    q = prompt.lower().strip()

    tools_called: list[str] = []
    evidence: dict[str, Any] = {}
    citations: list[dict[str, Any]] = []
    sections: list[str] = []
    highlights: list[dict[str, str]] = []
    tables: list[dict[str, Any]] = []

    seg_filter, reg_filter, pref_filter = _extract_filters(q)
    breakdown_dim = _detect_breakdown_dimension(q)

    wants_decline = any(k in q for k in ("declin", "drop", "outflow", "bleed", "why are balance", "why is casa", "why are casa", "attrition driver", "churn driver"))
    wants_growth = any(k in q for k in ("drive growth", "driving growth", "growth driver", "cross sell", "cross-sell", "nbo", "penetration", "which segment"))
    wants_action = any(k in q for k in ("action", "management take", "board", "recommend", "strategy", "retention sprint", "roi", "what should", "how to save", "how do we save"))
    wants_rm_perf = any(k in q for k in ("which rm", "rm performance", "branch", "underperform", "regional support", "rm scorecard", "rms need"))
    wants_policy = any(k in q for k in POLICY_KEYWORDS)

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

    # 1. Direct Customer Base / KPI / Dimensional Breakdown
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

        asks_only_customers = any(k in q for k in ("customer base", "total customer", "how many customer", "customer count")) and not any(
            k in q for k in ("trb", "casa", "loan", "revenue", "dbr", "risk", "deposit", "fd")
        )

        highlights.extend(
            [
                {"label": "Active Customers", "value": f"{t['customer_count']:,}", "tone": "navy"},
                {"label": "Total TRB", "value": _format_aed_compact(t["total_trb_aed"]), "tone": "teal"},
                {"label": "Total CASA", "value": _format_aed_compact(t["total_casa_aed"]), "tone": "navy"},
                {"label": "Avg CBUAE DBR", "value": f"{t['avg_dbr_pct']}%", "tone": "amber"},
            ]
        )

        if asks_only_customers:
            top_g = bd["breakdown"][0] if bd["breakdown"] else None
            lead = (
                f" **{top_g['group_name']}** is the largest cohort with **{top_g['customer_count']:,}** customers ({top_g['share_pct']}%)."
                if top_g and len(bd["breakdown"]) > 1
                else ""
            )
            sections.append(
                f"### {scope} — Customer Base\n"
                f"Total active customer base is **{t['customer_count']:,} customers**.{lead}"
            )
        else:
            sections.append(
                f"### {scope} — Portfolio Snapshot\n"
                f"**{t['customer_count']:,} active customers** holding **{_format_aed_compact(t['total_trb_aed'])}** TRB "
                f"(CASA **{_format_aed_compact(t['total_casa_aed'])}**, Loans **{_format_aed_compact(t['total_loans_aed'])}**) "
                f"and generating **{_format_aed_compact(t['est_annual_revenue_aed'])}** annualized revenue."
            )

        if len(bd["breakdown"]) > 1:
            if asks_only_customers:
                tables.append(
                    {
                        "title": f"Customer Base by {dim.replace('_', ' ').title()}",
                        "columns": [dim.replace("_", " ").title(), "Customers", "Share", "TRB"],
                        "rows": [
                            [r["group_name"], f"{r['customer_count']:,}", f"{r['share_pct']}%", f"AED {r['trb_m_aed']:.1f}M"]
                            for r in bd["breakdown"]
                        ],
                    }
                )
            else:
                tables.append(
                    {
                        "title": f"Portfolio by {dim.replace('_', ' ').title()}",
                        "columns": [dim.replace("_", " ").title(), "CIFs", "TRB", "CASA", "Annual Rev"],
                        "rows": [
                            [
                                r["group_name"],
                                f"{r['customer_count']:,}",
                                f"AED {r['trb_m_aed']:.1f}M",
                                f"AED {r['casa_m_aed']:.1f}M",
                                f"AED {r['annual_rev_m_aed']:.2f}M",
                            ]
                            for r in bd["breakdown"]
                        ],
                    }
                )

    # 2. Top-N Customers
    if wants_top:
        m = TOP_N_REGEX.search(q)
        top_n = int(m.group(1)) if m else 5
        sort_key = "churn" if "churn" in q else ("revenue" if "revenue" in q else ("loan" if "loan" in q else ("casa" if "casa" in q else "trb")))
        tools_called.append(f"get_top_customers(sort={sort_key}, limit={top_n})")
        top_rows = get_top_customers(sort_key=sort_key, limit=top_n, segment_filter=seg_filter, region_filter=reg_filter, db_path=db_path)
        evidence["top_customers"] = [mask_customer_dict_for_llm(r) for r in top_rows]
        sections.append(f"### Top {len(top_rows)} Customers by {sort_key.upper()}")
        tables.append(
            {
                "title": f"Top {len(top_rows)} Ranked by {sort_key.upper()}",
                "columns": ["Customer", "Segment · Region", "TRB", "Churn Risk"],
                "rows": [
                    [
                        f"{c['full_name']} ({c['cif_id']})",
                        f"{c['segment']} · {c['region']}",
                        _format_aed_compact(c["trb_aed"]),
                        f"{c['churn_probability']*100:.0f}% ({c['churn_risk_tier']})",
                    ]
                    for c in top_rows
                ],
            }
        )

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
        if not highlights:
            highlights.extend(
                [
                    {"label": "90d CASA Change", "value": f"-AED {abs(h['casa_net_change_90d_aed'])/1e6:.2f}M", "tone": "danger"},
                    {"label": "Hardest-Hit Segment", "value": f"{top_seg_drop['segment']} (-{abs(top_seg_drop['casa_90d_delta_m_aed']):.1f}M)", "tone": "amber"},
                    {"label": "TRB at Risk", "value": f"AED {h['total_trb_at_risk_aed']/1e6:.1f}M", "tone": "amber"},
                ]
            )
        sections.append(
            f"### Why CASA Balances Declined ({h['casa_growth_90d_pct']}% Over 90 Days)\n"
            f"**{top_seg_drop['segment']}** accounts for **AED {abs(top_seg_drop['casa_90d_delta_m_aed']):.2f}M** of the net CASA contraction, led by maturing non-auto-renew deposits moving to rival high-yield digital banks and WPS salary stops."
        )
        tables.append(
            {
                "title": "Root-Cause CASA Outflow Attribution",
                "columns": ["Root Cause", "Affected CIFs", "CASA Outflow", "TRB Exposed"],
                "rows": [
                    [
                        rc["root_cause"],
                        f"{rc['affected_customers']:,}",
                        f"AED {rc['casa_outflow_m_aed']:+.2f}M",
                        f"AED {rc['total_trb_exposed_m_aed']:.1f}M",
                    ]
                    for rc in diag["root_causes"][:5]
                ],
            }
        )

    # 4. Segment Growth & Cross-Sell Drivers
    if wants_growth and overview is not None:
        h = overview["headline"]
        if not highlights:
            highlights.extend(
                [
                    {"label": "Annualized Rev", "value": f"AED {h['est_annual_revenue_aed']/1e6:.2f}M", "tone": "navy"},
                    {"label": "NBO Pipeline", "value": f"AED {h['cross_sell_pipeline_aed']/1e6:.2f}M/yr", "tone": "teal"},
                    {"label": "Avg Products", "value": f"{h['avg_product_penetration']} / CIF", "tone": "navy"},
                ]
            )
        sections.append(
            "### Segment Growth & Cross-Sell Revenue Drivers\n"
            "**Private** and **Priority** lead relationship value and revenue, while **Emerging Affluent** and **Priority** hold the highest compliant cross-sell expansion potential."
        )
        tables.append(
            {
                "title": "Segment Value & NBO Pipeline",
                "columns": ["Segment", "CIFs", "TRB", "Annual Rev", "NBO Pipeline"],
                "rows": [
                    [
                        s["segment"],
                        f"{s['customers']:,}",
                        f"AED {s['trb_m_aed']:.1f}M",
                        f"AED {s['annual_revenue_m_aed']:.2f}M",
                        f"AED {s['nbo_pipeline_m_aed']:.2f}M",
                    ]
                    for s in overview["by_segment"]
                ],
            }
        )

    # 5. RM & Branch Performance
    if wants_rm_perf:
        tools_called.append("list_all_rms")
        rms = list_all_rms(db_path=db_path)
        worst_rms = sorted(rms, key=lambda r: r["casa_net_change_90d_aed"])[:5]
        evidence["at_risk_rms"] = worst_rms
        sections.append(
            "### Branches & RMs Needing Immediate Regional Support\n"
            "Ranked by 90-day portfolio CASA outflow and unresolved CBUAE SLA/WPS pressure:"
        )
        tables.append(
            {
                "title": "Priority RM Coaching & Retention Support",
                "columns": ["RM · Branch", "Segment", "CASA 90d Δ", "TRB at Risk", "SLA / WPS"],
                "rows": [
                    [
                        f"{r['rm_name']} ({r['branch_name']})",
                        r["segment_focus"],
                        f"AED {r['casa_net_change_90d_aed']/1e6:+.2f}M",
                        f"AED {r['trb_at_risk_aed']/1e6:.1f}M",
                        f"{r['customers_with_sla_breach']} / {r['customers_with_wps_stop']}",
                    ]
                    for r in worst_rms
                ],
            }
        )

    # 6. Management Action Plan & ROI Simulation
    if wants_action and overview is not None:
        h = overview["headline"]
        tools_called.extend(["simulate_retention_action_impact", "search_bank_policies"])
        sim = simulate_retention_action_impact(save_rate_pct=35.0, db_path=db_path)
        rag_ret = search_bank_policies_tool("Priority FD Wakala retention rate bonus WPS cashback CBUAE SLA complaint")
        evidence["retention_simulation"] = sim
        citations = rag_ret.get("citations", [])
        b = sim["action_buckets"]
        highlights.append({"label": "Sprint ROI", "value": f"{sim['estimated_roi_multiple']}x (AED {sim['trb_preserved_m_aed']}M saved)", "tone": "teal"})
        sections.append(
            "### Recommended Management Action Plan (30-Day Sprint)\n"
            f"Targeting **{sim['target_high_critical_cifs']} Critical/High-risk CIFs** at a **{sim['assumed_save_rate_pct']:.0f}% save rate** preserves **AED {sim['trb_preserved_m_aed']:.2f}M TRB** and **AED {sim['annual_revenue_preserved_m_aed']:.2f}M/yr revenue** (**{sim['estimated_roi_multiple']}x ROI**):\n"
            f"- **FD & Wakala Defense:** Quote +45 bps Priority / +60 bps Private pricing on **{b['fd_wakala_defense_cifs']} maturing deposits (AED {b['fd_wakala_pool_m_aed']:.1f}M)** [CIR-RET-003].\n"
            f"- **WPS Salary Rescue:** 24h outreach + AED 750–1,500 cashback for **{b['wps_salary_outreach_cifs']} missed WPS CIFs** [CIR-RET-003].\n"
            f"- **CBUAE SLA Recovery:** Clear **{b['cbuae_sla_recovery_cifs']} overdue tickets (>5 days)** with authorized fee waivers before cross-selling [SOP-CMP-002].\n"
            f"- **Cross-Sell Activation:** Execute the **AED {h['cross_sell_pipeline_aed']/1e6:.2f}M** compliant NBO pipeline under CBUAE DBR/KFS rules [POL-CBUAE-001]."
        )

    # 7. Policy RAG
    if wants_policy and not citations:
        tools_called.append("search_bank_policies")
        rag_res = search_bank_policies_tool(prompt)
        evidence["policy_rag"] = rag_res
        citations = rag_res.get("citations", [])
        sections.append(f"### Regulatory & Policy Reference\n{rag_res['answer']}")

    # 8. Graceful secondary RAG check or explicit clarification
    if not sections:
        rag_try = search_bank_policies_tool(prompt)
        if rag_try.get("grounded"):
            tools_called.append("search_bank_policies")
            citations = rag_try.get("citations", [])
            evidence["policy_rag"] = rag_try
            sections.append(f"### Policy Reference\n{rag_try['answer']}")
        else:
            sections.append(
                "I couldn't match that question to a bank KPI, diagnostic, or policy in offline mode.\n"
                "- Try: *\"What is the total customer base segment wise?\"*, *\"Customer base by region\"*, *\"Top 5 customers by TRB\"*, *\"Why are balances declining?\"*, or *\"What is the CBUAE DBR cap?\"*"
            )

    fallback = "\n\n".join(sections)
    answer, llm_mode = llm_adapter.synthesize(
        system_prompt=(
            "You are the UAE Banking Intelligence OS Executive Copilot. Give a concise, "
            "scannable boardroom answer (max 5 short bullets) using ONLY GROUNDED_DATA."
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
        "highlights": highlights[:4],
        "tables": tables,
        "tools_called": tools_called,
        "citations": citations,
        "llm_mode": llm_mode,
        "latency_ms": round(latency_ms, 1),
    }
