-- ============================================================================
-- GOLD EXECUTIVE & RM MARTS (Built on top of gold.customer_360)
-- ============================================================================

-- 1. RM Portfolio Scorecard (Powers RM Workbench & Regional Reviews)
CREATE OR REPLACE TABLE gold.rm_portfolio_summary AS
SELECT
    r.rm_id,
    r.rm_name,
    r.branch_name,
    r.region,
    r.segment_focus,
    r.monthly_revenue_target_aed,
    r.monthly_cross_sell_target,
    r.tenure_years,
    COUNT(c.cif_id) AS active_customers,
    ROUND(SUM(c.trb_aed), 2) AS total_trb_aed,
    ROUND(SUM(c.casa_balance_aed), 2) AS total_casa_aed,
    ROUND(SUM(c.casa_balance_90d_ago_aed), 2) AS total_casa_90d_ago_aed,
    ROUND(SUM(c.casa_balance_aed - c.casa_balance_90d_ago_aed), 2) AS casa_net_change_90d_aed,
    ROUND(
        (SUM(c.casa_balance_aed) - SUM(c.casa_balance_90d_ago_aed))
        / NULLIF(SUM(c.casa_balance_90d_ago_aed), 0.0),
        4
    ) AS casa_growth_90d_pct,
    ROUND(SUM(c.fd_balance_aed), 2) AS total_fd_aed,
    ROUND(SUM(c.total_loan_outstanding_aed), 2) AS total_loans_aed,
    ROUND(SUM(c.est_annual_revenue_aed), 2) AS annualized_portfolio_revenue_aed,
    ROUND(AVG(c.product_count), 2) AS avg_products_per_customer,
    SUM(CASE WHEN c.open_sla_breached_complaints > 0 THEN 1 ELSE 0 END) AS customers_with_sla_breach,
    SUM(CASE WHEN c.wps_salary_missed_months >= 1 THEN 1 ELSE 0 END) AS customers_with_wps_stop,
    SUM(CASE WHEN c.nearest_fd_maturity_days <= 45 THEN 1 ELSE 0 END) AS fds_maturing_45d
FROM bronze_live.rm_hierarchy r
LEFT JOIN gold.customer_360 c ON r.rm_id = c.rm_id
GROUP BY
    r.rm_id, r.rm_name, r.branch_name, r.region, r.segment_focus,
    r.monthly_revenue_target_aed, r.monthly_cross_sell_target, r.tenure_years
ORDER BY total_trb_aed DESC;

-- 2. Bank Executive KPIs by Segment & Region (Powers Executive Dashboard & Copilot)
CREATE OR REPLACE TABLE gold.bank_executive_kpis AS
SELECT
    segment,
    region,
    COUNT(*) AS customer_count,
    ROUND(SUM(trb_aed), 2) AS total_trb_aed,
    ROUND(SUM(casa_balance_aed), 2) AS total_casa_aed,
    ROUND(SUM(casa_balance_90d_ago_aed), 2) AS total_casa_90d_ago_aed,
    ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed), 2) AS casa_net_change_90d_aed,
    ROUND(
        (SUM(casa_balance_aed) - SUM(casa_balance_90d_ago_aed))
        / NULLIF(SUM(casa_balance_90d_ago_aed), 0.0),
        4
    ) AS casa_growth_90d_pct,
    ROUND(SUM(fd_balance_aed), 2) AS total_fd_aed,
    ROUND(SUM(total_loan_outstanding_aed), 2) AS total_loans_aed,
    ROUND(SUM(est_annual_revenue_aed), 2) AS est_annual_revenue_aed,
    ROUND(AVG(product_count), 2) AS avg_product_penetration,
    ROUND(AVG(cbuae_dbr_pct) * 100.0, 1) AS avg_dbr_pct,
    SUM(CASE WHEN wps_salary_missed_months >= 1 THEN 1 ELSE 0 END) AS wps_stop_customers,
    SUM(CASE WHEN open_sla_breached_complaints > 0 THEN 1 ELSE 0 END) AS sla_breach_customers,
    SUM(CASE WHEN nearest_fd_maturity_days <= 45 AND fd_auto_renew_flag = 0 THEN 1 ELSE 0 END) AS unrenewed_fd_maturing_45d,
    ROUND(SUM(cur_month_external_transfer_aed), 2) AS monthly_external_outflow_aed
FROM gold.customer_360
GROUP BY segment, region
ORDER BY total_trb_aed DESC;
