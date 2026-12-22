"""Commander-only paginated audit log endpoint."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from starlette.concurrency import run_in_threadpool

from app.deps import require_commander
from app.schemas.models import AuthenticatedUser
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
async def list_audit(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=30)
    rows = await run_in_threadpool(
        request.app.state.repo.list_audit_log, limit=limit, offset=offset
    )
    return {"ok": True, "data": rows}
