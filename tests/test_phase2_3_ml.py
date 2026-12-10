"""Phase 2 & 3 ML Quality + CBUAE Regulatory Guardrail Tests."""

from pathlib import Path

import pytest

from banking_os.data.generator import generate_all_raw_data
from banking_os.data.warehouse import build_medallion_warehouse, get_connection
from banking_os.ml.churn_engine import train_and_score_churn
from banking_os.ml.cross_sell_engine import generate_cross_sell_offers


@pytest.fixture(scope="module")
def ml_warehouse(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, dict]:
    tmp_dir = tmp_path_factory.mktemp("banking_os_ml")
    raw_dir = tmp_dir / "raw"
    db_path = tmp_dir / "warehouse.duckdb"
    models_dir = tmp_dir / "models"

    generate_all_raw_data(n_active_customers=500, n_historical_customers=1_200, output_dir=raw_dir)
    build_medallion_warehouse(raw_dir=raw_dir, db_path=db_path)
    card = train_and_score_churn(db_path=db_path, models_dir=models_dir)
    generate_cross_sell_offers(db_path=db_path)
    return db_path, card


def test_churn_model_meets_banking_quality_thresholds(ml_warehouse: tuple[Path, dict]) -> None:
    db_path, card = ml_warehouse
    metrics = card["validation_metrics"]
    # Realistic non-leaked banking churn model performance bounds
    assert 0.75 <= metrics["roc_auc"] <= 0.96
    assert metrics["top_decile_lift"] >= 2.0

    con = get_connection(read_only=True, db_path=db_path)
    try:
        cnt, bad_probs = con.execute(
            """
            SELECT COUNT(*),
                   SUM(CASE WHEN churn_probability <= 0 OR churn_probability >= 1 THEN 1 ELSE 0 END)
            FROM gold.churn_predictions
            """
        ).fetchone()
        assert cnt == 500
        assert bad_probs == 0
    finally:
        con.close()


def test_cross_sell_enforces_cbuae_dbr_and_sharia_compliance(ml_warehouse: tuple[Path, dict]) -> None:
    db_path, _ = ml_warehouse
    con = get_connection(read_only=True, db_path=db_path)
    try:
        # Rule 1: Zero credit offers (Loans/Cards) pitched to customers breaching CBUAE DBR or with DPD > 0
        credit_violations = con.execute(
            """
            SELECT COUNT(*)
            FROM gold.cross_sell_offers o
            JOIN gold.customer_360 c ON o.cif_id = c.cif_id
            WHERE o.product_category IN ('Credit Card', 'Loan')
              AND (c.dbr_headroom_pct < 0.08 OR c.max_dpd_days > 0 OR c.aecb_score < 640)
            """
        ).fetchone()[0]
        assert credit_violations == 0

        # Rule 2: Zero Conventional product names pitched to Islamic banking customers
        sharia_violations = con.execute(
            """
            SELECT COUNT(*)
            FROM gold.cross_sell_offers o
            JOIN gold.customer_360 c ON o.cif_id = c.cif_id
            WHERE c.banking_preference = 'Islamic'
              AND (
                  o.recommended_product LIKE '%Credit Card%'
                  OR o.recommended_product LIKE '%Personal Finance Loan%'
                  OR o.recommended_product LIKE '%Prime Home Mortgage%'
                  OR o.recommended_product LIKE '%Bancassurance%'
              )
            """
        ).fetchone()[0]
        assert sharia_violations == 0

        # Rule 3: Service-recovery-first guardrail — no Loans/Cards pitched to customers with open SLA breaches
        sla_sales_violations = con.execute(
            """
            SELECT COUNT(*)
            FROM gold.cross_sell_offers o
            JOIN gold.customer_360 c ON o.cif_id = c.cif_id
            WHERE o.product_category IN ('Credit Card', 'Loan')
              AND c.open_sla_breached_complaints > 0
            """
        ).fetchone()[0]
        assert sla_sales_violations == 0
    finally:
        con.close()
