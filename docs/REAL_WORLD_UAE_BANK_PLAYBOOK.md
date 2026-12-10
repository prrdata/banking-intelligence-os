# Real-World UAE Bank Implementation Playbook (FDE Guide)

This guide translates **every single module** of **Banking Intelligence OS** into how you actually implement, govern, and deploy it inside a real UAE bank (e.g., FAB, Emirates NBD, ADCB, DIB, Mashreq, RAKBANK).

---

## 1. Module-by-Module Code Explanation & Real-Bank Mapping

### Phase 1: Customer 360 Medallion Data Platform (`src/banking_os/sql/`, `warehouse.py`)
- **What we wrote & why:**
  - `silver_models.sql` computes standardized entities (CBUAE DBR cap `30%` for pensioners / `50%` for salaried, exact CBUAE DBR formula `(monthly_emi + 0.05 * total_card_limit) / monthly_income`, CASA 30d/90d balance velocities, and complaint SLA breaches `>5 days`).
  - **Key FDE Pattern — Zero Train/Serve Skew:** We run the **exact same SQL template** against `bronze_live` and `bronze_hist`. In real banks, the #1 reason ML models fail in production is that Data Scientists build features in Python notebooks while IT engineers rewrite different SQL for production scoring. One shared SQL layer eliminates this.
  - `gold_models.sql` computes Relationship Value (`TRB = CASA + FD`), Estimated Profitability (FTP NII spreads + Card Interchange + FX/Remittance fees), Product Penetration, and Risk Profile.
- **How to implement in your real bank:**
  1. Replace `generator.py` with nightly incremental extracts from Core Banking (**Temenos T24 / Finacle / Flexcube**), Cards (**Way4 / VisionPLUS**), CRM (**Salesforce / MS Dynamics**), Digital Logs (**Kafka/EventHub**), and AECB Bureau feeds landing in ADLS/S3 Parquet.
  2. Move `silver_models.sql` and `gold_models.sql` directly into **dbt Core / dbt Cloud** running on **Snowflake, Databricks, or Oracle Exadata**.
  3. Convert `tests/test_phase1_c360.py` into **dbt schema tests** (`unique`, `not_null`, custom CBUAE DBR assertions) that block downstream ML scoring if core banking feeds arrive incomplete.

---

### Phase 2: Churn Intelligence (`src/banking_os/ml/churn_engine.py`)
- **What we wrote & why:**
  - **LightGBM + Exact TreeSHAP:** For structured tabular banking data, gradient-boosted trees beat deep learning on accuracy, latency, and auditability.
  - **Why not just output probability?** RMs ignore a raw score like `0.78`. Our engine produces:
    - **WHO:** Probability + Risk Tier + **AED TRB & Revenue at Risk** (prioritizes AED 5M Priority client over AED 10K dormant account).
    - **WHY:** Top 3 positive **TreeSHAP** drivers translated into plain UAE banking English (*"WPS salary missed 2 months"*, *"CASA dropped 44% in 90d"*).
    - **WHEN:** Urgency bucket (`Immediate <30d`, `Near-Term 30-60d`, `Watchlist 60-90d`).
    - **SO WHAT:** Retention playbook matched to primary driver & Islamic/Conventional preference.
  - **Model Governance Card (`churn_model_card.json`):** Automatically exports ROC-AUC, PR-AUC, Brier score (calibration), Top-Decile Lift, and Global SHAP importance — directly matching **CBUAE Model Risk Management (MRM)** documentation standards.
- **How to implement in your real bank:**
  1. Define bank-approved churn labels with Retail Finance (e.g., *account closed OR 90-day TRB drop > 75% to < AED 2,500 OR WPS salary stopped for 2 consecutive cycles*).
  2. Use strict **out-of-time validation** (train on Jan–Jun snapshots, validate on Jul–Sep, score current month) — never random-split overlapping months for the same customer.
  3. Track model runs in **MLflow** on Databricks / Azure ML, schedule weekly batch scoring into `gold.churn_predictions`, and monitor **PSI (Population Stability Index)** monthly for drift.

---

### Phase 3: Cross-Sell / Next-Best-Offer (`src/banking_os/ml/cross_sell_engine.py`)
- **What we wrote & why:**
  - **Two-Stage Architecture (Guardrails First, Propensity Second):**
    1. *Stage 1 (Hard Regulatory & UX Filters):* Enforces CBUAE DBR headroom, AECB score floors, `DPD == 0`, strict Sharia vs Conventional product mapping, and **Service-Recovery-First** (suppresses credit pitches if the customer has an open SLA-breached complaint).
    2. *Stage 2 (Expected Value Ranking):* Scores propensity × expected bank annual revenue (AED) and calculates RM Incentive credit aligned with `POL-INC-006`.
- **How to implement in your real bank:**
  1. Connect Stage 1 hard filters directly to the bank's **Credit Policy Rules Engine / Risk Decisioning API** so Credit Risk owns the DBR/AECB/employer-whitelist thresholds.
  2. Replace heuristic propensity curves in Stage 2 with historical campaign response models (LightGBM trained on prior RM call outcomes & digital click/conversion logs).
  3. Write `gold.cross_sell_offers` back into **Salesforce Financial Services Cloud / Dynamics CRM** via nightly reverse-ETL so RMs see ranked offers directly inside their CRM screen.

