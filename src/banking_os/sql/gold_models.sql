-- ============================================================================
-- GOLD LAYER: Customer 360 Single Source of Truth + Executive & RM Marts
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TABLE gold.{gold_c360_table} AS
WITH base AS (
    SELECT
        sc.cif_id,
        sc.full_name,
        sc.emirates_id_masked,
        sc.email,
        sc.phone_uae,
        sc.nationality_group,
        sc.residency_status,
        sc.emirate,
        sc.age,
        sc.segment,
        sc.banking_preference,
        sc.employment_status,
        sc.monthly_income_aed,
        sc.aecb_score,
        sc.aecb_band,
        sc.tenure_months,
        sc.visa_eid_days_to_expiry,
        sc.eid_expiry_risk_flag,
        sc.rm_id,
        sc.rm_name,
        sc.branch_name,
        sc.region,

        -- Relationship Value (AED)
        sb.casa_balance_aed,
        sb.casa_balance_30d_ago_aed,
        sb.casa_balance_90d_ago_aed,
        sb.casa_delta_30d_pct,
        sb.casa_delta_90d_pct,
        sb.fd_balance_aed,
        sb.avg_fd_rate_pct,
        sb.nearest_fd_maturity_days,
        sb.fd_auto_renew_flag,
        sb.trb_aed,
        sb.wps_salary_flag,
        sb.wps_salary_missed_months,

        -- Credit & Exposure (AED)
        cr.loan_count,
        cr.total_loan_outstanding_aed,
        cr.total_monthly_emi_aed,
        cr.max_dpd_days,
        cr.has_mortgage,
        cr.has_auto_loan,
        cr.has_personal_loan,
        cr.card_count,
        cr.total_card_limit_aed,
        cr.total_card_outstanding_aed,
        cr.avg_card_utilization_pct,
        cr.card_spend_current_aed,
        cr.card_spend_90d_avg_aed,
        cr.card_spend_delta_pct,
        cr.card_revolving_flag,
        cr.card_fee_disputed_flag,
        ROUND(cr.total_loan_outstanding_aed + cr.total_card_outstanding_aed, 2) AS total_exposure_aed,

        -- CBUAE Compliance & Risk
        cr.cbuae_dbr_pct,
        sc.cbuae_dbr_cap_pct,
        ROUND(sc.cbuae_dbr_cap_pct - cr.cbuae_dbr_pct, 4) AS dbr_headroom_pct,

        -- Product Holdings & Penetration
        CASE WHEN sb.casa_account_count > 0 THEN 1 ELSE 0 END AS has_casa,
        CASE WHEN sb.fd_count > 0 THEN 1 ELSE 0 END AS has_fd,
        CASE WHEN cr.loan_count > 0 THEN 1 ELSE 0 END AS has_loan,
        CASE WHEN cr.card_count > 0 THEN 1 ELSE 0 END AS has_card,
        (
            CASE WHEN sb.casa_account_count > 0 THEN 1 ELSE 0 END
            + CASE WHEN sb.fd_count > 0 THEN 1 ELSE 0 END
            + CASE WHEN cr.loan_count > 0 THEN 1 ELSE 0 END
            + CASE WHEN cr.card_count > 0 THEN 1 ELSE 0 END
        ) AS product_count,

        -- Engagement & Friction
        eng.cur_month_inflow_aed,
        eng.cur_month_outflow_aed,
        eng.cur_month_remittance_aed,
        eng.cur_month_external_transfer_aed,
        eng.external_outflow_ratio,
        eng.remittance_outflow_ratio,
        eng.avg_3m_remittance_aed,
        eng.cur_month_txn_count,
        eng.app_logins_30d,
        eng.app_logins_90d_avg,
        eng.digital_login_delta_pct,
        eng.days_since_last_login,
        eng.session_drop_off_rate,
        eng.push_open_rate,
        eng.total_complaints_90d,
        eng.open_complaints,
        eng.open_sla_breached_complaints,
        eng.max_complaint_days_open,
        eng.min_csat_score,

        -- Profitability Model (Standard UAE Retail FTP Spreads & Fee Benchmarks)
        -- CASA NII spread: 2.8% | FD spread: 0.85% | Loan net spread: 2.3% | Revolving card yield: 14%
        ROUND(
            (sb.casa_balance_aed * 0.028)
            + (sb.fd_balance_aed * 0.0085)
            + (cr.total_loan_outstanding_aed * 0.023)
            + (CASE WHEN cr.card_revolving_flag = 1 THEN cr.total_card_outstanding_aed * 0.14 ELSE 0.0 END),
            2
        ) AS est_annual_nii_aed,
        -- Fee Income: Card interchange (1.4% annualized spend) + FX/Remittance spread (0.6% annualized)
        ROUND(
            (cr.card_spend_90d_avg_aed * 12.0 * 0.014)
            + (eng.avg_3m_remittance_aed * 12.0 * 0.006),
            2
        ) AS est_annual_fee_income_aed
    FROM {silver_schema}.silver_customers sc
    JOIN {silver_schema}.silver_balances sb ON sc.cif_id = sb.cif_id
    JOIN {silver_schema}.silver_credit cr ON sc.cif_id = cr.cif_id
    JOIN {silver_schema}.silver_engagement eng ON sc.cif_id = eng.cif_id
)
SELECT
    base.*,
    ROUND(base.est_annual_nii_aed + base.est_annual_fee_income_aed, 2) AS est_annual_revenue_aed,
    CASE
        WHEN (base.est_annual_nii_aed + base.est_annual_fee_income_aed) >= 25000 THEN 'Tier 1 - Platinum'
        WHEN (base.est_annual_nii_aed + base.est_annual_fee_income_aed) >= 8000 THEN 'Tier 2 - Gold'
        WHEN (base.est_annual_nii_aed + base.est_annual_fee_income_aed) >= 2500 THEN 'Tier 3 - Core'
        ELSE 'Tier 4 - Mass'
    END AS profitability_tier,
    CASE
        WHEN base.max_dpd_days >= 30 OR base.aecb_score < 580 OR base.cbuae_dbr_pct > base.cbuae_dbr_cap_pct THEN 'High'
        WHEN base.max_dpd_days > 0 OR base.aecb_score < 640 OR base.cbuae_dbr_pct >= 0.42 THEN 'Elevated'
        WHEN base.aecb_score < 720 THEN 'Moderate'
        ELSE 'Low'
    END AS risk_profile
FROM base;
