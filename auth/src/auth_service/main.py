from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

import redis.asyncio as redis
import structlog
from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from auth_service.application.contracts import (
    AuthError,
    EmailAlreadyRegistered,
    InactiveUser,
    InvalidCredentials,
    InvalidToken,
    RefreshTokenReuse,
)
from auth_service.application.service import AuthService
from auth_service.core.logging import (
    configure_logging,
    reset_log_context,
    start_log_context,
)
from auth_service.core.settings import get_settings
from auth_service.infrastructure.database.repositories.user_repository import (
    UserRepository,
)
from auth_service.infrastructure.security.passwords import PasswordManager
from auth_service.infrastructure.security.refresh_sessions import (
    RefreshSessionStore,
)
from auth_service.infrastructure.security.tokens import JWTManager
from auth_service.presentation.schemas import (
    AccessTokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)

settings = get_settings()
configure_logging("auth", settings.logging)
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_async_engine(settings.database.url, pool_pre_ping=True)
    cache = redis.Redis(
        host=settings.redis.host,
        port=settings.redis.port,
        db=settings.redis.db,
        password=settings.redis.password.get_secret_value()
        if settings.redis.password
        else None,
        ssl=settings.redis.ssl,
        decode_responses=True,
    )
    app.state.sessions = async_sessionmaker(engine, expire_on_commit=False)
    app.state.tokens = JWTManager(settings.auth)
    app.state.refresh = RefreshSessionStore(cache, settings.auth)
    app.state.passwords = PasswordManager()
    try:
        yield
    finally:
        await cache.aclose()
        await engine.dispose()


app = FastAPI(title="CoWo Auth", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = str(uuid4())
    tokens = start_log_context(trace_id=uuid4().hex, request_id=request_id)
    try:
        response = await call_next(request)
        if response.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            logger.error(
                "auth_request_failed",
                path=request.url.path,
                status_code=response.status_code,
            )
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception:
        logger.exception("auth_request_failed", path=request.url.path)
        raise
    finally:
        reset_log_context(tokens)


async def auth_service() -> AsyncIterator[AuthService]:
    async with app.state.sessions() as session:
        yield AuthService(
            UserRepository(session),
            app.state.passwords,
            app.state.tokens,
            app.state.refresh,
        )


@app.exception_handler(AuthError)
async def auth_error_handler(request: Request, exc: AuthError) -> JSONResponse:
    code = status.HTTP_401_UNAUTHORIZED
    detail = "invalid_token"
    if isinstance(exc, EmailAlreadyRegistered):
        code, detail = status.HTTP_409_CONFLICT, "email_already_registered"
    elif isinstance(exc, InactiveUser):
        code, detail = status.HTTP_403_FORBIDDEN, "user_inactive"
    elif isinstance(exc, InvalidCredentials):
        detail = "invalid_credentials"
    elif isinstance(exc, RefreshTokenReuse):
        detail = "refresh_token_reused"
    response = JSONResponse(
        status_code=code,
        content={"detail": detail},
        headers={"WWW-Authenticate": "Bearer"} if code == 401 else None,
    )
    if code == 401 and request.url.path == "/api/v1/auth/refresh":
        response.delete_cookie(
            key=settings.auth.refresh_cookie_name,
            path=settings.auth.refresh_cookie_path,
            domain=settings.auth.cookie_domain,
            secure=settings.auth.cookie_secure,
            httponly=True,
            samesite=settings.auth.cookie_samesite,
        )
    return response


def set_cookie(response: Response, value: str) -> None:
    config = settings.auth
    response.set_cookie(
        key=config.refresh_cookie_name,
        value=value,
        max_age=config.refresh_ttl_days * 86400,
        httponly=True,
        secure=config.cookie_secure,
        samesite=config.cookie_samesite,
        path=config.refresh_cookie_path,
        domain=config.cookie_domain,
    )


def user_response(user) -> UserResponse:
    return UserResponse(
        id=user.id, email=str(user.email), is_active=user.is_active
    )


@app.get("/.well-known/jwks.json")
async def jwks():
    return app.state.tokens.jwks()


@app.get("/health/live")
async def health():
    return {"status": "ok"}


@app.post(
    "/api/v1/auth/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
)
async def register(
    data: UserRegister, service: Annotated[AuthService, Depends(auth_service)]
):
    return user_response(await service.register(str(data.email), data.password))


@app.post("/api/v1/auth/login", response_model=AccessTokenResponse)
async def login(
    data: UserLogin,
    response: Response,
    service: Annotated[AuthService, Depends(auth_service)],
):
    pair = await service.login(str(data.email), data.password)
    set_cookie(response, pair.refresh_token)
    return AccessTokenResponse(
        access_token=pair.access_token, expires_in=pair.access_expires_in
    )


@app.post("/api/v1/auth/refresh", response_model=AccessTokenResponse)
async def refresh(
    request: Request,
    response: Response,
    service: Annotated[AuthService, Depends(auth_service)],
):
    cookie = request.cookies.get(settings.auth.refresh_cookie_name)
    if not cookie:
        raise InvalidToken()
    pair = await service.refresh(cookie)
    set_cookie(response, pair.refresh_token)
    return AccessTokenResponse(
        access_token=pair.access_token, expires_in=pair.access_expires_in
    )


@app.post("/api/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, service: Annotated[AuthService, Depends(auth_service)]
):
    await service.logout(request.cookies.get(settings.auth.refresh_cookie_name))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        key=settings.auth.refresh_cookie_name,
        path=settings.auth.refresh_cookie_path,
        domain=settings.auth.cookie_domain,
        secure=settings.auth.cookie_secure,
        httponly=True,
        samesite=settings.auth.cookie_samesite,
    )
    return response


@app.get("/api/v1/auth/me", response_model=UserResponse)
async def me(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer)
    ],
    service: Annotated[AuthService, Depends(auth_service)],
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise InvalidToken()
    return user_response(
        await service.authenticate_access(credentials.credentials)
    )
