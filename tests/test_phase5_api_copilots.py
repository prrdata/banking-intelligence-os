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
