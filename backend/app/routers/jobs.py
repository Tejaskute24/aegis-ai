"""Background job status endpoint (decision C4)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.deps import get_current_user
from app.schemas.models import AuthenticatedUser
from app.security.limits import enforce_rate_limit

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}")
async def get_job(
    request: Request,
    job_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=100)
    job = await run_in_threadpool(request.app.state.repo.get_job, str(job_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.get("created_by") != user.id and user.role != "commander":
        raise HTTPException(status_code=403, detail="Not authorized to view this job.")
    return {"ok": True, "data": job}
