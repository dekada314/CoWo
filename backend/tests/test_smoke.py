import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ingestion_service.pipelines.ingestion.parsing.parser_context import (
    RAGDocumentParser,
)
from ingestion_service.pipelines.ingestion.parsing.strategies.parser_strategy import (
    ParsedChunk,
)
from ingestion_service.presentation.api.main import app as ingestion_app
from sqlalchemy.orm import configure_mappers

from src.application.graph.service import KnowledgeGraphService
from src.domain.enums import JobStatus
from src.infrastructure.database import models
from src.infrastructure.database.models.base import Base
from src.presentation.api.main import app


class StubParser:
    async def parse(
        self, content: bytes, filename: str = ""
    ) -> list[ParsedChunk]:
        return [
            ParsedChunk(
                text=content.decode(),
                raw_text=content.decode(),
                index=0,
                metadata={"filename": filename},
            )
        ]


def test_orm_mappers_and_metadata_are_valid() -> None:
    configure_mappers()
    assert models.ChatSessionORM.metadata is Base.metadata
    assert set(Base.metadata.tables) == {
        "chat_messages",
        "chat_sessions",
        "llm_profiles",
    }


def test_application_exposes_liveness_route() -> None:
    schema = app.openapi()
    paths = set(schema["paths"])
    assert "/api/v1/health/live" in paths
    assert "/api/v1/auth/login" not in paths
    assert "/api/v1/graph" in paths
    assert "/api/v1/graph/concepts/{concept_id}/cards" in paths
    assert "/api/v1/llm/settings" in paths
    ingestion_schema = ingestion_app.openapi()
    paths = set(ingestion_schema["paths"])
    assert "/api/v1/ingestion/documents" in paths
    assert "get" in ingestion_schema["paths"]["/api/v1/ingestion/documents"]
    assert "/api/v1/ingestion/uploads" in paths
    assert "/api/v1/ingestion/jobs/{job_id}" in paths
    assert (
        "delete" in ingestion_schema["paths"]["/api/v1/ingestion/jobs/{job_id}"]
    )
    assert ingestion_schema["paths"]["/api/v1/ingestion/documents"]["post"][
        "security"
    ]


def test_authentication_uses_verified_identity_without_local_user(monkeypatch):
    from fastapi import HTTPException
    from fastapi.security import HTTPAuthorizationCredentials

    from src.application.auth.contracts import InvalidToken
    from src.infrastructure.security.jwks import KeyServiceUnavailable
    from src.presentation.api.dependencies import auth

    async def scenario():
        user_id = uuid4()
        verify = AsyncMock(return_value=user_id)
        monkeypatch.setattr(auth.verifier, "verify", verify)
        credentials = HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="jwt"
        )
        user = await auth.require_user(credentials)
        assert user.id == user_id
        verify.assert_awaited_once_with("jwt")

        with pytest.raises(InvalidToken):
            await auth.require_user(None)

        verify.side_effect = KeyServiceUnavailable()
        with pytest.raises(HTTPException) as error:
            await auth.require_user(credentials)
        assert error.value.status_code == 503

    asyncio.run(scenario())


def test_retrieval_limits_cards_after_filtering_by_owner():
    from types import SimpleNamespace

    from src.application.retrieval.service import RetrievalService

    async def scenario():
        user_id, foreign_id, own_id = uuid4(), uuid4(), uuid4()
        graph = SimpleNamespace()
        store = SimpleNamespace(
            cards=AsyncMock(return_value={own_id: "own-card"})
        )
        service = RetrievalService(
            graph, store, None, SimpleNamespace(max_cards=1)
        )
        candidates, cards = await service._cards(
            [{"job_id": str(foreign_id)}, {"job_id": str(own_id)}], user_id
        )
        assert [candidate["job_id"] for candidate in candidates] == [
            str(own_id)
        ]
        assert cards == {own_id: "own-card"}
        store.cards.assert_awaited_once_with([foreign_id, own_id], user_id)

    asyncio.run(scenario())