---

### Phase 4: Knowledge Intelligence — Hybrid RAG (`src/banking_os/rag/engine.py`)
- **What we wrote & why:**
  - **Structure-Aware Chunking:** Splits policies on `## ` clause headings while preserving metadata (`doc_id`, `category`, `effective_date`). Never slices a regulatory rule in half.
  - **Hybrid Retrieval (BM25 + Semantic Vectors + RRF):** Pure vector search misses exact UAE regulatory tokens (`DBR 50%`, `AED 10,000`, `CBUAE 29/2011`); pure keyword search misses paraphrases (*"penalty to pay off loan early"*). RRF fuses both reliably.
  - **Compliance Refusal Gate:** When no authoritative bank document clears the relevance floor, the engine refuses to answer instead of hallucinating a fee or policy.
- **How to implement in your real bank:**
  1. Connect ingestion to **SharePoint / Confluence / Documentum** via an automated pipeline that tracks `effective_date` and **archives superseded circulars** (never let an RM retrieve a 2022 policy when a 2026 circular replaced it!).
  2. Swap the in-memory index for **Azure AI Search (Hybrid + Semantic Ranker)**, **OpenSearch**, or **PostgreSQL `pgvector` + full-text `tsvector`** hosted inside the UAE cloud region (Azure UAE North / AWS `me-central-1` / GCP `me-central1`).
  3. Maintain a Golden QA Evaluation Set (`tests/test_phase4_rag.py` expanded to 100+ real compliance questions) that runs on every policy update.

---

### Phase 5: AI Copilots, Governance & FastAPI (`src/banking_os/governance/`, `agents/`, `api/`)
- **What we wrote & why:**
  - **Typed Tools over Free-Form Text-to-SQL:** Every Copilot question routes to vetted, parameterized SQL/RAG functions (`get_rm_call_list`, `diagnose_balance_decline`, `simulate_retention_action_impact`). Zero SQL injection, zero hallucinated numbers.
  - **RBAC (`UserContext`):** `RM002` gets `403 Forbidden` if requesting `RM001`'s customer.
  - **UAE PDPL PII Masking (`mask_pii_text`, `mask_customer_dict_for_llm`):** Redacts Emirates IDs, UAE phone numbers, emails, and customer names before external LLM calls.
  - **Immutable Audit Table (`gold.ai_audit_logs`):** Logs actor, role, redacted prompt, tools invoked, citations count, LLM mode, and latency for Internal Audit & CBUAE inspection.
  - **Pluggable LLM Adapter (`llm_adapter.py`):** Works offline deterministically AND switches cleanly to **Google Gemini** or **OpenAI** via `.env` with graceful fallback on API errors.
- **How to implement in your real bank:**
  1. Replace `X-User-Role` / `X-RM-ID` headers with **OAuth2 / OIDC JWT tokens** validated against **Microsoft Entra ID (Azure AD)** where `rm_id` and `role` come from signed Active Directory security groups.
  2. Point `llm_adapter.py` to a **private VPC endpoint** (Vertex AI / Azure OpenAI UAE North with zero data retention, or self-hosted Llama/Qwen on bank GPU cluster).
  3. Ship `gold.ai_audit_logs` into the bank's SIEM (**Splunk / Microsoft Sentinel**) for security & compliance monitoring.

---

### Phase 6: Enterprise Web UI (`frontend/`)
- **What we wrote & why:**
  - Clean, decoupled **React + TypeScript + Tailwind + Recharts** application with 4 views: Executive Command Center, RM Workbench + Customer 360 Drawer, Hybrid RAG Knowledge Hub, and AI Governance & MRM Center.
  - FastAPI serves the built production bundle directly at `/` for effortless single-container deployment.
- **How to implement in your real bank:**
  1. Containerize the FastAPI + built React SPA into a single slim Docker image and deploy behind the bank's internal API Gateway / WAF on **AKS / EKS / OpenShift**.
  2. Optionally embed the RM Workbench & Copilot Panel as a **Canvas / Lightning Web Component inside Salesforce CRM** so RMs never switch tabs.

---

## 2. Recommended 90-Day FDE Rollout Plan Inside a Real Bank

| Days | Milestone | Business Stakeholder | Measurable Outcome |
| :--- | :--- | :--- | :--- |
| **Days 1–30** | Connect Silver/Gold Customer 360 + Deploy Hybrid RAG Policy Search to 1 pilot branch (20 RMs) | Head of Retail + Compliance | Cut policy lookup time by 70%; validate C360 reconciliation vs Finance GL |
| **Days 31–60** | Launch LightGBM Churn + TreeSHAP Morning Call List + Service-Recovery-First NBO to pilot RMs | Regional Head + Risk MRM | Track RM call conversion, FD/Wakala retention save rate, & SLA breach closure |
| **Days 61–90** | Roll out Executive Copilot to Retail/Wealth ExCo + Bank-wide RM launch with Entra ID SSO & SIEM audit | CEO / CFO / CRO | Measurable AED TRB saved, reduced CASA outflow, higher product penetration |
