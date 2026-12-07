from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.application.auth.contracts import InvalidToken
from src.core.settings import get_settings
from src.infrastructure.security.jwks import (
    InvalidAccessToken,
    JWKSVerifier,
    KeyServiceUnavailable,
)

bearer = HTTPBearer(auto_error=False)
config = get_settings().auth
verifier = JWKSVerifier(
    config.jwks_url,
    config.issuer,
    config.audience,
    config.jwks_cache_seconds,
    config.clock_skew_seconds,
)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: UUID


async def require_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer),
    ],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise InvalidToken()
    try:
        user_id = await verifier.verify(credentials.credentials)
    except InvalidAccessToken as exc:
        raise InvalidToken() from exc
    except KeyServiceUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="auth_key_service_unavailable",
        ) from exc
    return AuthenticatedUser(id=user_id)
