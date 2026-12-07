import asyncio
import base64
from unittest.mock import AsyncMock
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from auth_service.application.contracts import InvalidToken, RefreshTokenReuse
from auth_service.application.service import AuthService
from auth_service.core.settings import AuthSettings
from auth_service.domain.entities.user import User
from auth_service.domain.value_objects.email import Email
from auth_service.infrastructure.security.passwords import PasswordManager
from auth_service.infrastructure.security.refresh_sessions import RotationResult
from auth_service.infrastructure.security.tokens import JWTManager


def test_jwks_contains_only_public_key_and_verifies_access():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    manager = JWTManager(
        AuthSettings(
            _env_file=None,
            private_key_base64=base64.b64encode(pem).decode(),
            key_id="test-key",
        )
    )
    user_id = uuid4()
    access = manager.create_access(user_id, "session")
    public = manager.jwks()["keys"][0]
    assert public["kid"] == "test-key"
    assert public["alg"] == "RS256"
    assert "d" not in public and "p" not in public and "q" not in public
    key = jwt.PyJWK.from_dict(public).key
    claims = jwt.decode(
        access, key, algorithms=["RS256"], audience="cowo-api", issuer="cowo"
    )
    assert claims["sub"] == str(user_id)
    assert claims["type"] == "access"
    refresh, _ = manager.create_refresh(user_id, "session")
    with pytest.raises(InvalidToken):
        manager.decode_access(refresh)


def test_login_refresh_rotation_and_reuse_detection():
    async def scenario():
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        tokens = JWTManager(
            AuthSettings(
                _env_file=None,
                private_key_base64=base64.b64encode(pem).decode(),
                key_id="test-key",
            )
        )
        users, sessions, passwords = AsyncMock(), AsyncMock(), PasswordManager()
        user = User(uuid4(), Email("auth@example.com"), True)
        users.find_by_email.return_value = (
            user,
            await passwords.hash("StrongPass1"),
        )
        users.find_by_id.return_value = user
        service = AuthService(users, passwords, tokens, sessions)
        pair = await service.login("AUTH@example.com", "StrongPass1")
        assert tokens.decode_access(pair.access_token).user_id == user.id
        sessions.rotate.return_value = RotationResult.ROTATED
        rotated = await service.refresh(pair.refresh_token)
        assert rotated.refresh_token != pair.refresh_token
        sessions.rotate.return_value = RotationResult.REUSED
        with pytest.raises(RefreshTokenReuse):
            await service.refresh(rotated.refresh_token)

    asyncio.run(scenario())


def test_rotated_key_keeps_old_tokens_verifiable():
    old = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    new = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def private_b64(key):
        return base64.b64encode(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        ).decode()

    old_manager = JWTManager(
        AuthSettings(
            _env_file=None, private_key_base64=private_b64(old), key_id="old"
        )
    )
    old_public = old.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    rotated = JWTManager(
        AuthSettings(
            _env_file=None,
            private_key_base64=private_b64(new),
            key_id="new",
            previous_public_keys={"old": base64.b64encode(old_public).decode()},
        )
    )
    user_id = uuid4()
    old_refresh, _ = old_manager.create_refresh(user_id, "session")
    assert rotated.decode_refresh(old_refresh).user_id == user_id
    assert {item["kid"] for item in rotated.jwks()["keys"]} == {"old", "new"}
