from contextlib import asynccontextmanager
from time import perf_counter
from typing import AsyncGenerator
from uuid import uuid4

import structlog
from dishka import make_async_container
from dishka.integrations.fastapi import FastapiProvider, setup_dishka
from fastapi import APIRouter, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ingestion_service.application.auth import AuthenticationError
from ingestion_service.application.ingestion.provider import IngestionProvider
from ingestion_service.core.logging import (
    configure_logging,
    reset_log_context,
    start_log_context,
)
from ingestion_service.core.settings import get_settings
from ingestion_service.infrastructure.provider import InfrastructureProvider
from ingestion_service.infrastructure.taskiq.broker import broker
from ingestion_service.presentation.api.v1.ingestion_routes import (
    router as ingestion_router,
)

config = get_settings()
configure_logging("ingestion-api", config.logging)
logger = structlog.get_logger(__name__)
container = make_async_container(
    InfrastructureProvider(config),
    IngestionProvider(config),
    FastapiProvider(),
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    await broker.startup()
    try:
        yield
    finally:
        await broker.shutdown()
        await container.close()


app = FastAPI(
    title=f"{config.app.name} Ingestion API",
    version=config.app.version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.app.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AuthenticationError)
async def auth_error_handler(
    request: Request, exc: AuthenticationError
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": "invalid_token"},
        headers={"WWW-Authenticate": "Bearer"},
    )


@app.middleware("http")
async def request_logging(request: Request, call_next) -> Response:
    request_id = str(uuid4())
    trace_id = uuid4().hex
    context_tokens = start_log_context(trace_id=trace_id, request_id=request_id)
    started = perf_counter()
    try:
        response = await call_next(request)
        if response.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            logger.error(
                "http_request_failed",
                http_method=request.method,
                http_path=request.url.path,
                status_code=response.status_code,
                duration_ms=round((perf_counter() - started) * 1000, 2),
            )
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Trace-ID"] = trace_id
        return response
    except Exception:
        logger.exception(
            "http_request_failed",
            http_method=request.method,
            http_path=request.url.path,
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
        raise
    finally:
        reset_log_context(context_tokens)


setup_dishka(container=container, app=app)
router = APIRouter(prefix="/api/v1")
router.include_router(ingestion_router)
app.include_router(router)


@app.get("/api/v1/health/live")
async def health() -> dict[str, str]:
    return {"status": "ok"}
