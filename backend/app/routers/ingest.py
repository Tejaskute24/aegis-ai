"""Ingestion endpoints: audio, video (async job), and sensor readings."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from starlette.concurrency import run_in_threadpool

from app.deps import require_commander, require_commander_or_simulator
from app.schemas.models import AuthenticatedUser, SensorReadingIn
from app.security.limits import enforce_rate_limit
from app.security.uploads import VIDEO_EXTENSIONS, UploadValidationError, validate_upload

logger = logging.getLogger(__name__)


def _require_ingest_enabled(request: Request) -> None:
    if not request.app.state.settings.ingest_enabled:
        raise HTTPException(status_code=503, detail="Ingestion is disabled.")


router = APIRouter(
    prefix="/ingest",
    tags=["ingest"],
    dependencies=[Depends(_require_ingest_enabled)],
)

_READ_CHUNK_BYTES = 1024 * 1024  # 1 MiB


async def _read_upload_limited(file: UploadFile, max_mb: float) -> bytes:
    """Read an uploaded file in chunks and abort immediately with 413 if over cap."""
    max_bytes = int(max_mb * 1024 * 1024)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum size of {max_mb} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/audio")
async def ingest_audio(
    request: Request,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=10)
    content = await _read_upload_limited(file, request.app.state.settings.max_audio_mb)
    try:
        result = await request.app.state.audio_pipeline.process(
            original_filename=file.filename,
            content=content,
            created_by=user.id,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    if not result.get("cached"):
        orch_out = await request.app.state.orchestrator.process_event(result["event"])
        result["incident"] = orch_out["incident"]
        if orch_out["auto_plan"]:
            result["auto_plan"] = orch_out["auto_plan"]
    return {"ok": True, "data": result}


async def _run_video_job(
    app: Any,
    job_id: str,
    original_filename: str | None,
    content: bytes,
    lat: float,
    lng: float,
    user_id: str,
) -> None:
    repo = app.state.repo
    await run_in_threadpool(repo.update_job, job_id, {"status": "running"})
    try:
        vid_out = await app.state.video_pipeline.process(
            original_filename=original_filename,
            content=content,
            lat=lat,
            lng=lng,
            created_by=user_id,
        )
        orch_out = await app.state.orchestrator.process_event(vid_out["event"])
        await run_in_threadpool(
            repo.update_job,
            job_id,
            {
                "status": "done",
                "result": {
                    "event_id": vid_out["event"]["id"],
                    "incident_id": orch_out["incident"]["id"],
                    "merged_detections": vid_out["merged_detections"],
                },
            },
        )
    except Exception:
        logger.exception("Video job %s failed", job_id)
        await run_in_threadpool(
            repo.update_job,
            job_id,
            {"status": "failed", "error": "Video processing failed. Please try again."},
        )


@router.post("/video")
async def ingest_video(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    lat: float = Form(..., ge=-90.0, le=90.0),
    lng: float = Form(..., ge=-180.0, le=180.0),
    user: AuthenticatedUser = Depends(require_commander),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=10)
    content = await _read_upload_limited(file, request.app.state.settings.max_video_mb)
    # Validate early so bad uploads fail immediately with 400/413
    try:
        validate_upload(
            original_filename=file.filename,
            content=content,
            allowed_extensions=VIDEO_EXTENSIONS,
            max_mb=request.app.state.settings.max_video_mb,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    job = await run_in_threadpool(
        request.app.state.repo.create_job, kind="video_ingest", created_by=user.id
    )
    background_tasks.add_task(
        _run_video_job,
        request.app,
        str(job["id"]),
        file.filename,
        content,
        lat,
        lng,
        user.id,
    )
    return {"ok": True, "data": {"job_id": job["id"], "status": "queued"}}


@router.post("/sensor")
async def ingest_sensor(
    request: Request,
    reading: SensorReadingIn,
    user: AuthenticatedUser = Depends(require_commander_or_simulator),
) -> dict[str, Any]:
    enforce_rate_limit(request, max_per_minute=100)
    out = await run_in_threadpool(
        request.app.state.sensor_pipeline.process, reading, created_by=user.id
    )
    await request.app.state.realtime.broadcast(
        "sensor.reading",
        out["reading"],
        throttle_key=reading.sensor_id,
    )
    alert = out.get("alert")
    if alert is not None:
        orch_out = await request.app.state.orchestrator.process_event(alert)
        out["incident"] = orch_out["incident"]
    return {"ok": True, "data": out}
