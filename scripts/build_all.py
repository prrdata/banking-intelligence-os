"""One-command end-to-end pipeline builder (Phases 1 -> 2 -> 3 -> 4 verification).

Usage:
    python scripts/build_all.py
"""

from banking_os.data.generator import generate_all_raw_data
from banking_os.data.warehouse import build_medallion_warehouse
from banking_os.ml.churn_engine import train_and_score_churn
from banking_os.ml.cross_sell_engine import generate_cross_sell_offers
from banking_os.rag.engine import HybridKnowledgeEngine


def main() -> None:
    print("[1/4] Generating UAE Banking core banking extracts...")
    generate_all_raw_data()

    print("[2/4] Building DuckDB Medallion Warehouse (Bronze -> Silver -> Gold Customer 360)...")
    gold = build_medallion_warehouse()
    print(f"      Customer 360: {gold['gold_customer_360']:,} live CIFs | {gold['gold_historical_customer_360']:,} historical CIFs")

    print("[3/4] Training LightGBM + TreeSHAP Churn Intelligence & CBUAE Cross-Sell NBO...")
    card = train_and_score_churn()
    nbo = generate_cross_sell_offers()
    print(
        f"      Churn ROC-AUC: {card['validation_metrics']['roc_auc']} | "
        f"Top-Decile Lift: {card['validation_metrics']['top_decile_lift']}x | "
        f"TRB at Risk: AED {card['portfolio_risk_summary']['total_trb_at_risk_m_aed']}M"
    )
    print(
        f"      NBO Offers: {nbo['total_ranked_offers']:,} | "
        f"Top-1 Expected Revenue: AED {nbo['top1_expected_revenue_m_aed']}M/yr"
    )

    print("[4/4] Verifying Hybrid RAG Knowledge Base index...")
    rag = HybridKnowledgeEngine()
    print(f"      Indexed {len(rag.list_documents())} UAE policy documents ({len(rag.chunks)} clauses)")
    print("\nBuild complete! Launch server with:")
    print("  uvicorn banking_os.api.main:app --host 127.0.0.1 --port 8000")


if __name__ == "__main__":
    main()
