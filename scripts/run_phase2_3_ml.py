"""CLI runner for Phase 2 (Churn Intelligence) & Phase 3 (Cross-Sell NBO)."""

from banking_os.data.warehouse import get_connection
from banking_os.ml.churn_engine import train_and_score_churn
from banking_os.ml.cross_sell_engine import generate_cross_sell_offers


def main() -> None:
    print("Phase 2: Training LightGBM Churn Model & Computing Exact TreeSHAP Drivers...")
    card = train_and_score_churn()
    m = card["validation_metrics"]
    p = card["portfolio_risk_summary"]
    print(f"  Validation ROC-AUC       : {m['roc_auc']:.4f}")
    print(f"  Validation PR-AUC        : {m['pr_auc']:.4f}")
    print(f"  Brier Score              : {m['brier_score']:.4f}")
    print(f"  Top-Decile Lift          : {m['top_decile_lift']}x (Top 20% captures {m['top_20pct_churn_capture']*100:.1f}% of churn)")
    print(f"  Live Critical / High CIFs: {p['critical_count']} Critical | {p['high_count']} High")
    print(f"  Total TRB at Risk        : AED {p['total_trb_at_risk_m_aed']:.2f}M")
    print(f"  Annual Revenue at Risk   : AED {p['total_revenue_at_risk_m_aed']:.2f}M")

    print("\n  Top 5 Global SHAP Churn Drivers:")
    for drv in card["top_global_shap_drivers"][:5]:
        print(f"    - {drv['feature']:<30s}: mean |SHAP| = {drv['mean_abs_shap']:.4f}")

    print("\nPhase 3: Running CBUAE-Compliant Cross-Sell / NBO Engine...")
    nbo = generate_cross_sell_offers()
    print(f"  Total Ranked Offers      : {nbo['total_ranked_offers']:,} across {nbo['customers_with_offers']:,} customers")
    print(f"  Top-1 Expected Revenue   : AED {nbo['top1_expected_revenue_m_aed']:.2f}M/yr")
    for row in nbo["by_category"]:
        print(
            f"    - {row['product_category']:<22s}: {row['customers']:4d} CIFs | "
            f"Exp Rev AED {row['expected_revenue_m_aed']:.2f}M | Avg Propensity {row['avg_propensity']*100:.1f}%"
        )

    con = get_connection(read_only=True)
    try:
        print("\n=== Sample Top 5 Immediate-Risk High-Value Customers (RM Morning Call Queue) ===")
        sample = con.execute(
            """
            SELECT
                cif_id, full_name, segment, rm_name,
                ROUND(trb_aed / 1e3, 1) AS trb_k_aed,
                ROUND(churn_probability * 100, 1) AS churn_pct,
                churn_urgency_window AS urgency,
                churn_driver_1 AS primary_why
            FROM gold.v_customer_intelligence
            ORDER BY trb_at_risk_aed DESC
            LIMIT 5
            """
        ).fetchdf()
        print(sample.to_string(index=False))
    finally:
        con.close()


if __name__ == "__main__":
    main()
