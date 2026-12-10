"""Phase 3: Cross-Sell & Next-Best-Offer (NBO) Intelligence Engine.

Enterprise Two-Stage Architecture (Mirrors Pega CDH / Real UAE Bank NBA):
    Stage 1 — Hard Guardrails:
        - CBUAE Debt Burden Ratio (DBR) headroom enforcement (50% salaried / 30% pensioner).
        - AECB credit score & zero-delinquency (DPD == 0) filters for credit products.
        - Sharia / Conventional preference alignment (never pitch Conventional loans to Islamic CIFs).
        - Service-Recovery-First rule (suppress aggressive credit sales when open SLA complaints exist).
    Stage 2 — Propensity x Expected Value Ranking:
        - Scores propensity for 5 UAE banking product categories:
          Credit/Covered Cards, Personal/Murabaha Finance, Home Mortgage/Ijara,
          Wealth/Sukuk Investments, and Bancassurance/Takaful Insurance.
        - Ranks top 3 eligible offers per customer by Expected Annual Revenue (AED)
          and calculates RM Incentive Credit (aligned with Knowledge Base Policy POL-INC-2026).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from banking_os.data.warehouse import get_connection


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


def _evaluate_customer_offers(row: pd.Series) -> list[dict[str, Any]]:
    is_islamic = row["banking_preference"] == "Islamic"
    service_block = (
        int(row["open_sla_breached_complaints"]) > 0
        or row["churn_risk_tier"] == "Critical"
    )

    income = float(row["monthly_income_aed"])
    aecb = int(row["aecb_score"])
    dpd = int(row["max_dpd_days"])
    dbr_headroom = float(row["dbr_headroom_pct"])
    casa = float(row["casa_balance_aed"])
    trb = float(row["trb_aed"])
    seg = str(row["segment"])
    login_active = int(row["app_logins_30d"]) >= 8

    candidates: list[dict[str, Any]] = []

    # 1. CREDIT CARD / ISLAMIC COVERED CARD
    if (
        int(row["has_card"]) == 0
        and not service_block
        and aecb >= 640
        and dpd == 0
        and dbr_headroom >= 0.08
        and income >= 8_000
    ):
        tier = "Infinite" if seg == "Private" else ("Signature" if seg in ("Priority", "SME Owner") else "Platinum")
        prod_name = f"Islamic Covered Card ({tier})" if is_islamic else f"Emirates Horizon {tier} Credit Card"
        logit = (
            -0.6
            + 0.45 * (1.0 if income >= 20_000 else 0.0)
            + 0.35 * (1.0 if aecb >= 720 else 0.0)
            + 0.30 * (1.0 if login_active else 0.0)
            + 0.25 * (1.0 if int(row["wps_salary_flag"]) == 1 else 0.0)
        )
        prop = round(float(np.clip(_sigmoid(logit), 0.12, 0.84)), 4)
        est_annual_val = round(min(income * 0.30, 22_000) * 12 * 0.015 + 450.0, 2)
        rm_inc = 350.0 if tier in ("Signature", "Infinite") else 180.0
        candidates.append(
            {
                "product_category": "Credit Card",
                "recommended_product": prod_name,
                "propensity_score": prop,
                "est_product_annual_revenue_aed": est_annual_val,
                "expected_revenue_aed": round(prop * est_annual_val, 2),
                "rm_incentive_aed": rm_inc,
                "cbuae_compliance_note": f"Eligible: AECB {aecb}, DBR headroom {dbr_headroom*100:.1f}% (>=8%), {row['banking_preference']}-compliant.",
                "offer_rationale": f"No active card; AED {income:,.0f}/mo income & strong AECB ({aecb}) support {tier} tier cashback/travel proposition.",
            }
        )

    # 2. PERSONAL LOAN / MURABAHA PERSONAL FINANCE
    if (
        int(row["has_personal_loan"]) == 0
        and not service_block
        and aecb >= 660
        and dpd == 0
        and dbr_headroom >= 0.14
        and income >= 10_000
    ):
        prod_name = "Murabaha Personal Finance" if is_islamic else "Personal Finance Loan"
        logit = (
            -1.05
            + 0.50 * (1.0 if dbr_headroom >= 0.25 else 0.0)
            + 0.35 * (1.0 if int(row["wps_salary_flag"]) == 1 else 0.0)
            + 0.35 * (1.0 if float(row["avg_card_utilization_pct"]) >= 45 else 0.0)  # Debt consolidation fit!
            + 0.20 * (1.0 if seg in ("Mass Salaried", "Emerging Affluent") else -0.25)
        )
        prop = round(float(np.clip(_sigmoid(logit), 0.08, 0.78)), 4)
        est_loan_amt = min(income * 10.0, 350_000.0)
        est_annual_val = round(est_loan_amt * 0.025, 2)
        rm_inc = 600.0 if est_loan_amt >= 150_000 else 320.0
        consolidation_hint = "high card utilization suggests buyout/consolidation need" if float(row["avg_card_utilization_pct"]) >= 45 else "strong DBR capacity"
        candidates.append(
            {
                "product_category": "Loan",
                "recommended_product": prod_name,
                "propensity_score": prop,
                "est_product_annual_revenue_aed": est_annual_val,
                "expected_revenue_aed": round(prop * est_annual_val, 2),
                "rm_incentive_aed": rm_inc,
                "cbuae_compliance_note": f"CBUAE DBR Pass: {row['cbuae_dbr_pct']*100:.1f}% vs {row['cbuae_dbr_cap_pct']*100:.0f}% cap; AECB {aecb}.",
                "offer_rationale": f"Eligible up to ~AED {est_loan_amt:,.0f} ({consolidation_hint}); aligns with {row['banking_preference']} preference.",
            }
        )

    # 3. HOME MORTGAGE / IJARA HOME FINANCE
    if (
        int(row["has_mortgage"]) == 0
        and not service_block
        and seg in ("Emerging Affluent", "Priority", "Private")
        and aecb >= 700
        and dpd == 0
        and dbr_headroom >= 0.18
        and trb >= 120_000
        and int(row["tenure_months"]) >= 12
    ):
        prod_name = "Ijara Home Finance" if is_islamic else "UAE Prime Home Mortgage"
        logit = (
            -1.35
            + 0.55 * (1.0 if trb >= 300_000 else 0.0)
            + 0.45 * (1.0 if dbr_headroom >= 0.30 else 0.0)
            + 0.30 * (1.0 if seg in ("Priority", "Private") else 0.0)
        )
        prop = round(float(np.clip(_sigmoid(logit), 0.06, 0.70)), 4)
        est_mortgage = min(income * 42.0, 3_500_000.0)
        est_annual_val = round(est_mortgage * 0.014, 2)
        rm_inc = 1_800.0
        candidates.append(
            {
                "product_category": "Loan",
                "recommended_product": prod_name,
                "propensity_score": prop,
                "est_product_annual_revenue_aed": est_annual_val,
                "expected_revenue_aed": round(prop * est_annual_val, 2),
                "rm_incentive_aed": rm_inc,
                "cbuae_compliance_note": f"CBUAE LTV/DBR Pass: TRB AED {trb:,.0f} covers down-payment; DBR headroom {dbr_headroom*100:.1f}%.",
                "offer_rationale": f"{seg} client with AED {trb:,.0f} liquidity & {aecb} AECB; high anchor-product retention value.",
            }
        )

    # 4. WEALTH & INVESTMENTS (Sukuk / Managed Portfolio / Structured Notes)
    if (trb >= 150_000 or casa >= 90_000) and seg in ("Emerging Affluent", "Priority", "Private", "SME Owner"):
        prod_name = "Sharia Sukuk & Islamic Wealth Portfolio" if is_islamic else "Managed Wealth & Global Bond Portfolio"
        idle_cash_ratio = casa / max(trb, 1.0)
        logit = (
            -0.50
            + 0.65 * (1.0 if casa >= 120_000 else 0.0)
            + 0.50 * (1.0 if idle_cash_ratio >= 0.55 else 0.0)
            + 0.40 * (1.0 if seg in ("Priority", "Private") else 0.0)
            - (0.40 if service_block else 0.0)
        )
        prop = round(float(np.clip(_sigmoid(logit), 0.10, 0.85)), 4)
        investable_aum = round(casa * 0.45 + float(row["fd_balance_aed"]) * 0.20, 2)
        est_annual_val = round(investable_aum * 0.0125, 2)  # ~125 bps advisory/trailer fee
        rm_inc = 1_250.0 if investable_aum >= 250_000 else 650.0
        candidates.append(
            {
                "product_category": "Wealth & Investments",
                "recommended_product": prod_name,
                "propensity_score": prop,
                "est_product_annual_revenue_aed": est_annual_val,
                "expected_revenue_aed": round(prop * est_annual_val, 2),
                "rm_incentive_aed": rm_inc,
                "cbuae_compliance_note": "Requires SCA/CBUAE suitability risk profiling questionnaire prior to subscription.",
                "offer_rationale": f"AED {casa:,.0f} idle CASA liquidity; deploying ~AED {investable_aum:,.0f} boosts client yield & deepens stickiness.",
            }
        )

    # 5. INSURANCE (Bancassurance / Family Takaful)
    if income >= 10_000 and dpd == 0:
        prod_name = "Family Takaful & Education Savings Plan" if is_islamic else "Premier Bancassurance Protection Plan"
        has_credit_anchor = int(row["has_loan"]) == 1 or int(row["has_mortgage"]) == 1
        logit = (
            -0.75
            + 0.55 * (1.0 if has_credit_anchor else 0.0)
            + 0.35 * (1.0 if int(row["age"]) >= 32 else 0.0)
            + 0.30 * (1.0 if seg in ("Emerging Affluent", "Priority", "Private") else 0.0)
            - (0.35 if service_block else 0.0)
        )
        prop = round(float(np.clip(_sigmoid(logit), 0.10, 0.80)), 4)
        est_annual_val = round(min(income * 0.08, 5_000.0) * 1.2, 2)  # Bank bancassurance commission
        rm_inc = 480.0 if seg in ("Priority", "Private") else 260.0
        candidates.append(
            {
                "product_category": "Insurance",
                "recommended_product": prod_name,
                "propensity_score": prop,
                "est_product_annual_revenue_aed": est_annual_val,
                "expected_revenue_aed": round(prop * est_annual_val, 2),
                "rm_incentive_aed": rm_inc,
                "cbuae_compliance_note": "CBUAE Consumer Protection: mandatory 5-day cooling-off & Key Facts Statement (KFS) disclosure.",
                "offer_rationale": "Strong protection fit alongside active credit/family obligations; capital-light fee revenue.",
            }
        )

    # Sort by Expected Annual Revenue (AED) descending and keep Top 3
    candidates.sort(key=lambda x: x["expected_revenue_aed"], reverse=True)
    ranked = []
    for rank, item in enumerate(candidates[:3], start=1):
        ranked.append(
            {
                "cif_id": str(row["cif_id"]),
                "offer_rank": rank,
                "service_recovery_first_flag": bool(service_block),
                **item,
            }
        )
    return ranked


def generate_cross_sell_offers(db_path: Path | None = None) -> dict[str, Any]:
    """Run CBUAE-compliant NBO engine across all live customers and persist
    `gold.cross_sell_offers` in DuckDB.
    """
    con = get_connection(read_only=False, db_path=db_path)
    try:
        df = con.execute(
            """
            SELECT
                c.*,
                COALESCE(ch.churn_risk_tier, 'Low') AS churn_risk_tier,
                COALESCE(ch.churn_probability, 0.0) AS churn_probability
            FROM gold.customer_360 c
            LEFT JOIN gold.churn_predictions ch ON c.cif_id = ch.cif_id
            """
        ).fetchdf()

        all_offers: list[dict[str, Any]] = []
        for _, row in df.iterrows():
            all_offers.extend(_evaluate_customer_offers(row))

        offers_df = pd.DataFrame(all_offers)
        con.register("tmp_cross_sell", offers_df)
        con.execute("CREATE OR REPLACE TABLE gold.cross_sell_offers AS SELECT * FROM tmp_cross_sell;")
        con.unregister("tmp_cross_sell")

        # Also create a unified Gold Customer Intelligence view joining C360 + Churn + Top 1 NBO!
        con.execute(
            """
            CREATE OR REPLACE VIEW gold.v_customer_intelligence AS
            SELECT
                c.*,
                ch.churn_probability,
                ch.churn_risk_tier,
                ch.churn_urgency_window,
                ch.driver_1 AS churn_driver_1,
                ch.driver_2 AS churn_driver_2,
                ch.driver_3 AS churn_driver_3,
                ch.trb_at_risk_aed,
                ch.revenue_at_risk_aed,
                ch.recommended_retention_action,
                nbo.product_category AS top_nbo_category,
                nbo.recommended_product AS top_nbo_product,
                nbo.propensity_score AS top_nbo_propensity,
                nbo.expected_revenue_aed AS top_nbo_expected_revenue_aed,
                nbo.rm_incentive_aed AS top_nbo_rm_incentive_aed,
                nbo.offer_rationale AS top_nbo_rationale,
                nbo.cbuae_compliance_note AS top_nbo_compliance_note,
                COALESCE(nbo.service_recovery_first_flag, FALSE) AS service_recovery_first_flag
            FROM gold.customer_360 c
            LEFT JOIN gold.churn_predictions ch ON c.cif_id = ch.cif_id
            LEFT JOIN gold.cross_sell_offers nbo
                ON c.cif_id = nbo.cif_id AND nbo.offer_rank = 1;
            """
        )

        top1 = offers_df[offers_df["offer_rank"] == 1]
        by_cat = (
            top1.groupby("product_category")
            .agg(
                customers=("cif_id", "count"),
                expected_revenue_m_aed=("expected_revenue_aed", lambda s: round(float(s.sum()) / 1e6, 2)),
                avg_propensity=("propensity_score", lambda s: round(float(s.mean()), 3)),
            )
            .reset_index()
            .to_dict(orient="records")
        )
        return {
            "total_ranked_offers": int(len(offers_df)),
            "customers_with_offers": int(offers_df["cif_id"].nunique()),
            "top1_expected_revenue_m_aed": round(float(top1["expected_revenue_aed"].sum()) / 1e6, 2),
            "by_category": by_cat,
        }
    finally:
        con.close()
