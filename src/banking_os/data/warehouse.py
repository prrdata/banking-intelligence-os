"""DuckDB Medallion Warehouse Orchestrator (Bronze -> Silver -> Gold).

Enterprise Pattern:
    - Bronze: Immutable raw snapshots loaded verbatim from Parquet extracts.
    - Silver: Business-rule conformed entities (CBUAE DBR, balance velocities,
      complaint SLAs). Executed identically on both live and historical cohorts
      to eliminate train/serve skew.
    - Gold: Executive & RM-ready marts (`gold.customer_360`,
      `gold.rm_portfolio_summary`, `gold.bank_executive_kpis`).

Real-Bank Migration Path:
    Replace DuckDB connection with Snowflake / Databricks / Oracle Exadata SQL
    connector. Zero changes needed to the Medallion SQL logic.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from banking_os.config import settings

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"

CORE_TABLES = [
    "customers",
    "accounts",
    "deposits",
    "loans",
    "cards",
    "transactions_monthly",
    "digital_activity",
    "complaints",
]


def get_connection(read_only: bool = False, db_path: Path | None = None) -> duckdb.DuckDBPyConnection:
    path = db_path or settings.warehouse_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def _load_bronze_schema(
    con: duckdb.DuckDBPyConnection,
    schema_name: str,
    parquet_dir: Path,
    tables: list[str],
) -> None:
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema_name};")
    for table in tables:
        pq_file = parquet_dir / f"{table}.parquet"
        if not pq_file.exists():
            raise FileNotFoundError(f"Missing expected bronze parquet file: {pq_file}")
        # Use DuckDB's zero-copy Parquet reader to load Bronze verbatim
        con.execute(
            f"CREATE OR REPLACE TABLE {schema_name}.{table} AS "
            f"SELECT *, CURRENT_TIMESTAMP AS _ingested_at FROM read_parquet('{pq_file.as_posix()}');"
        )


def build_medallion_warehouse(
    raw_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, int]:
    """Run full Bronze -> Silver -> Gold Medallion build and return Gold row counts."""
    raw = raw_dir or settings.raw_data_dir
    con = get_connection(read_only=False, db_path=db_path)

    try:
        # 1. BRONZE: Load live core banking tables + RM hierarchy
        _load_bronze_schema(con, "bronze_live", raw, ["rm_hierarchy", *CORE_TABLES])

        # Load historical cohort (for leakage-free Phase 2 Churn ML training)
        hist_dir = raw / "historical"
        _load_bronze_schema(con, "bronze_hist", hist_dir, [*CORE_TABLES, "churn_labels"])

        # 2. SILVER: Run identical SQL transformation on both live & historical schemas
        silver_sql_template = (SQL_DIR / "silver_models.sql").read_text(encoding="utf-8")
        con.execute(
            silver_sql_template.format(
                bronze_schema="bronze_live",
                silver_schema="silver_live",
            )
        )
        con.execute(
            silver_sql_template.format(
                bronze_schema="bronze_hist",
                silver_schema="silver_hist",
            )
        )

        # 3. GOLD: Build Customer 360 for both live & historical cohorts
        gold_c360_template = (SQL_DIR / "gold_models.sql").read_text(encoding="utf-8")
        con.execute(
            gold_c360_template.format(
                silver_schema="silver_live",
                gold_c360_table="customer_360",
            )
        )
        con.execute(
            gold_c360_template.format(
                silver_schema="silver_hist",
                gold_c360_table="historical_customer_360_base",
            )
        )

        # Attach observed forward 90-day churn label ONLY to the historical table
        con.execute(
            """
            CREATE OR REPLACE TABLE gold.historical_customer_360 AS
            SELECT
                h.*,
                l.churned_next_90d
            FROM gold.historical_customer_360_base h
            JOIN bronze_hist.churn_labels l ON h.cif_id = l.cif_id;
            """
        )

        # 4. GOLD MARTS: RM Portfolio Scorecard & Executive KPIs
        exec_sql = (SQL_DIR / "gold_executive_marts.sql").read_text(encoding="utf-8")
        con.execute(exec_sql)

        summary = {
            "gold_customer_360": con.execute("SELECT COUNT(*) FROM gold.customer_360").fetchone()[0],
            "gold_historical_customer_360": con.execute(
                "SELECT COUNT(*) FROM gold.historical_customer_360"
            ).fetchone()[0],
            "gold_rm_portfolio_summary": con.execute(
                "SELECT COUNT(*) FROM gold.rm_portfolio_summary"
            ).fetchone()[0],
            "gold_bank_executive_kpis": con.execute(
                "SELECT COUNT(*) FROM gold.bank_executive_kpis"
            ).fetchone()[0],
        }
        return summary
    finally:
        con.close()
