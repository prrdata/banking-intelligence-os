-- ============================================================================
-- SILVER LAYER: Conformed & Validated UAE Banking Entities
-- Runs identically on both live and historical bronze schemas to guarantee
-- ZERO train/serve skew between ML training and live Customer 360 scoring.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS {silver_schema};

-- 1. Silver Customers: Standardized attributes + CBUAE DBR regulatory cap
CREATE OR REPLACE TABLE {silver_schema}.silver_customers AS
SELECT
    c.cif_id,
    c.full_name,
    c.emirates_id_masked,
    c.email,
    c.phone_uae,
    c.nationality_group,
    c.residency_status,
    c.emirate,
    c.age,
    c.segment,
    c.banking_preference,
    c.employment_status,
    CAST(c.monthly_income_aed AS DOUBLE) AS monthly_income_aed,
    CAST(c.aecb_score AS INTEGER) AS aecb_score,
    CASE
        WHEN c.aecb_score >= 760 THEN 'Prime+'
        WHEN c.aecb_score >= 680 THEN 'Prime'
        WHEN c.aecb_score >= 600 THEN 'Near-Prime'
        ELSE 'Sub-Prime'
    END AS aecb_band,
    CAST(c.tenure_months AS INTEGER) AS tenure_months,
    CAST(c.visa_eid_days_to_expiry AS INTEGER) AS visa_eid_days_to_expiry,
    CASE
        WHEN c.residency_status = 'Expat Resident' AND c.visa_eid_days_to_expiry <= 45 THEN 1
        ELSE 0
    END AS eid_expiry_risk_flag,
    -- CBUAE Retail Lending Regulation: 30% DBR cap for pensioners, 50% for salaried/self-employed
    CASE
        WHEN c.employment_status = 'Pensioner' THEN 0.30
        ELSE 0.50
    END AS cbuae_dbr_cap_pct,
    c.rm_id,
    r.rm_name,
    r.branch_name,
    r.region,
    c.onboarding_date,
    c.is_active
FROM {bronze_schema}.customers c
LEFT JOIN bronze_live.rm_hierarchy r ON c.rm_id = r.rm_id;

-- 2. Silver Balances: CASA velocity + Fixed Deposit / Wakala maturity profile
CREATE OR REPLACE TABLE {silver_schema}.silver_balances AS
WITH casa AS (
    SELECT
        cif_id,
        COUNT(*) AS casa_account_count,
        SUM(current_balance_aed) AS casa_balance_aed,
        SUM(balance_30d_ago_aed) AS casa_balance_30d_ago_aed,
        SUM(balance_60d_ago_aed) AS casa_balance_60d_ago_aed,
        SUM(balance_90d_ago_aed) AS casa_balance_90d_ago_aed,
        SUM(avg_monthly_balance_aed) AS casa_avg_monthly_balance_aed,
        MAX(CAST(wps_salary_flag AS INTEGER)) AS wps_salary_flag,
        MAX(wps_salary_missed_months) AS wps_salary_missed_months
    FROM {bronze_schema}.accounts
    GROUP BY cif_id
),
fd AS (
    SELECT
        cif_id,
        COUNT(*) AS fd_count,
        SUM(principal_aed) AS fd_balance_aed,
        AVG(profit_or_interest_rate_pct) AS avg_fd_rate_pct,
        MIN(days_to_maturity) AS nearest_fd_maturity_days,
        MAX(CASE WHEN auto_renew_flag THEN 1 ELSE 0 END) AS fd_auto_renew_flag
    FROM {bronze_schema}.deposits
    WHERE is_active = TRUE
    GROUP BY cif_id
)
SELECT
    c.cif_id,
    COALESCE(ca.casa_account_count, 0) AS casa_account_count,
    ROUND(COALESCE(ca.casa_balance_aed, 0.0), 2) AS casa_balance_aed,
    ROUND(COALESCE(ca.casa_balance_30d_ago_aed, 0.0), 2) AS casa_balance_30d_ago_aed,
    ROUND(COALESCE(ca.casa_balance_90d_ago_aed, 0.0), 2) AS casa_balance_90d_ago_aed,
    ROUND(
        (COALESCE(ca.casa_balance_aed, 0.0) - COALESCE(ca.casa_balance_30d_ago_aed, 0.0))
        / NULLIF(ca.casa_balance_30d_ago_aed, 0.0),
        4
    ) AS casa_delta_30d_pct,
    ROUND(
        (COALESCE(ca.casa_balance_aed, 0.0) - COALESCE(ca.casa_balance_90d_ago_aed, 0.0))
        / NULLIF(ca.casa_balance_90d_ago_aed, 0.0),
        4
    ) AS casa_delta_90d_pct,
    COALESCE(ca.wps_salary_flag, 0) AS wps_salary_flag,
    COALESCE(ca.wps_salary_missed_months, 0) AS wps_salary_missed_months,
    COALESCE(fd.fd_count, 0) AS fd_count,
    ROUND(COALESCE(fd.fd_balance_aed, 0.0), 2) AS fd_balance_aed,
    ROUND(COALESCE(fd.avg_fd_rate_pct, 0.0), 2) AS avg_fd_rate_pct,
    COALESCE(fd.nearest_fd_maturity_days, 999) AS nearest_fd_maturity_days,
    COALESCE(fd.fd_auto_renew_flag, 0) AS fd_auto_renew_flag,
    ROUND(COALESCE(ca.casa_balance_aed, 0.0) + COALESCE(fd.fd_balance_aed, 0.0), 2) AS trb_aed
