"""Typed, RBAC-Scoped Analytical Tools for Banking Intelligence OS Copilots & API.

Enterprise Design Principle:
    LLMs NEVER write ad-hoc SQL against raw banking tables. Every metric, call
    list, churn explanation, cross-sell offer, and executive diagnostic is computed
    deterministically by vetted, parameterized SQL tools over the Gold layer.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from banking_os.config import settings
from banking_os.data.warehouse import get_connection
from banking_os.governance.security import UserContext
from banking_os.rag.engine import get_knowledge_engine


def _df_to_records(df) -> list[dict[str, Any]]:
    # Convert NaN/numpy scalars cleanly to JSON-native Python types
    return json.loads(df.to_json(orient="records"))


# =============================================================================
# RM TOOLS (Portfolio-Scoped)
# =============================================================================


def list_all_rms(db_path: Path | None = None) -> list[dict[str, Any]]:
    con = get_connection(read_only=True, db_path=db_path)
    try:
        df = con.execute(
            """
            SELECT
                r.*,
                COALESCE(SUM(CASE WHEN ch.churn_risk_tier IN ('Critical', 'High') THEN 1 ELSE 0 END), 0) AS high_risk_cifs,
                ROUND(COALESCE(SUM(ch.trb_at_risk_aed), 0.0), 2) AS trb_at_risk_aed
            FROM gold.rm_portfolio_summary r
            LEFT JOIN gold.customer_360 c ON r.rm_id = c.rm_id
            LEFT JOIN gold.churn_predictions ch ON c.cif_id = ch.cif_id
            GROUP BY
                r.rm_id, r.rm_name, r.branch_name, r.region, r.segment_focus,
                r.monthly_revenue_target_aed, r.monthly_cross_sell_target, r.tenure_years,
                r.active_customers, r.total_trb_aed, r.total_casa_aed, r.total_casa_90d_ago_aed,
                r.casa_net_change_90d_aed, r.casa_growth_90d_pct, r.total_fd_aed,
                r.total_loans_aed, r.annualized_portfolio_revenue_aed, r.avg_products_per_customer,
                r.customers_with_sla_breach, r.customers_with_wps_stop, r.fds_maturing_45d
            ORDER BY r.rm_id
            """
        ).fetchdf()
        return _df_to_records(df)
    finally:
        con.close()


def get_rm_portfolio_overview(rm_id: str, db_path: Path | None = None) -> dict[str, Any]:
    con = get_connection(read_only=True, db_path=db_path)
    try:
        rm_df = con.execute(
            "SELECT * FROM gold.rm_portfolio_summary WHERE rm_id = ?",
            [rm_id],
        ).fetchdf()
        if rm_df.empty:
            raise ValueError(f"RM not found: {rm_id}")
        rm_info = _df_to_records(rm_df)[0]

        risk_df = con.execute(
            """
            SELECT
                COUNT(*) AS total_cifs,
                SUM(CASE WHEN churn_risk_tier = 'Critical' THEN 1 ELSE 0 END) AS critical_cifs,
                SUM(CASE WHEN churn_risk_tier = 'High' THEN 1 ELSE 0 END) AS high_cifs,
                SUM(CASE WHEN churn_urgency_window = 'Immediate (<30d)' THEN 1 ELSE 0 END) AS immediate_call_cifs,
                ROUND(SUM(trb_at_risk_aed), 2) AS total_trb_at_risk_aed,
                ROUND(SUM(revenue_at_risk_aed), 2) AS total_revenue_at_risk_aed,
                ROUND(SUM(COALESCE(top_nbo_expected_revenue_aed, 0.0)), 2) AS cross_sell_pipeline_aed,
                ROUND(SUM(COALESCE(top_nbo_rm_incentive_aed, 0.0)), 2) AS potential_rm_incentive_aed
            FROM gold.v_customer_intelligence
            WHERE rm_id = ?
            """,
            [rm_id],
        ).fetchdf()
        rm_info.update(_df_to_records(risk_df)[0])
        return rm_info
    finally:
        con.close()


def get_rm_call_list(rm_id: str, limit: int = 10, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Prioritized daily outreach queue ranked by Immediate Urgency + AED TRB at Risk."""
    con = get_connection(read_only=True, db_path=db_path)
    try:
        df = con.execute(
            """
            SELECT
                cif_id, full_name, segment, banking_preference, emirate,
                trb_aed, casa_balance_aed, casa_delta_90d_pct, fd_balance_aed,
                nearest_fd_maturity_days, wps_salary_missed_months,
                open_sla_breached_complaints, est_annual_revenue_aed,
                churn_probability, churn_risk_tier, churn_urgency_window,
                churn_driver_1, churn_driver_2, churn_driver_3,
                trb_at_risk_aed, revenue_at_risk_aed,
                recommended_retention_action,
                top_nbo_product, top_nbo_category, top_nbo_expected_revenue_aed,
                top_nbo_rm_incentive_aed, service_recovery_first_flag
            FROM gold.v_customer_intelligence
            WHERE rm_id = ?
            ORDER BY
                CASE churn_urgency_window
                    WHEN 'Immediate (<30d)' THEN 1
                    WHEN 'Near-Term (30-60d)' THEN 2
                    WHEN 'Watchlist (60-90d)' THEN 3
                    ELSE 4
                END,
                trb_at_risk_aed DESC
            LIMIT ?
            """,
            [rm_id, limit],
        ).fetchdf()
        return _df_to_records(df)
    finally:
        con.close()


