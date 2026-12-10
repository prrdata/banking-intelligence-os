# Banking Intelligence OS (UAE Edition)

> **Enterprise AI Platform for UAE Retail & Wealth Banking** — built to bridge **Business Intelligence → AI Engineering → Forward Deployed Engineering (FDE)**.

[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/Warehouse-DuckDB%20Medallion-amber.svg)](https://duckdb.org/)
[![LightGBM + SHAP](https://img.shields.io/badge/ML-LightGBM%20%2B%20TreeSHAP-green.svg)](https://lightgbm.readthedocs.io/)
[![FastAPI + React](https://img.shields.io/badge/Stack-FastAPI%20%2B%20React%20%2B%20Tailwind-teal.svg)](https://fastapi.tiangolo.com/)

---

## Executive Overview

**Banking Intelligence OS** solves 5 core problems facing UAE Tier-1/Tier-2 banks:
1. **Customer Churn Prevention (Who · Why · When):** Predicts 90-day attrition probability using LightGBM, explains top 3 UAE banking drivers via exact **TreeSHAP** (WPS salary stops, CASA balance drops, maturing FDs/Wakala, CBUAE 5-day SLA complaint breaches, Expat Visa/EID expiry), assigns urgency windows (`Immediate <30d`, `Near-Term 30-60d`), and quantifies **AED TRB & Annual Revenue at Risk**.
2. **RM Productivity (`RM Copilot` + Workbench):** Replaces manual spreadsheets with an RBAC-scoped prioritized Morning Call List, interactive Customer 360 deep-dive drawer, retention playbooks, and conversational RM Copilot.
3. **Product Penetration (`Cross-Sell / NBO`):** Two-stage Next-Best-Offer engine enforcing **CBUAE DBR caps** (`50%` salaried / `30%` pensioner including `5%` of credit card limits), **AECB scores**, **Sharia vs Conventional alignment**, and **Service-Recovery-First** rules before ranking offers by Expected Annual Revenue (AED) and RM Incentive.
4. **Executive Decision Support (`Executive Copilot` + Command Center):** Diagnoses *why* CASA balances are declining by segment, region, and behavioral root cause, identifies growth segments, and simulates 30-day retention sprint ROI.
5. **Knowledge Discovery (`Hybrid RAG + Citations`):** Structure-aware Hybrid Search (**BM25 + Dense Semantic Vectors + Reciprocal Rank Fusion**) across CBUAE lending policies, complaint SOPs, retention circulars, product guides, and RM incentive rules — with **mandatory inline citations** and a **strict refusal gate** to prevent policy hallucinations.

---

## System Architecture

```mermaid
flowchart TB
    subgraph UI["Banking Intelligence OS Web UI (React + Vite + Tailwind)"]
        EX["Executive Command Center\n& Executive Copilot"]
        RM["RM Workbench, Customer 360\n& RM Copilot"]
        KB["Knowledge Search Hub\n(Citations & Clause Viewer)"]
        GOV["AI Governance & MRM\n(Model Card & Audit Trail)"]
    end

    subgraph API["Application & Governance Layer (FastAPI)"]
        RBAC["RBAC & Portfolio Scope\n(RM / Executive / Compliance)"]
        PII["UAE PDPL PII Masking\n& Immutable Audit Logger"]
        ORCH["Copilot Orchestrators\n(Typed Tool Calling + Pluggable LLM)"]
    end

    subgraph ENGINES["Deterministic Intelligence & RAG Engines"]
        CHURN["Churn Intelligence\nLightGBM + Exact TreeSHAP"]
        NBO["Cross-Sell / NBO Engine\nCBUAE DBR + Sharia + Propensity"]
        RAG["Hybrid RAG Engine\nBM25 + Semantic SVD + RRF"]
    end

    subgraph DWH["Analytical Data Warehouse (DuckDB Medallion SQL)"]
        B["Bronze: 9 Core Banking Tables\n(Live + Historical T-90d)"]
        S["Silver: Conformed Entities\n(CBUAE DBR, Velocities, SLAs)"]
        G["Gold: Business Marts\n(Customer 360, Churn, NBO, KPIs)"]
    end

    UI --> RBAC --> PII --> ORCH
    ORCH --> G
    ORCH --> RAG
    B --> S --> G
    G --> CHURN --> G
    G --> NBO --> G
```

### Core Architectural Principle: *Deterministic Math, Probabilistic Reasoning*
LLMs **never** compute AED balances, CBUAE DBR ratios, churn probabilities, or RM incentives — and **never** run ad-hoc SQL on raw banking tables. SQL and LightGBM compute all financial truth deterministically; the Copilots invoke typed, RBAC-scoped tools, mask UAE PII before any external LLM call, and cite exact policy clauses.

---

## Repository Structure

```text
banking-intelligence-os/
├── src/banking_os/
│   ├── config.py                    # Centralized Pydantic Settings & CBUAE constants
│   ├── data/
│   │   ├── generator.py             # UAE banking synthetic core banking generator (9 tables + T-90d cohort)
│   │   └── warehouse.py             # DuckDB Medallion runner (Bronze -> Silver -> Gold)
│   ├── sql/
│   │   ├── silver_models.sql        # Shared Silver SQL (zero train/serve skew)
│   │   ├── gold_models.sql          # Customer 360 (TRB, NII, Fees, DBR, Risk Profile)
│   │   └── gold_executive_marts.sql # RM Portfolio Summary & Segment x Region KPIs
│   ├── ml/
│   │   ├── churn_engine.py          # LightGBM + TreeSHAP + Urgency + CBUAE Model Card
│   │   └── cross_sell_engine.py     # Two-stage CBUAE/Sharia/SLA-compliant NBO engine
│   ├── rag/
│   │   └── engine.py                # Hybrid BM25 + Semantic SVD + RRF + Strict Citation Refusal
│   ├── governance/
│   │   └── security.py              # RBAC UserContext, UAE PDPL PII Masking, DuckDB Audit Logger
│   ├── agents/
│   │   ├── llm_adapter.py           # Pluggable LLM Adapter (Gemini / OpenAI / Deterministic Offline)
│   │   ├── tools.py                 # Typed, parameterized, RBAC-scoped SQL & RAG tools
│   │   └── copilots.py              # RM Copilot & Executive Copilot orchestrators
│   └── api/
│       └── main.py                  # FastAPI REST API + static React SPA mount
├── knowledge_base/                  # 6 UAE Banking Policies, CBUAE Circulars, SOPs & Incentives
├── frontend/                        # React + TypeScript + Tailwind + Recharts UI
├── scripts/
│   └── build_all.py                 # One-command full pipeline builder
├── tests/                           # 13 automated tests (Data Quality, ML/CBUAE, RAG, RBAC, API)
└── docs/
    └── REAL_WORLD_UAE_BANK_PLAYBOOK.md  # Step-by-step enterprise bank deployment blueprint
```

---

## Quick Start (Runs Locally in < 30 Seconds)

### 1. Install Dependencies & Build Data + ML + RAG
```bash
uv sync --extra dev --python 3.12
cp .env.example .env  # Optional: add GEMINI_API_KEY or OPENAI_API_KEY (runs offline out-of-the-box!)
.venv/bin/python scripts/build_all.py
```

### 2. Build Frontend UI & Launch Banking Intelligence OS
```bash
cd frontend && npm install && npm run build && cd ..
.venv/bin/python -m uvicorn banking_os.api.main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser (API docs available at **http://127.0.0.1:8000/docs**).

*(For frontend hot-reload development, run `npm run dev` inside `frontend/` on port `5173` while FastAPI runs on `8000`.)*

### 3. Run Automated Verification Suite
```bash
.venv/bin/python -m pytest -v
```

---

## Real-World UAE Bank Implementation Guide

See [docs/REAL_WORLD_UAE_BANK_PLAYBOOK.md](docs/REAL_WORLD_UAE_BANK_PLAYBOOK.md) for a complete Forward Deployed Engineer (FDE) guide explaining every module's code, design tradeoffs, and exact production migration path into a real UAE bank (Temenos T24/Finacle, Snowflake/Oracle Exadata, Azure OpenAI/Vertex AI UAE Region, Entra ID SSO, CBUAE MRM & UAE PDPL compliance).
