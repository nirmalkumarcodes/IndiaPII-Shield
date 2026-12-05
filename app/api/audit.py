from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.auth import require_permission
from app.audit.chain import verify_chain
from app.audit.store import AuditStore

router = APIRouter(prefix="/v1/audit", tags=["audit"])


class AuditVerifyResponse(BaseModel):
    """Zero-PII response for audit chain verification."""

    valid: bool
    total_events: int
    first_invalid_seq: int | None = None
    error: str | None = None


@router.get("/verify", response_model=AuditVerifyResponse)
def verify_audit_chain(request: Request) -> AuditVerifyResponse:
    """Verify the tamper-evident audit hash chain."""
    require_permission("audit:verify")(request)
    store: AuditStore = request.app.state.audit_store
    hmac_key: bytes = request.app.state.audit_hmac_key
    events = store.fetch_all()
    result = verify_chain(events, hmac_key)
    return AuditVerifyResponse(
        valid=result.valid,
        total_events=result.total_events,
        first_invalid_seq=result.first_invalid_seq,
        error=result.error,
    )