def get_rm_cross_sell_opportunities(
    rm_id: str,
    category: str | None = None,
    limit: int = 10,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Top CBUAE-compliant, service-recovery-safe cross-sell opportunities for an RM."""
    con = get_connection(read_only=True, db_path=db_path)
    try:
        params: list[Any] = [rm_id]
        cat_clause = ""
        if category:
            cat_clause = "AND LOWER(o.product_category) = LOWER(?)"
            params.append(category)
        params.append(limit)

        df = con.execute(
            f"""
            SELECT
                c.cif_id, c.full_name, c.segment, c.banking_preference,
                c.monthly_income_aed, c.trb_aed, c.aecb_score, c.cbuae_dbr_pct,
                o.product_category, o.recommended_product, o.propensity_score,
                o.expected_revenue_aed, o.rm_incentive_aed,
                o.offer_rationale, o.cbuae_compliance_note, o.service_recovery_first_flag
            FROM gold.cross_sell_offers o
            JOIN gold.customer_360 c ON o.cif_id = c.cif_id
            WHERE c.rm_id = ?
              AND o.offer_rank = 1
              AND o.service_recovery_first_flag = FALSE
              {cat_clause}
            ORDER BY o.expected_revenue_aed DESC
            LIMIT ?
            """,
            params,
        ).fetchdf()
        return _df_to_records(df)
    finally:
        con.close()


def get_customer_360_profile(
    cif_id: str,
    user: UserContext,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Full Customer 360 + Churn SHAP + Top 3 NBO + Complaints with strict RM RBAC check."""
    con = get_connection(read_only=True, db_path=db_path)
    try:
        df = con.execute(
            "SELECT * FROM gold.v_customer_intelligence WHERE UPPER(cif_id) = UPPER(?)",
            [cif_id],
        ).fetchdf()
        if df.empty:
            raise ValueError(f"Customer not found: {cif_id}")

        profile = _df_to_records(df)[0]

        # Enforce RBAC: an RM may ONLY access customers in their own portfolio
        if user.role == "RM" and user.rm_id and profile["rm_id"] != user.rm_id:
            raise PermissionError(
                f"RBAC Access Denied: {cif_id} belongs to {profile['rm_name']} ({profile['rm_id']}), "
                f"not your portfolio ({user.rm_id})."
            )

        offers_df = con.execute(
            """
            SELECT offer_rank, product_category, recommended_product, propensity_score,
                   est_product_annual_revenue_aed, expected_revenue_aed, rm_incentive_aed,
                   offer_rationale, cbuae_compliance_note, service_recovery_first_flag
            FROM gold.cross_sell_offers
            WHERE UPPER(cif_id) = UPPER(?)
            ORDER BY offer_rank ASC
            """,
            [cif_id],
        ).fetchdf()

        complaints_df = con.execute(
            """
            SELECT complaint_id, category, severity, days_open, is_resolved,
                   sla_breached_flag, csat_score, created_days_ago
            FROM bronze_live.complaints
            WHERE UPPER(cif_id) = UPPER(?)
            ORDER BY created_days_ago ASC
            """,
            [cif_id],
        ).fetchdf()

        profile["cross_sell_offers"] = _df_to_records(offers_df)
        profile["complaints"] = _df_to_records(complaints_df)
        return profile
    finally:
        con.close()


def search_customers(
    user: UserContext,
    query: str = "",
    segment: str | None = None,
    risk_tier: str | None = None,
    limit: int = 25,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    con = get_connection(read_only=True, db_path=db_path)
    try:
        clauses = ["1=1"]
        params: list[Any] = []

        if user.role == "RM" and user.rm_id:
            clauses.append("rm_id = ?")
            params.append(user.rm_id)
        if query.strip():
            clauses.append("(LOWER(cif_id) LIKE ? OR LOWER(full_name) LIKE ?)")
            like = f"%{query.strip().lower()}%"
            params.extend([like, like])
        if segment:
            clauses.append("segment = ?")
            params.append(segment)
        if risk_tier:
            clauses.append("churn_risk_tier = ?")
            params.append(risk_tier)

        params.append(limit)
        sql = f"""
            SELECT
                cif_id, full_name, segment, banking_preference, emirate, rm_id, rm_name,
                trb_aed, casa_balance_aed, casa_delta_90d_pct, est_annual_revenue_aed,
                product_count, aecb_score, cbuae_dbr_pct, risk_profile,
                churn_probability, churn_risk_tier, churn_urgency_window,
                churn_driver_1, trb_at_risk_aed, top_nbo_product, top_nbo_expected_revenue_aed
            FROM gold.v_customer_intelligence
            WHERE {' AND '.join(clauses)}
            ORDER BY trb_at_risk_aed DESC
            LIMIT ?
        """
        return _df_to_records(con.execute(sql, params).fetchdf())
    finally:
        con.close()


# =============================================================================
# EXECUTIVE TOOLS (Bank-Wide Strategic Diagnostics)
# =============================================================================


def get_executive_overview(db_path: Path | None = None) -> dict[str, Any]:
    con = get_connection(read_only=True, db_path=db_path)
    try:
        headline = _df_to_records(
            con.execute(
                """
                SELECT
                    COUNT(*) AS total_customers,
                    ROUND(SUM(trb_aed), 2) AS total_trb_aed,
                    ROUND(SUM(casa_balance_aed), 2) AS total_casa_aed,
                    ROUND(SUM(casa_balance_90d_ago_aed), 2) AS total_casa_90d_ago_aed,
                    ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed), 2) AS casa_net_change_90d_aed,
                    ROUND(
                        (SUM(casa_balance_aed) - SUM(casa_balance_90d_ago_aed))
                        / NULLIF(SUM(casa_balance_90d_ago_aed), 0.0) * 100.0,
                        2
                    ) AS casa_growth_90d_pct,
                    ROUND(SUM(fd_balance_aed), 2) AS total_fd_aed,
                    ROUND(SUM(total_loan_outstanding_aed), 2) AS total_loans_aed,
                    ROUND(SUM(est_annual_revenue_aed), 2) AS est_annual_revenue_aed,
                    ROUND(AVG(product_count), 2) AS avg_product_penetration,
                    ROUND(AVG(cbuae_dbr_pct) * 100.0, 1) AS avg_dbr_pct,
                    SUM(CASE WHEN churn_risk_tier = 'Critical' THEN 1 ELSE 0 END) AS critical_churn_cifs,
                    SUM(CASE WHEN churn_risk_tier = 'High' THEN 1 ELSE 0 END) AS high_churn_cifs,
                    ROUND(SUM(trb_at_risk_aed), 2) AS total_trb_at_risk_aed,
                    ROUND(SUM(revenue_at_risk_aed), 2) AS total_revenue_at_risk_aed,
                    ROUND(SUM(COALESCE(top_nbo_expected_revenue_aed, 0.0)), 2) AS cross_sell_pipeline_aed,
                    SUM(CASE WHEN open_sla_breached_complaints > 0 THEN 1 ELSE 0 END) AS sla_breached_cifs,
                    SUM(CASE WHEN wps_salary_missed_months >= 1 THEN 1 ELSE 0 END) AS wps_stop_cifs
                FROM gold.v_customer_intelligence
                """
            ).fetchdf()
        )[0]

        by_segment = _df_to_records(
            con.execute(
                """
                SELECT
                    segment,
                    COUNT(*) AS customers,
                    ROUND(SUM(trb_aed) / 1e6, 2) AS trb_m_aed,
                    ROUND(SUM(casa_balance_aed) / 1e6, 2) AS casa_m_aed,
                    ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed) / 1e6, 2) AS casa_90d_delta_m_aed,
                    ROUND(SUM(est_annual_revenue_aed) / 1e6, 2) AS annual_revenue_m_aed,
                    ROUND(SUM(trb_at_risk_aed) / 1e6, 2) AS trb_at_risk_m_aed,
                    ROUND(SUM(COALESCE(top_nbo_expected_revenue_aed, 0.0)) / 1e6, 2) AS nbo_pipeline_m_aed,
                    ROUND(AVG(product_count), 2) AS avg_products,
                    SUM(CASE WHEN churn_risk_tier IN ('Critical', 'High') THEN 1 ELSE 0 END) AS high_risk_cifs
                FROM gold.v_customer_intelligence
                GROUP BY segment
                ORDER BY trb_m_aed DESC
                """
            ).fetchdf()
        )

        by_region = _df_to_records(
            con.execute(
                """
                SELECT
                    region,
                    COUNT(*) AS customers,
                    ROUND(SUM(trb_aed) / 1e6, 2) AS trb_m_aed,
                    ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed) / 1e6, 2) AS casa_90d_delta_m_aed,
                    ROUND(SUM(trb_at_risk_aed) / 1e6, 2) AS trb_at_risk_m_aed,
                    ROUND(SUM(est_annual_revenue_aed) / 1e6, 2) AS annual_revenue_m_aed
                FROM gold.v_customer_intelligence
                GROUP BY region
                ORDER BY trb_m_aed DESC
                """
            ).fetchdf()
        )

        nbo_by_cat = _df_to_records(
            con.execute(
                """
                SELECT
                    product_category,
                    COUNT(*) AS eligible_cifs,
                    ROUND(SUM(expected_revenue_aed) / 1e6, 2) AS expected_revenue_m_aed,
                    ROUND(AVG(propensity_score) * 100.0, 1) AS avg_propensity_pct
                FROM gold.cross_sell_offers
                WHERE offer_rank = 1
                GROUP BY product_category
                ORDER BY expected_revenue_m_aed DESC
                """
            ).fetchdf()
        )

        churn_tiers = _df_to_records(
            con.execute(
                """
                SELECT
                    churn_risk_tier AS tier,
                    COUNT(*) AS customers,
                    ROUND(SUM(trb_at_risk_aed) / 1e6, 2) AS trb_at_risk_m_aed,
                    ROUND(SUM(revenue_at_risk_aed) / 1e6, 2) AS revenue_at_risk_m_aed
                FROM gold.v_customer_intelligence
                GROUP BY churn_risk_tier
                """
            ).fetchdf()
        )

        model_card_path = settings.models_dir / "churn_model_card.json"
        model_card = (
            json.loads(model_card_path.read_text(encoding="utf-8"))
            if model_card_path.exists()
            else {}
        )

        return {
            "headline": headline,
            "by_segment": by_segment,
            "by_region": by_region,
            "nbo_by_category": nbo_by_cat,
            "churn_tiers": churn_tiers,
            "model_card": model_card,
        }
    finally:
        con.close()


def diagnose_balance_decline(db_path: Path | None = None) -> dict[str, Any]:
    """Root-cause attribution of 90-day CASA balance decline across UAE banking drivers."""
    con = get_connection(read_only=True, db_path=db_path)
    try:
        drivers = _df_to_records(
            con.execute(
                """
                WITH tagged AS (
                    SELECT
                        cif_id,
                        segment,
                        region,
                        casa_balance_aed - casa_balance_90d_ago_aed AS casa_change_90d_aed,
                        trb_aed,
                        CASE
                            WHEN wps_salary_missed_months >= 1 THEN 'WPS Salary Transfer Stopped'
                            WHEN nearest_fd_maturity_days <= 45 AND fd_auto_renew_flag = 0 THEN 'Maturing FD/Wakala Rate Shopping'
                            WHEN external_outflow_ratio >= 0.25 THEN 'External Outflow to Rival UAE Banks'
                            WHEN open_sla_breached_complaints > 0 THEN 'Unresolved CBUAE SLA Complaint Friction'
                            WHEN eid_expiry_risk_flag = 1 THEN 'Expat Visa/EID Expiry & Relocation'
                            ELSE 'Normal Liquidity Fluctuation / Other'
                        END AS root_cause
                    FROM gold.v_customer_intelligence
                    WHERE casa_balance_aed < casa_balance_90d_ago_aed
                )
                SELECT
                    root_cause,
                    COUNT(*) AS affected_customers,
                    ROUND(SUM(casa_change_90d_aed) / 1e6, 2) AS casa_outflow_m_aed,
                    ROUND(SUM(trb_aed) / 1e6, 2) AS total_trb_exposed_m_aed
                FROM tagged
                GROUP BY root_cause
                ORDER BY casa_outflow_m_aed ASC
                """
            ).fetchdf()
        )

        worst_segments = _df_to_records(
            con.execute(
                """
                SELECT
                    segment,
                    region,
                    COUNT(*) AS cifs,
                    ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed) / 1e6, 2) AS casa_net_change_m_aed,
                    ROUND(SUM(cur_month_external_transfer_aed) / 1e6, 2) AS monthly_rival_outflow_m_aed
                FROM gold.v_customer_intelligence
                GROUP BY segment, region
                ORDER BY casa_net_change_m_aed ASC
                LIMIT 6
                """
            ).fetchdf()
        )

        return {
            "root_causes": drivers,
            "worst_segment_regions": worst_segments,
        }
    finally:
        con.close()


def simulate_retention_action_impact(save_rate_pct: float = 35.0, db_path: Path | None = None) -> dict[str, Any]:
    """Quantify AED financial impact of targeted management retention interventions."""
    con = get_connection(read_only=True, db_path=db_path)
    try:
        row = con.execute(
            """
            SELECT
                SUM(CASE WHEN churn_risk_tier IN ('Critical', 'High') THEN 1 ELSE 0 END) AS target_cifs,
                ROUND(SUM(CASE WHEN churn_risk_tier IN ('Critical', 'High') THEN trb_at_risk_aed ELSE 0 END) / 1e6, 2) AS target_trb_at_risk_m,
                ROUND(SUM(CASE WHEN churn_risk_tier IN ('Critical', 'High') THEN revenue_at_risk_aed ELSE 0 END) / 1e6, 2) AS target_rev_at_risk_m,
                SUM(CASE WHEN nearest_fd_maturity_days <= 45 AND fd_auto_renew_flag = 0 AND segment IN ('Priority', 'Private', 'Emerging Affluent') THEN 1 ELSE 0 END) AS fd_defense_cifs,
                ROUND(SUM(CASE WHEN nearest_fd_maturity_days <= 45 AND fd_auto_renew_flag = 0 AND segment IN ('Priority', 'Private', 'Emerging Affluent') THEN fd_balance_aed ELSE 0 END) / 1e6, 2) AS fd_defense_pool_m,
                SUM(CASE WHEN wps_salary_missed_months >= 1 THEN 1 ELSE 0 END) AS wps_save_cifs,
                SUM(CASE WHEN open_sla_breached_complaints > 0 THEN 1 ELSE 0 END) AS sla_recovery_cifs
            FROM gold.v_customer_intelligence
            """
        ).fetchone()

        save_frac = save_rate_pct / 100.0
        trb_saved_m = round(float(row[1] or 0.0) * save_frac, 2)
        rev_saved_m = round(float(row[2] or 0.0) * save_frac, 2)
        # Cost estimate: 45 bps FD promo on saved maturing FDs + AED 1,000 WPS cashback
        est_promo_cost_m = round((float(row[4] or 0.0) * save_frac * 0.0045) + ((int(row[5] or 0) * save_frac * 1000) / 1e6), 3)
        roi_multiple = round(rev_saved_m / max(est_promo_cost_m, 0.01), 1)

        return {
            "assumed_save_rate_pct": save_rate_pct,
            "target_high_critical_cifs": int(row[0] or 0),
            "trb_preserved_m_aed": trb_saved_m,
            "annual_revenue_preserved_m_aed": rev_saved_m,
            "estimated_campaign_cost_m_aed": est_promo_cost_m,
            "estimated_roi_multiple": roi_multiple,
            "action_buckets": {
                "fd_wakala_defense_cifs": int(row[3] or 0),
                "fd_wakala_pool_m_aed": float(row[4] or 0.0),
                "wps_salary_outreach_cifs": int(row[5] or 0),
                "cbuae_sla_recovery_cifs": int(row[6] or 0),
            },
        }
    finally:
        con.close()


def search_bank_policies_tool(query: str, category: str | None = None) -> dict[str, Any]:
    return get_knowledge_engine().answer_with_citations(query=query, top_k=3, category=category)


ALLOWED_BREAKDOWN_DIMENSIONS = {
    "segment",
    "region",
    "emirate",
    "banking_preference",
    "residency_status",
    "nationality_group",
    "risk_profile",
    "churn_risk_tier",
    "profitability_tier",
}


def get_portfolio_breakdown(
    dimension: str = "segment",
    segment_filter: str | None = None,
    region_filter: str | None = None,
    banking_pref_filter: str | None = None,
    rm_id: str | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Safe, allow-listed dimensional aggregation for ad-hoc Copilot KPI & count queries."""
    dim = dimension if dimension in ALLOWED_BREAKDOWN_DIMENSIONS else "segment"
    clauses = ["1=1"]
    params: list[Any] = []
    if rm_id:
        clauses.append("rm_id = ?")
        params.append(rm_id)
    if segment_filter:
        clauses.append("LOWER(segment) = LOWER(?)")
        params.append(segment_filter)
    if region_filter:
        clauses.append("LOWER(region) = LOWER(?)")
        params.append(region_filter)
    if banking_pref_filter:
        clauses.append("LOWER(banking_preference) = LOWER(?)")
        params.append(banking_pref_filter)

    where_sql = " AND ".join(clauses)
    con = get_connection(read_only=True, db_path=db_path)
    try:
        totals = _df_to_records(
            con.execute(
                f"""
                SELECT
                    COUNT(*) AS customer_count,
                    ROUND(SUM(trb_aed), 2) AS total_trb_aed,
                    ROUND(SUM(casa_balance_aed), 2) AS total_casa_aed,
                    ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed), 2) AS casa_90d_delta_aed,
                    ROUND(SUM(fd_balance_aed), 2) AS total_fd_aed,
                    ROUND(SUM(total_loan_outstanding_aed), 2) AS total_loans_aed,
                    ROUND(SUM(est_annual_revenue_aed), 2) AS est_annual_revenue_aed,
                    ROUND(AVG(product_count), 2) AS avg_products,
                    ROUND(AVG(cbuae_dbr_pct) * 100.0, 1) AS avg_dbr_pct,
                    ROUND(AVG(aecb_score), 0) AS avg_aecb_score,
                    ROUND(SUM(trb_at_risk_aed), 2) AS total_trb_at_risk_aed,
                    SUM(CASE WHEN churn_risk_tier IN ('Critical', 'High') THEN 1 ELSE 0 END) AS high_risk_cifs
                FROM gold.v_customer_intelligence
                WHERE {where_sql}
                """,
                params,
            ).fetchdf()
        )[0]

        rows = _df_to_records(
            con.execute(
                f"""
                SELECT
                    {dim} AS group_name,
                    COUNT(*) AS customer_count,
                    ROUND(COUNT(*) * 100.0 / NULLIF(SUM(COUNT(*)) OVER (), 0), 1) AS share_pct,
                    ROUND(SUM(trb_aed) / 1e6, 2) AS trb_m_aed,
                    ROUND(SUM(casa_balance_aed) / 1e6, 2) AS casa_m_aed,
                    ROUND(SUM(est_annual_revenue_aed) / 1e6, 2) AS annual_rev_m_aed,
                    ROUND(SUM(trb_at_risk_aed) / 1e6, 2) AS trb_at_risk_m_aed
                FROM gold.v_customer_intelligence
                WHERE {where_sql}
                GROUP BY {dim}
                ORDER BY customer_count DESC
                """,
                params,
            ).fetchdf()
        )
        return {"dimension": dim, "totals": totals, "breakdown": rows}
    finally:
        con.close()


ALLOWED_SORT_COLUMNS = {
    "trb": "trb_aed",
    "casa": "casa_balance_aed",
    "fd": "fd_balance_aed",
    "loan": "total_loan_outstanding_aed",
    "revenue": "est_annual_revenue_aed",
    "churn": "churn_probability",
    "risk": "trb_at_risk_aed",
    "income": "monthly_income_aed",
}


def get_top_customers(
    sort_key: str = "trb",
    limit: int = 5,
    segment_filter: str | None = None,
    region_filter: str | None = None,
    rm_id: str | None = None,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Return top-N customers ranked by a vetted banking metric."""
    order_col = ALLOWED_SORT_COLUMNS.get(sort_key, "trb_aed")
    clauses = ["1=1"]
    params: list[Any] = []
    if rm_id:
        clauses.append("rm_id = ?")
        params.append(rm_id)
    if segment_filter:
        clauses.append("LOWER(segment) = LOWER(?)")
        params.append(segment_filter)
    if region_filter:
        clauses.append("LOWER(region) = LOWER(?)")
        params.append(region_filter)
    params.append(min(max(limit, 1), 20))

    con = get_connection(read_only=True, db_path=db_path)
    try:
        df = con.execute(
            f"""
            SELECT
                cif_id, full_name, segment, region, banking_preference, rm_name,
                trb_aed, casa_balance_aed, fd_balance_aed, total_loan_outstanding_aed,
                est_annual_revenue_aed, churn_probability, churn_risk_tier,
                trb_at_risk_aed, churn_driver_1
            FROM gold.v_customer_intelligence
            WHERE {' AND '.join(clauses)}
            ORDER BY {order_col} DESC
            LIMIT ?
            """,
            params,
        ).fetchdf()
        return _df_to_records(df)
    finally:
        con.close()
