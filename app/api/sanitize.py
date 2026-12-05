from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.api.auth import require_permission
from app.detection.pipeline import detect
from app.policy.engine import apply_policy
from app.policy.models import PolicyBlockedError, PolicyConfig
from app.vault.base import Vault

router = APIRouter(prefix="/v1", tags=["sanitize"])


class SanitizeRequest(BaseModel):
    """Sanitize request (tenant_id is derived from the API key, never the body)."""

    text: str
    session_id: str = "default"


class SanitizeResponse(BaseModel):
    """Zero-PII-leakage sanitize response."""

    text: str
    entity_counts: dict[str, int]
    tokens_created: int


class DetokenizeRequest(BaseModel):
    """Detokenize request (tenant_id is derived from the API key, never the body)."""

    session_id: str
    token: str


class DetokenizeResponse(BaseModel):
    """Resolved value for an authorized caller."""

    value: str | None


@router.post("/sanitize", response_model=SanitizeResponse)
def sanitize_text(
    payload: SanitizeRequest,
    request: Request,
) -> SanitizeResponse:
    """Detect and apply tenant policy to input text."""
    auth = require_permission("sanitize")(request)
    policy: PolicyConfig = request.app.state.policy
    vault: Vault = request.app.state.vault

    candidates = detect(payload.text, use_ner=False)
    session_secret = vault.get_token_hmac_key(payload.session_id, tenant_id=auth.tenant_id)
    try:
        res = apply_policy(
            payload.text,
            candidates,
            policy,
            session_id=payload.session_id,
            tenant_id=auth.tenant_id,
            session_secret=session_secret,
            vault=vault,
        )
    except PolicyBlockedError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return SanitizeResponse(
        text=res.text,
        entity_counts=res.entity_counts,
        tokens_created=res.tokens_created,
    )


@router.post("/detokenize", response_model=DetokenizeResponse)
def detokenize_token(
    payload: DetokenizeRequest,
    request: Request,
) -> DetokenizeResponse:
    """Resolve a token within the authenticated tenant's session."""
    auth = require_permission("detokenize")(request)
    vault: Vault = request.app.state.vault
    value = vault.resolve(payload.session_id, payload.token, tenant_id=auth.tenant_id)
    return DetokenizeResponse(value=value)
