import secrets
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import UUID, uuid4

import httpx
import structlog
from falkordb.asyncio import FalkorDB
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from knowledge_service.application.clustering.community_agent import (
    CommunityAgent,
)
from knowledge_service.application.projection.contracts import (
    KnowledgeCard,
    ProjectionClaim,
)
from knowledge_service.application.projection.graph_projector import (
    GraphProjector,
)
from knowledge_service.application.projection.linker import LinkerAgent
from knowledge_service.application.projection.normalizer import NormalizerAgent
from knowledge_service.application.retrieval.service import GraphRetrieval
from knowledge_service.core.logging import (
    configure_logging,
    reset_log_context,
    start_log_context,
)
from knowledge_service.core.settings import get_settings
from knowledge_service.infrastructure.llm.community import CommunityNamingAgent
from knowledge_service.infrastructure.llm.embeddings import (
    OpenAIEmbeddingClient,
)
from knowledge_service.infrastructure.llm.profiles import RemoteProfiles
from knowledge_service.infrastructure.storages.registry import GraphRegistry

settings = get_settings()
configure_logging("knowledge", settings.logging)
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = settings.falkordb
    client = FalkorDB(
        host=config.host,
        port=config.port,
        username=config.username,
        password=config.password.get_secret_value()
        if config.password
        else None,
        socket_timeout=config.socket_timeout,
        max_connections=config.max_connections,
    )
    await client.connection.ping()
    async with httpx.AsyncClient(trust_env=False) as http:
        app.state.graphs = GraphRegistry(
            client, config.graph_name, config.embedding_dim
        )
        app.state.http = http
        try:
            yield
        finally:
            await client.aclose()


app = FastAPI(title="CoWo knowledge service", lifespan=lifespan)


@app.middleware("http")
async def log_context(request: Request, call_next):
    trace = request.headers.get("X-Trace-ID", "")
    if (
        not trace
        or len(trace) > 64
        or not all(c.isalnum() or c == "-" for c in trace)
    ):
        trace = uuid4().hex
    tokens = start_log_context(trace_id=trace, request_id=str(uuid4()))
    try:
        return await call_next(request)
    except Exception:
        logger.exception("knowledge_request_failed", path=request.url.path)
        raise
    finally:
        reset_log_context(tokens)


def authenticate(authorization: Annotated[str | None, Header()] = None):
    expected = "Bearer " + settings.backend.service_token.get_secret_value()
    if not authorization or not secrets.compare_digest(expected, authorization):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_service_token",
        )


class ProjectionRequest(BaseModel):
    claim: ProjectionClaim
    card: KnowledgeCard


class IdsRequest(BaseModel):
    user_id: UUID
    ids: list[str] = Field(max_length=2000)
    limit: int = Field(default=100, ge=1, le=2000)
    hops: int = Field(default=2, ge=1, le=3)


class RetrievalRequest(BaseModel):
    user_id: UUID
    embedding: list[float] = Field(min_length=1, max_length=8192)


class RetrievalPathConcept(BaseModel):
    name: str
    job_ids: list[UUID]


class RetrievalCandidate(BaseModel):
    job_id: UUID
    score: float = Field(ge=0, le=1)
    path: list[RetrievalPathConcept]


@app.get("/health/live")
async def health():
    return {"status": "ok"}


@app.post("/internal/projections", dependencies=[Depends(authenticate)])
async def project(data: ProjectionRequest):
    graph = await app.state.graphs.for_user(data.claim.user_id)
    config = await RemoteProfiles(app.state.http, settings).resolve(
        data.claim.user_id
    )
    embeddings = OpenAIEmbeddingClient(
        app.state.http, config, settings.falkordb.embedding_dim
    )
    normalizer = NormalizerAgent(
        graph,
        embeddings,
        settings.normalization,
        max(1, settings.falkordb.max_connections - 2),
    )
    await GraphProjector(normalizer, LinkerAgent(graph)).project(
        data.claim, data.card
    )
    return {"status": "ok"}


@app.post("/internal/cards/delete", dependencies=[Depends(authenticate)])
async def delete_cards(data: IdsRequest):
    graph = await app.state.graphs.for_user(data.user_id)
    await graph.remove_cards(data.ids)
    return {"status": "ok"}


@app.post("/internal/clustering", dependencies=[Depends(authenticate)])
async def clustering():
    count = 0
    for user_id in await app.state.graphs.user_ids():
        graph = await app.state.graphs.for_user(user_id)
        agent = CommunityAgent(
            graph,
            CommunityNamingAgent(app.state.http, settings.llm),
            settings.clustering,
        )
        count += await agent.run()
    return {"count": count}


@app.post(
    "/internal/retrieval",
    dependencies=[Depends(authenticate)],
    response_model=list[RetrievalCandidate],
)
async def retrieval(data: RetrievalRequest):
    graph = await app.state.graphs.for_user(data.user_id)
    return await GraphRetrieval(graph, settings.retrieval).search(
        data.embedding
    )


@app.get("/internal/graph", dependencies=[Depends(authenticate)])
async def overview(user_id: UUID):
    return await (await app.state.graphs.for_user(user_id)).get_visual_graph()


@app.get(
    "/internal/concepts/{concept_id}/cards",
    dependencies=[Depends(authenticate)],
)
async def cards(concept_id: str, user_id: UUID):
    return await (
        await app.state.graphs.for_user(user_id)
    ).get_card_ids_for_concept(concept_id)
