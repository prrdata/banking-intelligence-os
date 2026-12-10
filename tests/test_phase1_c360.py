"""Phase 1 Data Quality & UAE Banking Domain Integrity Tests.

In a real bank (and as an FDE), data quality assertions run automatically in
CI/CD and after every nightly ETL refresh (similar to dbt tests / Great
Expectations) BEFORE ML models or AI Copilots touch the data.
"""

from pathlib import Path

import pytest

from banking_os.data.generator import generate_all_raw_data
from banking_os.data.warehouse import build_medallion_warehouse, get_connection


@pytest.fixture(scope="module")
def test_warehouse(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp_dir = tmp_path_factory.mktemp("banking_os_phase1")
    raw_dir = tmp_dir / "raw"
    db_path = tmp_dir / "warehouse.duckdb"
    generate_all_raw_data(n_active_customers=400, n_historical_customers=500, output_dir=raw_dir)
    build_medallion_warehouse(raw_dir=raw_dir, db_path=db_path)
    return db_path


def test_customer_360_uniqueness_and_completeness(test_warehouse: Path) -> None:
    con = get_connection(read_only=True, db_path=test_warehouse)
    try:
        total, distinct_cifs = con.execute(
            "SELECT COUNT(*), COUNT(DISTINCT cif_id) FROM gold.customer_360"
        ).fetchone()
        assert total == 400
        assert distinct_cifs == 400

        null_rm = con.execute(
            "SELECT COUNT(*) FROM gold.customer_360 WHERE rm_id IS NULL OR rm_name IS NULL"
        ).fetchone()[0]
        assert null_rm == 0
    finally:
        con.close()


def test_trb_equals_casa_plus_fd(test_warehouse: Path) -> None:
    con = get_connection(read_only=True, db_path=test_warehouse)
    try:
        mismatches = con.execute(
            """
            SELECT COUNT(*) FROM gold.customer_360
            WHERE ABS(trb_aed - (casa_balance_aed + fd_balance_aed)) > 0.05
            """
        ).fetchone()[0]
        assert mismatches == 0
    finally:
        con.close()


def test_cbuae_dbr_formula_and_caps(test_warehouse: Path) -> None:
    con = get_connection(read_only=True, db_path=test_warehouse)
    try:
        # Verify DBR = (monthly_emi + 5% of total card limit) / monthly_income
        mismatches = con.execute(
            """
            SELECT COUNT(*) FROM gold.customer_360
            WHERE ABS(
                cbuae_dbr_pct - ROUND((total_monthly_emi_aed + 0.05 * total_card_limit_aed) / monthly_income_aed, 4)
            ) > 0.001
            """
        ).fetchone()[0]
        assert mismatches == 0

        # Verify Pensioners have 30% cap and others have 50% cap
        wrong_caps = con.execute(
            """
            SELECT COUNT(*) FROM gold.customer_360
            WHERE (employment_status = 'Pensioner' AND cbuae_dbr_cap_pct != 0.30)
               OR (employment_status != 'Pensioner' AND cbuae_dbr_cap_pct != 0.50)
            """
        ).fetchone()[0]
        assert wrong_caps == 0
    finally:
        con.close()


def test_historical_and_live_cohorts_have_zero_cif_overlap(test_warehouse: Path) -> None:
    con = get_connection(read_only=True, db_path=test_warehouse)
    try:
        overlap = con.execute(
            """
            SELECT COUNT(*)
            FROM gold.customer_360 l
            JOIN gold.historical_customer_360 h ON l.cif_id = h.cif_id
            """
        ).fetchone()[0]
        assert overlap == 0

        churn_rate = con.execute(
            "SELECT AVG(churned_next_90d) FROM gold.historical_customer_360"
        ).fetchone()[0]
        # Realistic retail banking 90-day attrition cohort rate (5% - 35%)
        assert 0.05 <= churn_rate <= 0.35
    finally:
        con.close()
