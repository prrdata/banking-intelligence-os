# On-Premises UAE Bank Architecture Blueprint: SQL Server + Qlik Sense

> **FDE Reality Check:** You do **NOT** need Snowflake, Databricks, or a 2-year public cloud migration to deploy **Banking Intelligence OS**. Your existing **Microsoft SQL Server + Qlik Sense + Active Directory** stack is already 80% of the platform—and running **on-premises** actually avoids months of CBUAE Cloud Outsourcing risk sign-offs.

---

## 1. Target On-Premises Architecture (Air-Gapped UAE Bank Perimeter)

```mermaid
flowchart TB
    subgraph AD["Bank Perimeter & Identity"]
        SSO["Active Directory / Kerberos SSO\n(Qlik Proxy + IIS/Nginx Reverse Proxy)"]
    end

    subgraph QLIK["Qlik Sense Enterprise (On-Prem)"]
        Q_EXEC["Executive Dashboard\n(Existing App + Churn/NBO QVDs)"]
        Q_RM["RM Workbench App\n(Section Access RBAC + Embedded Copilot Panel)"]
    end

    subgraph AI_VM["On-Prem AI Application Server (RHEL / Windows Server)"]
        API["FastAPI Backend\n(RBAC + PII Masking + Typed Tools)"]
        BATCH["Nightly Python ML Batch (CPU)\nLightGBM + TreeSHAP + CBUAE NBO"]
        RAG["Hybrid RAG Service\nBM25 + Local Embeddings (BGE-M3) + Qdrant"]
    end

    subgraph GPU["Internal GPU Server (Phase 2 - Optional for Pilot)"]
        VLLM["vLLM (OpenAI-Compatible Local API)\nQwen2.5-32B / Llama-3.3-70B-Instruct"]
    end

    subgraph SQL["Microsoft SQL Server (2019 / 2022 Enterprise)"]
        B["bronze.* (SSIS / Core Banking T24/Finacle EOD)"]
        S["silver.* (T-SQL Views / Stored Procs: DBR, Velocity)"]
        G["gold.* (Columnstore Marts: customer_360,\nchurn_predictions, cross_sell_offers, ai_audit_logs)"]
    end

    subgraph KB["Bank Intranet Documents"]
        SP["SharePoint On-Prem / Policy Portal\n(CBUAE Circulars, SOPs, Product Guides)"]
    end

    SSO --> QLIK
    SSO --> API
    Q_RM <-->|"Embedded Extension / Iframe"| API
    Q_EXEC <-->|"Embedded Executive Copilot"| API
    SQL -->|"05:30 AM QVD Reload"| QLIK
    B --> S --> G
    G <-->|"04:00 AM SQL Agent Job (pyodbc)"| BATCH
    API -->|"Parameterized T-SQL (Windows Auth)"| G
    API --> RAG
    SP -->|"Nightly PDF/DOCX Sync"| RAG
    API <-->|"Zero-Egress Internal HTTP"| VLLM
```

---

## 2. Exact Component Swap: Repo Code → Your SQL Server + Qlik Sense Bank

| Banking Intelligence OS Module | Local Repo Implementation | Real Bank On-Prem Equivalent | Effort to Swap |
| :--- | :--- | :--- | :--- |
| **Medallion Warehouse** | DuckDB (`silver_models.sql`, `gold_models.sql`) | **SQL Server (`bronze`, `silver`, `gold` schemas)** with Clustered Columnstore Indexes & SQL Agent nightly job | Low (T-SQL syntax tweaks only) |
| **DB Connection** | `duckdb.connect()` in `warehouse.py` & `tools.py` | **`pyodbc` + ODBC Driver 18 for SQL Server** (`Trusted_Connection=yes` Windows Auth) | ~15 lines in 1 file |
| **Churn ML + SHAP** | `churn_engine.py` (LightGBM + TreeSHAP) | **Same exact Python code** on a 16-core CPU VM (scores 500K CIFs in <60s) writing `gold.churn_predictions` via `fast_executemany` | Zero ML rewrite |
| **Cross-Sell NBO** | `cross_sell_engine.py` | **Same exact Python code** synced with Credit Risk DBR/AECB rules, writing `gold.cross_sell_offers` | Config/rules sync |
| **Analytics Dashboards** | React (`ExecutiveView`, `RMWorkbenchView`) | **Qlik Sense Enterprise** reloading `gold.*` tables into QVDs with existing **Section Access** (RM RBAC) | Zero new BI tool |
| **RM & Exec Copilots UI** | React `CopilotPanel` + `KnowledgeHubView` | **Embedded inside Qlik Sense** as a Qlik Mashup / Iframe Extension (passes AD user via Qlik Virtual Proxy header) | 1–2 days |
| **Hybrid RAG Index** | In-memory BM25 + TF-IDF/SVD (`rag/engine.py`) | **SharePoint On-Prem sync** → `pymupdf`/`python-docx` → **Qdrant (on-prem Docker/Linux) or SQL Server Full-Text + local `bge-m3` embeddings** | 3–5 days |
| **LLM Inference** | `llm_adapter.py` (Gemini / OpenAI / Offline) | **On-Prem `vLLM`** (1× NVIDIA L40S 48GB or 2× A10G) running `Qwen2.5-32B` or `Llama-3.3-70B` (supports English + Arabic!) | 2 lines in `.env` |
| **Auth & Audit** | `X-User-Role` header + DuckDB audit table | **IIS/Nginx Kerberos SSO (Active Directory)** + `gold.ai_audit_logs` in SQL Server → forwarded to **Splunk / QRadar** | 2–3 days |

---

## 3. Exact Code Changes to Connect to SQL Server (Zero Mystery)

