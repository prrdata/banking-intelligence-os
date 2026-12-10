"""Governance, RBAC, UAE PDPL PII Masking & Immutable AI Audit Trail.

Real-World UAE Bank Alignment:
    - UAE Federal Decree-Law No. 45 of 2021 (PDPL) & CBUAE Cloud Outsourcing:
      Customer identifiers (Emirates ID, phone, email, raw names) MUST be masked
      before leaving the bank perimeter to an external cloud LLM.
    - Role-Based Access Control (RBAC): RMs can only query their assigned CIFs;
      Executives view bank-wide aggregates; Compliance audits all AI interactions.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from banking_os.config import settings
from banking_os.data.warehouse import get_connection

RoleType = Literal["RM", "EXECUTIVE", "COMPLIANCE"]

EID_PATTERN = re.compile(r"\b784-\d{4}-\d{7}-\d\b")
PHONE_PATTERN = re.compile(r"\+971-\d{2}-\d{7}\b")
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")


@dataclass
class UserContext:
    role: RoleType
    actor_id: str  # e.g. "RM001", "EXEC_CRO", "COMP_OFFICER"
    rm_id: str | None = None


def mask_pii_text(text: str) -> str:
    """Redact Emirates IDs, UAE phone numbers, and emails before external LLM calls or audit logs."""
    if not settings.enable_pii_masking:
        return text
    masked = EID_PATTERN.sub("[REDACTED_EID]", text)
    masked = PHONE_PATTERN.sub("[REDACTED_PHONE]", masked)
    masked = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", masked)
    return masked


def mask_customer_dict_for_llm(record: dict) -> dict:
    """Strip direct PII columns before serializing customer context to an external LLM."""
    pii_keys = {"full_name", "emirates_id_masked", "email", "phone_uae"}
    cleaned = {}
    for k, v in record.items():
        if k in pii_keys:
            cleaned[k] = f"[MASKED_{k.upper()}]"
        else:
            cleaned[k] = v
    return cleaned


def ensure_audit_table(db_path: Path | None = None) -> None:
    con = get_connection(read_only=False, db_path=db_path)
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS gold;")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS gold.ai_audit_logs (
                timestamp_utc VARCHAR,
                role VARCHAR,
                actor_id VARCHAR,
                copilot_type VARCHAR,
                prompt_redacted VARCHAR,
                tools_called VARCHAR,
                citations_count INTEGER,
                llm_mode VARCHAR,
                latency_ms DOUBLE
            );
            """
        )
    finally:
        con.close()


def log_ai_audit(
    user: UserContext,
    copilot_type: str,
    prompt: str,
    tools_called: list[str],
    citations_count: int,
    llm_mode: str,
    latency_ms: float,
    db_path: Path | None = None,
) -> None:
    if not settings.enable_audit_log:
        return
    ensure_audit_table(db_path=db_path)
    con = get_connection(read_only=False, db_path=db_path)
    try:
        con.execute(
            """
            INSERT INTO gold.ai_audit_logs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                datetime.now(timezone.utc).isoformat(),
                user.role,
                user.actor_id,
                copilot_type,
                mask_pii_text(prompt)[:500],
                json.dumps(tools_called),
                int(citations_count),
                llm_mode,
                round(float(latency_ms), 1),
            ],
        )
    finally:
        con.close()
