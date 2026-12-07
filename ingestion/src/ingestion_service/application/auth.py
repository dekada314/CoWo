from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from ingestion_service.core.settings import get_settings
from ingestion_service.infrastructure.security.jwks import (
    InvalidAccessToken,
    JWKSVerifier,
    KeyServiceUnavailable,
)


class AuthenticationError(Exception):
    pass


class AuthenticatedUser(BaseModel):
    id: UUID


bearer = HTTPBearer(auto_error=False)
_config = get_settings().auth
_verifier = JWKSVerifier(
    _config.jwks_url,
    _config.issuer,
    _config.audience,
    _config.jwks_cache_seconds,
    _config.clock_skew_seconds,
)


async def require_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer),
    ],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError()
    try:
        return AuthenticatedUser(
            id=await _verifier.verify(credentials.credentials)
        )
    except InvalidAccessToken as exc:
        raise AuthenticationError() from exc
    except KeyServiceUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="auth_key_service_unavailable",
        ) from exc
