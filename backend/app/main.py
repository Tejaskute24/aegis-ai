"""Aegis-AI FastAPI application factory and entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.agents.orchestrator import Orchestrator
from app.agents.planner import PlannerAgent
from app.agents.verifier import VerifierAgent
from app.config import Settings, get_settings
from app.db.repo import Repository
from app.logging_config import configure_logging
from app.pipelines.audio import AudioPipeline
from app.pipelines.sensor import SensorPipeline
from app.pipelines.video import VideoPipeline
from app.routers import audit, incidents, ingest, jobs, plans, rag, resources, ws
from app.security.headers import (
    BodySizeLimitMiddleware,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
)
from app.security.limits import enforce_rate_limit
from app.services.geocode import GeocodeService
from app.services.llm import LLMService
from app.services.rag import RagService
from app.services.realtime import ConnectionManager
from app.services.whisper import WhisperService

logger = logging.getLogger(__name__)


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"ok": False, "error": {"code": code, "message": message}},
    )


def create_app(
    settings: Settings | None = None,
    use_memory_repo: bool | None = None,
) -> FastAPI:
    """Create and wire the FastAPI application."""
    configure_logging()
    cfg = settings or get_settings()
    memory_mode = use_memory_repo if use_memory_repo is not None else (cfg.app_env == "test")

    repo = Repository(cfg, use_memory=memory_mode)
    llm = LLMService(cfg, repo)
    rag_service = RagService(cfg, repo, llm)
    whisper = WhisperService(cfg)
    geocoder = GeocodeService(allow_network=not cfg.demo_mode and cfg.app_env != "test")
    realtime = ConnectionManager(sensor_min_interval_s=1.0)

    audio_pipeline = AudioPipeline(cfg, repo, whisper, llm, geocoder)
    sensor_pipeline = SensorPipeline(repo, debounce_seconds=60.0)
    video_pipeline = VideoPipeline(cfg, repo, llm)

    verifier = VerifierAgent(llm)
    planner = PlannerAgent(cfg, repo, rag_service, llm)
    orchestrator = Orchestrator(cfg, repo, verifier, planner, realtime)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if cfg.demo_mode:
            logger.warning("DEMO_MODE is ENABLED — external providers are mocked/cached.")
        # Decision C7: mark stale running jobs failed on boot
        stale_count = await run_in_threadpool(repo.mark_stale_jobs_failed)
        if stale_count:
            logger.info("Marked %d stale running job(s) as failed on startup.", stale_count)
        # Decision C10: assert embedding dimension matches DB column
        db_dim = await run_in_threadpool(repo.get_embedding_dim)
        if db_dim != cfg.embedding_dim:
            raise RuntimeError(f"EMBEDDING_DIM mismatch: config={cfg.embedding_dim}, db={db_dim}")
        yield

    is_prod = cfg.app_env == "production"
    app = FastAPI(
        title="Aegis-AI Backend",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    app.state.settings = cfg
    app.state.repo = repo
    app.state.llm = llm
    app.state.rag_service = rag_service
    app.state.whisper = whisper
    app.state.geocoder = geocoder
    app.state.realtime = realtime
    app.state.audio_pipeline = audio_pipeline
    app.state.sensor_pipeline = sensor_pipeline
    app.state.video_pipeline = video_pipeline
    app.state.verifier = verifier
    app.state.planner = planner
    app.state.orchestrator = orchestrator

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIdMiddleware)
    # Per-route streaming body caps: 1 MB default for JSON routes (A4)
    default_json_cap = 1024 * 1024
    overhead = 2 * 1024 * 1024
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=min(default_json_cap, int(cfg.max_request_body_mb * 1024 * 1024)),
        path_limits={
            "/ingest/video": int(cfg.max_video_mb * 1024 * 1024) + overhead,
            "/ingest/audio": int(cfg.max_audio_mb * 1024 * 1024) + overhead,
            "/ingest/image": int(cfg.max_image_mb * 1024 * 1024) + overhead,
        },
    )
    # Added LAST so CORSMiddleware is outermost and 413 responses carry CORS headers (Fix 8)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[cfg.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Simulator-Key"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_req: Request, exc: HTTPException) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            413: "PAYLOAD_TOO_LARGE",
            429: "RATE_LIMITED",
            502: "BAD_GATEWAY",
        }
        code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
        return _error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _req: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        msg = "; ".join(f"{e.get('loc')}: {e.get('msg')}" for e in exc.errors()[:3])
        return _error_response(422, "VALIDATION_ERROR", msg or "Invalid request payload.")

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_req: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", type(exc).__name__)
        return _error_response(500, "INTERNAL_ERROR", "An internal error occurred.")

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, Any]:
        import os

        # Exempt from rate limiting so platform health checks never fail with 429 (D3.2)
        version = os.getenv("RENDER_GIT_COMMIT") or cfg.app_version
        return {
            "ok": True,
            "data": {
                "status": "alive",
                "version": version,
                "built_at": cfg.built_at,
            },
        }

    @app.get("/metrics", tags=["ops"], response_model=None)
    async def get_metrics(request: Request) -> Response:
        from fastapi.responses import PlainTextResponse

        from app.deps import get_current_user
        from app.metrics import metrics

        if cfg.app_env in {"staging", "production"}:
            auth = request.headers.get("authorization")
            user = await run_in_threadpool(
                get_current_user, request, authorization=auth, settings=cfg, repo=repo
            )
            if user.role != "commander":
                raise HTTPException(status_code=403, detail="Commander role required.")
        return PlainTextResponse(
            metrics.render(active_ws=realtime.active_count()),
            media_type="text/plain; version=0.0.4",
        )

    @app.get("/ready", tags=["health"], response_model=None)
    async def ready(request: Request) -> dict[str, Any] | JSONResponse:
        enforce_rate_limit(request, max_per_minute=100)
        db_ok = await run_in_threadpool(repo.ping)
        if not db_ok:
            return JSONResponse(
                status_code=503,
                content={
                    "ok": False,
                    "error": {"code": "NOT_READY", "message": "Database unreachable."},
                },
            )
        return {
            "ok": True,
            "data": {
                "status": "ready",
                "demo_mode": cfg.demo_mode,
                "embedding_dim": cfg.embedding_dim,
            },
        }

    app.include_router(ingest.router)
    app.include_router(incidents.router)
    app.include_router(plans.router)
    app.include_router(resources.router)
    app.include_router(rag.router)
    app.include_router(audit.router)
    app.include_router(jobs.router)
    app.include_router(ws.router)

    return app


app = create_app()
