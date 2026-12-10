"""CLI runner for Phase 1: UAE Banking Synthetic Data + Customer 360 Medallion Warehouse."""

from banking_os.data.generator import generate_all_raw_data
from banking_os.data.warehouse import build_medallion_warehouse, get_connection


def main() -> None:
    print("Step 1/2: Generating UAE Banking synthetic core banking extracts (Parquet)...")
    raw_counts = generate_all_raw_data()
    for name, cnt in raw_counts.items():
        if not name.startswith("historical_"):
            print(f"  [live] {name:<24s}: {cnt:,} rows")
    print(f"  [hist] historical cohort      : {raw_counts['historical_customers']:,} customers")

    print("\nStep 2/2: Building DuckDB Medallion Warehouse (Bronze -> Silver -> Gold)...")
    gold_counts = build_medallion_warehouse()
    for tbl, cnt in gold_counts.items():
        print(f"  [gold] {tbl:<30s}: {cnt:,} rows")

    con = get_connection(read_only=True)
    try:
        print("\n=== Emirates Horizon Bank (UAE Demo) — Executive Portfolio Snapshot ===")
        kpis = con.execute(
            """
            SELECT
                COUNT(*) AS customers,
                ROUND(SUM(trb_aed) / 1e6, 2) AS total_trb_m_aed,
                ROUND(SUM(casa_balance_aed) / 1e6, 2) AS total_casa_m_aed,
                ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed) / 1e6, 2) AS casa_90d_delta_m_aed,
                ROUND(SUM(fd_balance_aed) / 1e6, 2) AS total_fd_m_aed,
                ROUND(SUM(total_loan_outstanding_aed) / 1e6, 2) AS total_loans_m_aed,
                ROUND(SUM(est_annual_revenue_aed) / 1e6, 2) AS annual_rev_m_aed,
                ROUND(AVG(product_count), 2) AS avg_products,
                ROUND(AVG(cbuae_dbr_pct) * 100, 1) AS avg_dbr_pct
            FROM gold.customer_360
            """
        ).fetchdf()
        print(kpis.to_string(index=False))

        print("\n=== Segment Breakdown (AED Millions) ===")
        seg_df = con.execute(
            """
            SELECT
                segment,
                COUNT(*) AS cifs,
                ROUND(SUM(trb_aed) / 1e6, 2) AS trb_m,
                ROUND(SUM(casa_balance_aed - casa_balance_90d_ago_aed) / 1e6, 2) AS casa_90d_chg_m,
                ROUND(AVG(product_count), 2) AS avg_prods,
                SUM(CASE WHEN wps_salary_missed_months >= 1 THEN 1 ELSE 0 END) AS wps_stops,
                SUM(CASE WHEN open_sla_breached_complaints > 0 THEN 1 ELSE 0 END) AS sla_breaches
            FROM gold.customer_360
            GROUP BY segment
            ORDER BY trb_m DESC
            """
        ).fetchdf()
        print(seg_df.to_string(index=False))

        hist_rate = con.execute(
            "SELECT ROUND(AVG(churned_next_90d) * 100, 2) FROM gold.historical_customer_360"
        ).fetchone()[0]
        print(f"\nHistorical Cohort Observed 90-Day Churn Rate: {hist_rate}% (ready for Phase 2 ML)")
    finally:
        con.close()


if __name__ == "__main__":
    main()