def test_jwks_consumers_validate_signature_type_and_cache(monkeypatch):
    import base64
    import time

    import httpx
    import jwt
    from auth_service.core.settings import AuthSettings as SigningSettings
    from auth_service.infrastructure.security.tokens import JWTManager
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from ingestion_service.infrastructure.security.jwks import (
        InvalidAccessToken as IngestionInvalid,
    )
    from ingestion_service.infrastructure.security.jwks import (
        JWKSVerifier as IngestionVerifier,
    )
    from ingestion_service.infrastructure.security.jwks import (
        KeyServiceUnavailable as IngestionUnavailable,
    )

    from src.infrastructure.security.jwks import (
        InvalidAccessToken,
        JWKSVerifier,
        KeyServiceUnavailable,
    )

    async def scenario(verifier_class, invalid, unavailable):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        signer = JWTManager(
            SigningSettings(
                _env_file=None,
                private_key_base64=base64.b64encode(pem).decode(),
                key_id="key-1",
            )
        )
        jwk = signer.jwks()["keys"][0]
        seen = []
        state = {"fail": False}

        async def serve(request):
            seen.append(request.url)
            if state["fail"]:
                return httpx.Response(503)
            return httpx.Response(200, json={"keys": [jwk]})

        real_client = httpx.AsyncClient
        monkeypatch.setattr(
            httpx,
            "AsyncClient",
            lambda **kwargs: real_client(
                transport=httpx.MockTransport(serve), **kwargs
            ),
        )
        verifier = verifier_class("http://auth/jwks", "cowo", "cowo-api")
        user_id = uuid4()
        now = int(time.time())
        claims = {
            "sub": str(user_id),
            "type": "access",
            "jti": "token",
            "iat": now,
            "nbf": now,
            "exp": now + 60,
            "iss": "cowo",
            "aud": "cowo-api",
        }
        access = signer.create_access(user_id, "session")
        assert await verifier.verify(access) == user_id
        assert await verifier.verify(access) == user_id
        assert len(seen) == 1
        refresh, _ = signer.create_refresh(user_id, "session")
        with pytest.raises(invalid):
            await verifier.verify(refresh)
        wrong = jwt.encode(
            claims, "fake-key" * 8, algorithm="HS256", headers={"kid": "key-1"}
        )
        with pytest.raises(invalid):
            await verifier.verify(wrong)
        expired = jwt.encode(
            {**claims, "exp": now - 60},
            key,
            algorithm="RS256",
            headers={"kid": "key-1"},
        )
        with pytest.raises(invalid):
            await verifier.verify(expired)
        wrong_audience = jwt.encode(
            {**claims, "aud": "other"},
            key,
            algorithm="RS256",
            headers={"kid": "key-1"},
        )
        with pytest.raises(invalid):
            await verifier.verify(wrong_audience)
        forged_key = rsa.generate_private_key(
            public_exponent=65537, key_size=2048
        )
        forged = jwt.encode(
            claims, forged_key, algorithm="RS256", headers={"kid": "key-1"}
        )
        with pytest.raises(invalid):
            await verifier.verify(forged)
        unknown = jwt.encode(
            claims, key, algorithm="RS256", headers={"kid": "unknown"}
        )
        with pytest.raises(invalid):
            await verifier.verify(unknown)
        assert len(seen) == 1
        state["fail"] = True
        assert await verifier.verify(access) == user_id
        verifier._expires = 0
        with pytest.raises(unavailable):
            await verifier.verify(access)
        monkeypatch.setattr(httpx, "AsyncClient", real_client)

    asyncio.run(
        scenario(JWKSVerifier, InvalidAccessToken, KeyServiceUnavailable)
    )
    asyncio.run(
        scenario(IngestionVerifier, IngestionInvalid, IngestionUnavailable)
    )


def test_document_parser_dispatches_by_extension() -> None:
    parser = RAGDocumentParser()
    parser.register_strategy("txt", StubParser())

    chunks = asyncio.run(parser.parse(b"content", "note.txt"))

    assert chunks[0].text == "content"
    assert chunks[0].metadata == {"filename": "note.txt"}


def test_job_status_queued_value_is_spelled_correctly() -> None:
    assert JobStatus.QUEUED.value == "queued"


def test_graph_overview_keeps_only_user_owned_concepts() -> None:
    async def scenario() -> None:
        user_id = uuid4()
        owned_job_id = uuid4()
        foreign_job_id = uuid4()
        graph = AsyncMock()
        store = AsyncMock()
        graph.get_visual_graph.return_value = {
            "domains": [
                {
                    "id": "domain",
                    "name": "Домен",
                    "summary": "Описание домена",
                    "communities": [
                        {
                            "id": "community",
                            "name": "Сообщество",
                            "summary": "Описание сообщества",
                            "source": "analyst",
                            "active": True,
                        }
                    ],
                }
            ],
            "concepts": [
                {
                    "id": "owned",
                    "name": "Доступная концепция",
                    "summary": "Описание",
                    "card_ids": [str(owned_job_id)],
                    "domains": [{"id": "domain", "weight": 1}],
                },
                {
                    "id": "foreign",
                    "name": "Чужая концепция",
                    "summary": "Описание",
                    "card_ids": [str(foreign_job_id)],
                    "domains": [{"id": "domain", "weight": 1}],
                },
            ],
            "edges": [
                {"source_id": "owned", "target_id": "foreign", "weight": 1}
            ],
        }
        store.cards.return_value = {owned_job_id: object()}

        result = await KnowledgeGraphService(graph, store).overview(user_id)

        graph.get_visual_graph.assert_awaited_once_with(user_id)
        assert [concept.id for concept in result.concepts] == ["owned"]
        assert [domain.id for domain in result.domains] == ["domain"]
        assert [community.id for community in result.communities] == [
            "community"
        ]
        assert result.edges == []
        store.cards.assert_awaited_once()
        assert store.cards.await_args.args[1] == user_id

    asyncio.run(scenario())
