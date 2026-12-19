"""RAG protocol query endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.deps import get_current_user
from app.schemas.models import AuthenticatedUser, RagQueryIn
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/query")
async def rag_query(
    request: Request,
    body: RagQueryIn,
    _user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=20)
    out = await request.app.state.rag_service.answer(query=body.query, k=body.top_k)
    return {"ok": True, "data": out.model_dump(mode="json")}