FROM {bronze_schema}.customers c
LEFT JOIN casa ca ON c.cif_id = ca.cif_id
LEFT JOIN fd ON c.cif_id = fd.cif_id;

-- 3. Silver Credit: Loans, Credit/Covered Cards & CBUAE DBR Calculation
CREATE OR REPLACE TABLE {silver_schema}.silver_credit AS
WITH ln AS (
    SELECT
        cif_id,
        COUNT(*) AS loan_count,
        SUM(outstanding_balance_aed) AS total_loan_outstanding_aed,
        SUM(monthly_emi_aed) AS total_monthly_emi_aed,
        MAX(dpd_days) AS max_dpd_days,
        MAX(CASE WHEN loan_type LIKE '%Home%' OR loan_type LIKE '%Mortgage%' THEN 1 ELSE 0 END) AS has_mortgage,
        MAX(CASE WHEN loan_type LIKE '%Auto%' THEN 1 ELSE 0 END) AS has_auto_loan,
        MAX(CASE WHEN loan_type LIKE '%Personal%' THEN 1 ELSE 0 END) AS has_personal_loan
    FROM {bronze_schema}.loans
    GROUP BY cif_id
),
crd AS (
    SELECT
        cif_id,
        COUNT(*) AS card_count,
        SUM(credit_limit_aed) AS total_card_limit_aed,
        SUM(current_outstanding_aed) AS total_card_outstanding_aed,
        AVG(utilization_pct) AS avg_card_utilization_pct,
        SUM(monthly_spend_current_aed) AS card_spend_current_aed,
        SUM(monthly_spend_90d_avg_aed) AS card_spend_90d_avg_aed,
        MAX(CASE WHEN revolving_flag THEN 1 ELSE 0 END) AS card_revolving_flag,
        MAX(CASE WHEN annual_fee_disputed_flag THEN 1 ELSE 0 END) AS card_fee_disputed_flag
    FROM {bronze_schema}.cards
    GROUP BY cif_id
)
SELECT
    c.cif_id,
    COALESCE(ln.loan_count, 0) AS loan_count,
    ROUND(COALESCE(ln.total_loan_outstanding_aed, 0.0), 2) AS total_loan_outstanding_aed,
    ROUND(COALESCE(ln.total_monthly_emi_aed, 0.0), 2) AS total_monthly_emi_aed,
    COALESCE(ln.max_dpd_days, 0) AS max_dpd_days,
    COALESCE(ln.has_mortgage, 0) AS has_mortgage,
    COALESCE(ln.has_auto_loan, 0) AS has_auto_loan,
    COALESCE(ln.has_personal_loan, 0) AS has_personal_loan,
    COALESCE(crd.card_count, 0) AS card_count,
    ROUND(COALESCE(crd.total_card_limit_aed, 0.0), 2) AS total_card_limit_aed,
    ROUND(COALESCE(crd.total_card_outstanding_aed, 0.0), 2) AS total_card_outstanding_aed,
    ROUND(COALESCE(crd.avg_card_utilization_pct, 0.0), 1) AS avg_card_utilization_pct,
    ROUND(COALESCE(crd.card_spend_current_aed, 0.0), 2) AS card_spend_current_aed,
    ROUND(COALESCE(crd.card_spend_90d_avg_aed, 0.0), 2) AS card_spend_90d_avg_aed,
    ROUND(
        (COALESCE(crd.card_spend_current_aed, 0.0) - COALESCE(crd.card_spend_90d_avg_aed, 0.0))
        / NULLIF(crd.card_spend_90d_avg_aed, 0.0),
        4
    ) AS card_spend_delta_pct,
    COALESCE(crd.card_revolving_flag, 0) AS card_revolving_flag,
    COALESCE(crd.card_fee_disputed_flag, 0) AS card_fee_disputed_flag,
    -- CBUAE DBR formula: (Monthly Loan EMIs + 5% of Total Credit Card Limits) / Monthly Income
    ROUND(
        (COALESCE(ln.total_monthly_emi_aed, 0.0) + 0.05 * COALESCE(crd.total_card_limit_aed, 0.0))
        / NULLIF(c.monthly_income_aed, 0.0),
        4
    ) AS cbuae_dbr_pct
