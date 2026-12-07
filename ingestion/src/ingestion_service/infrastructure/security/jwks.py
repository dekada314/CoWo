import asyncio
import time
from uuid import UUID

import httpx
import jwt


class InvalidAccessToken(Exception):
    pass


class KeyServiceUnavailable(Exception):
    pass


class JWKSVerifier:
    def __init__(
        self,
        url: str,
        issuer: str,
        audience: str,
        ttl: int = 300,
        leeway: int = 5,
    ):
        self.url = url
        self.issuer = issuer
        self.audience = audience
        self.ttl = ttl
        self.leeway = leeway
        self._keys = {}
        self._expires = 0.0
        self._last_fetch = 0.0
        self._lock = asyncio.Lock()

    async def _refresh(self, kid: str):
        async with self._lock:
            now = time.monotonic()
            if self._expires > now and kid in self._keys:
                return
            if self._expires > now and now - self._last_fetch < 5:
                return
            try:
                async with httpx.AsyncClient(
                    timeout=5, trust_env=False
                ) as client:
                    response = await client.get(self.url)
                    response.raise_for_status()
                    data = response.json()
                entries = data["keys"]
                if not isinstance(entries, list) or len(entries) > 20:
                    raise ValueError("invalid_jwks")
                keys = {}
                for item in entries:
                    if not isinstance(item, dict):
                        raise ValueError("invalid_jwk")
                    if (
                        item.get("kty") != "RSA"
                        or item.get("alg") != "RS256"
                        or item.get("use") != "sig"
                    ):
                        continue
                    kid_value = item.get("kid")
                    if (
                        not isinstance(kid_value, str)
                        or not kid_value
                        or len(kid_value) > 128
                    ):
                        raise ValueError("invalid_jwk")
                    if any(
                        field in item
                        for field in ("d", "p", "q", "dp", "dq", "qi")
                    ):
                        raise ValueError("private_jwk")
                    parsed = jwt.PyJWK.from_dict(item, algorithm="RS256")
                    if parsed.key.key_size < 2048:
                        raise ValueError("invalid_jwk")
                    if item["kid"] in keys:
                        raise ValueError("duplicate_jwk")
                    keys[item["kid"]] = parsed.key
                self._keys = keys
                self._last_fetch = time.monotonic()
                self._expires = self._last_fetch + self.ttl
            except (
                httpx.HTTPError,
                ValueError,
                KeyError,
                TypeError,
                jwt.PyJWTError,
            ) as exc:
                raise KeyServiceUnavailable() from exc

    async def verify(self, token: str) -> UUID:
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (
                header.get("alg") != "RS256"
                or not isinstance(kid, str)
                or not kid
                or len(kid) > 128
            ):
                raise InvalidAccessToken()
            if time.monotonic() >= self._expires or kid not in self._keys:
                await self._refresh(kid)
            key = self._keys.get(kid)
            if key is None:
                raise InvalidAccessToken()
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={
                    "require": [
                        "sub",
                        "type",
                        "jti",
                        "iat",
                        "nbf",
                        "exp",
                        "iss",
                        "aud",
                    ]
                },
            )
            if payload["type"] != "access":
                raise InvalidAccessToken()
            return UUID(payload["sub"])
        except InvalidAccessToken:
            raise
        except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
            raise InvalidAccessToken() from exc
