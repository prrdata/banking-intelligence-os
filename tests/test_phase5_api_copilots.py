"""Phase 5 Governance, RBAC, PII Masking, Copilots & FastAPI Integration Tests."""

from fastapi.testclient import TestClient

from banking_os.api.main import app
from banking_os.governance.security import mask_pii_text

client = TestClient(app)


def test_pii_masking_redacts_uae_identifiers() -> None:
    raw = "Call 784-1988-1234567-1 on +971-50-7654321 or ahmed.falasi@bank.ae"
    masked = mask_pii_text(raw)
    assert "784-1988" not in masked
    assert "+971-50" not in masked
    assert "ahmed.falasi@bank.ae" not in masked
    assert "[REDACTED_EID]" in masked
    assert "[REDACTED_PHONE]" in masked
    assert "[REDACTED_EMAIL]" in masked


def test_health_and_executive_overview_endpoints() -> None:
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["currency"] == "AED"

    r_exec = client.get("/api/executive/overview")
    assert r_exec.status_code == 200
    body = r_exec.json()
    assert body["headline"]["total_customers"] == 2500
    assert len(body["by_segment"]) == 5
    assert len(body["balance_decline"]["root_causes"]) >= 3


def test_rbac_blocks_rm_from_viewing_another_rms_customer() -> None:
    # Fetch an RM001 customer
    rm1_wb = client.get("/api/rm/RM001/workbench").json()
    rm1_cif = rm1_wb["call_list"][0]["cif_id"]

    # RM001 can read their own customer
    ok_resp = client.get(
        f"/api/customers/{rm1_cif}",
        headers={"X-User-Role": "RM", "X-RM-ID": "RM001"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["cif_id"] == rm1_cif

    # RM002 MUST receive 403 Forbidden for RM001's customer
    denied_resp = client.get(
        f"/api/customers/{rm1_cif}",
        headers={"X-User-Role": "RM", "X-RM-ID": "RM002"},
    )
    assert denied_resp.status_code == 403


def test_rm_and_executive_copilots_and_audit_trail() -> None:
    r_rm = client.post(
        "/api/copilot/rm",
        json={"rm_id": "RM014", "prompt": "Who should I call today and what is the CBUAE DBR cap?"},
    )
    assert r_rm.status_code == 200
    rm_data = r_rm.json()
    assert "get_rm_call_list(RM014)" in rm_data["tools_called"]
    assert "search_bank_policies" in rm_data["tools_called"]
    assert len(rm_data["citations"]) >= 1

    r_exec = client.post(
        "/api/copilot/executive",
        json={"prompt": "Why are balances declining and what actions should management take?"},
    )
    assert r_exec.status_code == 200
    exec_data = r_exec.json()
    assert "diagnose_balance_decline" in exec_data["tools_called"]
    assert "simulate_retention_action_impact" in exec_data["tools_called"]
    assert "AED" in exec_data["answer"]

    # Verify audit trail recorded both interactions
    r_logs = client.get("/api/governance/audit-logs?limit=5")
    assert r_logs.status_code == 200
    logs = r_logs.json()
    assert len(logs) >= 2
    assert any(l["copilot_type"] == "RM_COPILOT" for l in logs)
    assert any(l["copilot_type"] == "EXECUTIVE_COPILOT" for l in logs)


def test_executive_copilot_answers_exact_customer_base_and_refuses_unrelated_without_dumping() -> None:
    # Exact question: total customer base -> must answer 2,500 directly, NOT dump retention sprint!
    r1 = client.post(
        "/api/copilot/executive",
        json={"prompt": "what is the total customer base"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert "2,500" in d1["answer"]
    assert "Recommended Management Action Plan" not in d1["answer"]
    assert "get_portfolio_breakdown(dim=segment)" in d1["tools_called"]

    # Segment-wise customer base returns crisp summary + structured KPI highlights + table
    r2 = client.post(
        "/api/copilot/executive",
        json={"prompt": "what is the total customer segment wise base"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert "2,500" in d2["answer"]
    assert len(d2["highlights"]) >= 2
    assert len(d2["tables"]) == 1
    row_labels = [row[0] for row in d2["tables"][0]["rows"]]
    assert "Mass Salaried" in row_labels
    assert "Priority" in row_labels
    assert "Recommended Management Action Plan" not in d2["answer"]

    # Out-of-scope question must clarify cleanly instead of dumping unrelated balance decline report
    r3 = client.post(
        "/api/copilot/executive",
        json={"prompt": "who won the football match yesterday"},
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert "couldn't match" in d3["answer"].lower()
    assert "Recommended Management Action Plan" not in d3["answer"]