FROM {bronze_schema}.customers c
LEFT JOIN ln ON c.cif_id = ln.cif_id
LEFT JOIN crd ON c.cif_id = crd.cif_id;

-- 4. Silver Engagement: Transactions, Digital Telemetry & CBUAE Complaint Friction
CREATE OR REPLACE TABLE {silver_schema}.silver_engagement AS
WITH tx_cur AS (
    SELECT
        cif_id,
        total_inflow_aed AS cur_month_inflow_aed,
        total_outflow_aed AS cur_month_outflow_aed,
        international_remittance_aed AS cur_month_remittance_aed,
        external_bank_transfer_out_aed AS cur_month_external_transfer_aed,
        pos_ecomm_spend_aed AS cur_month_pos_spend_aed,
        txn_count AS cur_month_txn_count,
        ROUND(external_bank_transfer_out_aed / NULLIF(total_outflow_aed, 0.0), 4) AS external_outflow_ratio,
        ROUND(international_remittance_aed / NULLIF(total_outflow_aed, 0.0), 4) AS remittance_outflow_ratio
    FROM {bronze_schema}.transactions_monthly
    WHERE month_offset = 0
),
tx_avg AS (
    SELECT
        cif_id,
        AVG(total_inflow_aed) AS avg_3m_inflow_aed,
        AVG(total_outflow_aed) AS avg_3m_outflow_aed,
        AVG(international_remittance_aed) AS avg_3m_remittance_aed
    FROM {bronze_schema}.transactions_monthly
    GROUP BY cif_id
),
cmp AS (
    SELECT
        cif_id,
        COUNT(*) AS total_complaints_90d,
        SUM(CASE WHEN NOT is_resolved THEN 1 ELSE 0 END) AS open_complaints,
        SUM(CASE WHEN sla_breached_flag AND NOT is_resolved THEN 1 ELSE 0 END) AS open_sla_breached_complaints,
        MAX(days_open) AS max_complaint_days_open,
        MIN(csat_score) AS min_csat_score
    FROM {bronze_schema}.complaints
    GROUP BY cif_id
)
SELECT
    c.cif_id,
    ROUND(COALESCE(tc.cur_month_inflow_aed, 0.0), 2) AS cur_month_inflow_aed,
    ROUND(COALESCE(tc.cur_month_outflow_aed, 0.0), 2) AS cur_month_outflow_aed,
    ROUND(COALESCE(tc.cur_month_remittance_aed, 0.0), 2) AS cur_month_remittance_aed,
    ROUND(COALESCE(tc.cur_month_external_transfer_aed, 0.0), 2) AS cur_month_external_transfer_aed,
    ROUND(COALESCE(tc.external_outflow_ratio, 0.0), 4) AS external_outflow_ratio,
    ROUND(COALESCE(tc.remittance_outflow_ratio, 0.0), 4) AS remittance_outflow_ratio,
    ROUND(COALESCE(ta.avg_3m_remittance_aed, 0.0), 2) AS avg_3m_remittance_aed,
    COALESCE(tc.cur_month_txn_count, 0) AS cur_month_txn_count,
    COALESCE(d.app_logins_30d, 0) AS app_logins_30d,
    COALESCE(d.app_logins_90d_avg, 0.0) AS app_logins_90d_avg,
    ROUND(
        (COALESCE(d.app_logins_30d, 0.0) - COALESCE(d.app_logins_90d_avg, 0.0))
        / NULLIF(d.app_logins_90d_avg, 0.0),
        4
    ) AS digital_login_delta_pct,
    COALESCE(d.days_since_last_login, 99) AS days_since_last_login,
    COALESCE(d.session_drop_off_rate, 0.0) AS session_drop_off_rate,
    COALESCE(d.push_open_rate, 0.0) AS push_open_rate,
    COALESCE(cmp.total_complaints_90d, 0) AS total_complaints_90d,
    COALESCE(cmp.open_complaints, 0) AS open_complaints,
    COALESCE(cmp.open_sla_breached_complaints, 0) AS open_sla_breached_complaints,
    COALESCE(cmp.max_complaint_days_open, 0) AS max_complaint_days_open,
    COALESCE(cmp.min_csat_score, 5) AS min_csat_score
FROM {bronze_schema}.customers c
LEFT JOIN tx_cur tc ON c.cif_id = tc.cif_id
LEFT JOIN tx_avg ta ON c.cif_id = ta.cif_id
LEFT JOIN {bronze_schema}.digital_activity d ON c.cif_id = d.cif_id
LEFT JOIN cmp ON c.cif_id = cmp.cif_id;
