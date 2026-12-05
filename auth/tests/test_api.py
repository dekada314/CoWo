import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from pydantic import ValidationError

from auth_service.application.contracts import RefreshTokenReuse, TokenPair
from auth_service.domain.entities.user import User
from auth_service.domain.value_objects.email import Email
from auth_service.main import app, auth_service
from auth_service.presentation.schemas import UserRegister


def test_password_policy():
    assert (
        UserRegister(email="user@example.com", password="StrongPass").password
        == "StrongPass"
    )
    for invalid in ("Short", "lowercase", "UPPERCASE"):
        with pytest.raises(ValidationError):
            UserRegister(email="user@example.com", password=invalid)


def test_login_register_refresh_and_logout():
    async def scenario():
        service = AsyncMock()
        user = User(uuid4(), Email("user@example.com"), True)
        service.register.return_value = user
        service.login.return_value = TokenPair("access", "refresh", 300)
        service.refresh.return_value = TokenPair(
            "next-access", "next-refresh", 300
        )
        service.authenticate_access.return_value = user
        app.dependency_overrides[auth_service] = lambda: service
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                registered = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "email": "user@example.com",
                        "password": "StrongPass1",
                    },
                )
                assert registered.status_code == 201
                assert registered.json()["id"] == str(user.id)
                login = await client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": "user@example.com",
                        "password": "StrongPass1",
                    },
                )
                assert login.status_code == 200
                assert login.json()["access_token"] == "access"
                assert "HttpOnly" in login.headers["set-cookie"]
                me = await client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": "Bearer access"},
                )
                assert me.status_code == 200
                assert me.json()["id"] == str(user.id)
                assert (await client.get("/api/v1/auth/me")).status_code == 401
                refresh = await client.post("/api/v1/auth/refresh")
                assert refresh.status_code == 200
                assert refresh.json()["access_token"] == "next-access"
                logout = await client.post("/api/v1/auth/logout")
                assert logout.status_code == 204
                service.logout.assert_awaited_once_with("next-refresh")
        finally:
            app.dependency_overrides.clear()

    asyncio.run(scenario())


def test_reused_refresh_clears_cookie():
    async def scenario():
        service = AsyncMock()
        service.refresh.side_effect = RefreshTokenReuse()
        app.dependency_overrides[auth_service] = lambda: service
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/api/v1/auth/refresh",
                    headers={"Cookie": "cowo_refresh=invalid"},
                )
                assert response.status_code == 401
                assert response.json()["detail"] == "refresh_token_reused"
                assert "Max-Age=0" in response.headers["set-cookie"]
        finally:
            app.dependency_overrides.clear()

    asyncio.run(scenario())


def test_jwks_route_exposes_public_key_set():
    async def scenario():
        from types import SimpleNamespace

        app.state.tokens = SimpleNamespace(
            jwks=lambda: {"keys": [{"kid": "public"}]}
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            result = await client.get("/.well-known/jwks.json")
            assert result.status_code == 200
            assert result.json() == {"keys": [{"kid": "public"}]}

    asyncio.run(scenario())
