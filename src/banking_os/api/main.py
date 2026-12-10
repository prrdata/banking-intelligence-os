"""FastAPI Enterprise Backend for Banking Intelligence OS (UAE Edition).

Provides RBAC-scoped Customer 360, Churn Intelligence, Cross-Sell NBO,
Hybrid RAG Knowledge Search, RM Copilot, Executive Copilot, and Governance
Audit endpoints.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from banking_os.agents.copilots import run_executive_copilot, run_rm_copilot
from banking_os.agents.llm_adapter import llm_adapter
from banking_os.agents.tools import (
    diagnose_balance_decline,
    get_customer_360_profile,
    get_executive_overview,
    get_rm_call_list,
    get_rm_cross_sell_opportunities,
    get_rm_portfolio_overview,
    list_all_rms,
    search_customers,
    simulate_retention_action_impact,
)
from banking_os.config import PROJECT_ROOT, settings
from banking_os.data.warehouse import get_connection
from banking_os.governance.security import RoleType, UserContext, ensure_audit_table
from banking_os.rag.engine import get_knowledge_engine

app = FastAPI(
    title="Banking Intelligence OS API (UAE Edition)",
    version="0.1.0",
    description="Enterprise AI Platform for UAE Banking: Customer 360, Churn, Cross-Sell, Hybrid RAG, RM & Executive Copilots.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RMCopilotRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=2000)
    rm_id: str = Field(default="RM001")


class ExecutiveCopilotRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=2000)
    actor_id: str = Field(default="EXEC_CRO")


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=8)
    category: str | None = None


def _build_user_context(x_user_role: str, x_rm_id: str | None) -> UserContext:
    role_upper = x_user_role.upper()
    if role_upper not in ("RM", "EXECUTIVE", "COMPLIANCE"):
        raise HTTPException(status_code=400, detail=f"Invalid X-User-Role: {x_user_role}")
    role: RoleType = role_upper  # type: ignore[assignment]
    actor = x_rm_id if role == "RM" and x_rm_id else f"{role}_USER"
    return UserContext(role=role, actor_id=actor, rm_id=x_rm_id if role == "RM" else None)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "bank_name": settings.bank_name,
        "currency": settings.currency,
        "llm_mode": llm_adapter.active_mode(),
        "pii_masking_enabled": settings.enable_pii_masking,
        "audit_logging_enabled": settings.enable_audit_log,
    }


@app.get("/api/rms")
def get_rms() -> list[dict[str, Any]]:
    return list_all_rms()


@app.get("/api/executive/overview")
def executive_overview() -> dict[str, Any]:
    overview = get_executive_overview()
    overview["balance_decline"] = diagnose_balance_decline()
    overview["retention_simulation"] = simulate_retention_action_impact(35.0)
    return overview


@app.get("/api/rm/{rm_id}/workbench")
def rm_workbench(rm_id: str) -> dict[str, Any]:
    try:
        portfolio = get_rm_portfolio_overview(rm_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "portfolio": portfolio,
        "call_list": get_rm_call_list(rm_id, limit=12),
        "cross_sell_opportunities": get_rm_cross_sell_opportunities(rm_id, limit=10),
    }


@app.get("/api/customers")
def list_customers(
    query: str = Query(default=""),
    segment: str | None = Query(default=None),
    risk_tier: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    x_user_role: str = Header(default="EXECUTIVE"),
    x_rm_id: str | None = Header(default=None),
) -> list[dict[str, Any]]:
    user = _build_user_context(x_user_role, x_rm_id)
    return search_customers(user=user, query=query, segment=segment, risk_tier=risk_tier, limit=limit)


@app.get("/api/customers/{cif_id}")
def customer_360(
    cif_id: str,
    x_user_role: str = Header(default="EXECUTIVE"),
    x_rm_id: str | None = Header(default=None),
) -> dict[str, Any]:
    user = _build_user_context(x_user_role, x_rm_id)
    try:
        return get_customer_360_profile(cif_id=cif_id, user=user)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/knowledge/documents")
def knowledge_documents() -> list[dict[str, Any]]:
    return get_knowledge_engine().list_documents()


@app.post("/api/knowledge/search")
def knowledge_search(req: KnowledgeSearchRequest) -> dict[str, Any]:
    return get_knowledge_engine().answer_with_citations(
        query=req.query,
        top_k=req.top_k,
        category=req.category,
    )


@app.post("/api/copilot/rm")
def rm_copilot(req: RMCopilotRequest) -> dict[str, Any]:
    try:
        return run_rm_copilot(prompt=req.prompt, rm_id=req.rm_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/copilot/executive")
def executive_copilot(req: ExecutiveCopilotRequest) -> dict[str, Any]:
    return run_executive_copilot(prompt=req.prompt, actor_id=req.actor_id)


@app.get("/api/governance/audit-logs")
def get_audit_logs(limit: int = Query(default=30, ge=1, le=200)) -> list[dict[str, Any]]:
    ensure_audit_table()
    con = get_connection(read_only=True)
    try:
        df = con.execute(
            """
            SELECT timestamp_utc, role, actor_id, copilot_type, prompt_redacted,
                   tools_called, citations_count, llm_mode, latency_ms
            FROM gold.ai_audit_logs
            ORDER BY timestamp_utc DESC
            LIMIT ?
            """,
            [limit],
        ).fetchdf()
        return df.to_dict(orient="records")
    finally:
        con.close()


# Serve production React build when present (enables single-command deployment)
_FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")