### A. Replacing DuckDB Connection with SQL Server Windows Auth (`pyodbc`)
In `src/banking_os/data/warehouse.py`, replace `get_connection()` with:
```python
import pyodbc

def get_sqlserver_connection():
    conn_str = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        "SERVER=BANK-DWH-PROD.internal.ae;"
        "DATABASE=BankingIntelligenceOS;"
        "Trusted_Connection=yes;"
        "Encrypt=yes;"
        "TrustServerCertificate=no;"
    )
    return pyodbc.connect(conn_str)
```
*Why `Trusted_Connection=yes`?* InfoSec in UAE banks prohibits hardcoded SQL passwords in `.env` files. Run the FastAPI & batch service under a dedicated **Active Directory Managed Service Account (gMSA)** granted `db_datareader` on `gold.*` and `db_datawriter` only on `gold.churn_predictions`, `gold.cross_sell_offers`, and `gold.ai_audit_logs`.

### B. T-SQL Translation Checklist (DuckDB → SQL Server)
Our SQL files (`silver_models.sql`, `gold_models.sql`) were intentionally written in ANSI SQL so 95% runs verbatim in SQL Server. Only 3 syntax adjustments are needed:
1. `CREATE OR REPLACE TABLE gold.customer_360 AS SELECT ...` → Wrap in a Stored Procedure (`usp_build_gold_customer_360`) using `DROP TABLE IF EXISTS gold.customer_360; SELECT ... INTO gold.customer_360;` followed by `CREATE CLUSTERED COLUMNSTORE INDEX cci_c360 ON gold.customer_360;`.
2. `LIMIT 10` (in `tools.py`) → `SELECT TOP (?) ...` in T-SQL.
3. Boolean flags (`is_active = TRUE`) → `BIT` columns (`is_active = 1`).

### C. Supercharging Qlik Sense (Without Replacing It!)
1. **Nightly Batch Order (SQL Server Agent):**
   - `02:00 AM` — Core Banking EOD ETL lands in `bronze.*`
   - `03:00 AM` — `EXEC silver.usp_refresh_silver; EXEC gold.usp_refresh_c360;`
   - `03:45 AM` — Automated Data Quality Gate (`pytest` / SQL assertions verifying CBUAE DBR & zero duplicate CIFs)
   - `04:00 AM` — Python CPU Job runs `churn_engine.py` + `cross_sell_engine.py` → writes `gold.churn_predictions` & `gold.cross_sell_offers`
   - `05:30 AM` — **Qlik Sense QMC Task** reloads `gold.v_customer_intelligence` into QVDs (`Customer360_AI.qvd`)
2. **Qlik Section Access (Enforcing RM RBAC):**
   ```qlik
   SECTION ACCESS;
   LOAD
       UPPER(ACCESS) AS ACCESS,
       UPPER(USERID) AS USERID,
       RM_ID
   FROM [lib://SQL_Prod/gold.rm_security_bridge];
   SECTION APPLICATION;
   ```
   Now when RM `RM014` opens Qlik Sense, Qlik automatically filters Customer 360, Churn SHAP drivers, and Cross-Sell NBOs to **only their portfolio**.
3. **Embedding the RM Copilot & Policy Search inside Qlik Sense:**
   - Add a **Qlik Sense Sheet Object (Iframe / Custom Extension)** pointing to `https://ai-os.internal.bank.ae/copilot-embed?mode=rm`.
   - IIS/Nginx authenticates the RM silently via Windows Kerberos SSO, looks up their `RM_ID` from Active Directory / `bronze.rm_hierarchy`, and scopes every RM Copilot prompt automatically.

---

## 4. Challenging Two Poor Design Decisions You Will Hear Internally

| Poor Suggestion You'll Hear | FDE Counter-Argument |
| :--- | :--- |
| *"Let's wait 6 months for IT to procure GPUs before starting."* | **Wrong.** Customer 360, LightGBM + TreeSHAP Churn, CBUAE Cross-Sell NBO, Qlik Sense QVD integration, and Hybrid RAG Policy Search run **100% on existing CPU VMs**. Launch Phase 1 on CPU in 30 days, prove AED retention ROI, and use that ROI to fast-track the single L40S GPU server for `vLLM` in Month 2. |
| *"Let's let the LLM connect directly to SQL Server and generate T-SQL."* | **Dangerous in a bank.** Text-to-SQL on raw SQL Server schemas leaks data across RM portfolios, joins tables wrongly (double-counting multi-account CIFs), and risks heavy table locks on production DWH. Always keep **typed, parameterized Stored Procedures / Tools** with `WITH (NOLOCK)` or snapshot isolation on read-only Gold marts. |

---

## 5. Phased 90-Day Rollout Inside Your Bank

1. **Weeks 1–3 (Zero-GPU Quick Win):** Deploy `silver`/`gold` T-SQL Stored Procedures on a Dev/UAT SQL Server database + run `churn_engine.py` (LightGBM + SHAP) on a CPU VM → load `gold.churn_predictions` & `gold.cross_sell_offers` into your existing **Qlik Sense RM App**.
2. **Weeks 4–6 (Knowledge RAG & RM Pilot):** Index 20–30 real bank PDFs (CBUAE circulars, credit card guides, complaint SOPs, RM incentives) into on-prem Hybrid RAG + embed the **Citation Search & Deterministic RM Copilot** inside Qlik Sense for 1 pilot branch (15–20 RMs).
3. **Weeks 7–12 (Local GPU `vLLM` + Executive Copilot):** Provision 1 internal GPU server (NVIDIA L40S 48GB) running `vLLM` (`Qwen2.5-32B` for English+Arabic), switch `LLM_PROVIDER` in `.env` to your internal `vLLM` endpoint, connect `gold.ai_audit_logs` to bank SIEM, and launch **Executive Copilot** to Retail/Wealth leadership.
