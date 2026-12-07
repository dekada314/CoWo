from typing import Protocol
from uuid import UUID

import structlog

from src.application.graph.ports import GraphStorage
from src.application.knowledge.ports import KnowledgeStore
from src.application.retrieval.contracts import (
    AnswerResponse,
    Citation,
    EvidencePath,
    KnowledgeNotFound,
    RetrievalUnavailable,
)
from src.contracts.ingestion import IngestionError, KnowledgeCardView
from src.core.settings import RetrievalSettings
from src.domain.exceptions import GraphStorageError

logger = structlog.get_logger(__name__)


class QueryEmbeddingClient(Protocol):
    async def embed_queries(self, texts: list[str]) -> list[list[float]]: ...


class AnswerGenerator(Protocol):
    async def answer(
        self, question: str, sources: list[KnowledgeCardView]
    ) -> tuple[str, list[UUID]]: ...


class UserRetrievalModels(Protocol):
    async def build(
        self,
        user_id: UUID,
    ) -> tuple[QueryEmbeddingClient, AnswerGenerator]: ...


class RetrievalService:
    def __init__(
        self,
        graph: GraphStorage,
        store: KnowledgeStore,
        models: UserRetrievalModels,
        config: RetrievalSettings,
    ):
        self.graph = graph
        self.store = store
        self.models = models
        self.config = config

    async def _cards(self, candidates: list[dict], user_id: UUID):
        job_ids = [UUID(candidate["job_id"]) for candidate in candidates]
        cards = await self.store.cards(job_ids, user_id)
        visible = [
            candidate
            for candidate in candidates
            if UUID(candidate["job_id"]) in cards
        ][: self.config.max_cards]
        return visible, cards

    async def answer(self, question: str, user_id: UUID) -> AnswerResponse:
        logger.info("retrieval_started", question_chars=len(question))
        try:
            embeddings, generator = await self.models.build(user_id)
            vectors = await embeddings.embed_queries([question])
            candidates = await self.graph.retrieve(vectors[0], user_id)
            ranked, cards = await self._cards(candidates, user_id)
            if not ranked:
                raise KnowledgeNotFound("knowledge_not_found")
            sources = [cards[UUID(candidate["job_id"])] for candidate in ranked]
            answer, cited_job_ids = await generator.answer(question, sources)
        except KnowledgeNotFound:
            logger.info("retrieval_empty", question_chars=len(question))
            raise
        except (GraphStorageError, IngestionError) as exc:
            logger.exception("retrieval_failed", error_code=str(exc))
            raise RetrievalUnavailable(str(exc)) from exc
        ranked_by_job = {
            UUID(candidate["job_id"]): candidate for candidate in ranked
        }
        citations = []
        paths = []
        seen: set[UUID] = set()
        for job_id in cited_job_ids:
            if (
                job_id in seen
                or job_id not in cards
                or job_id not in ranked_by_job
            ):
                continue
            seen.add(job_id)
            card = cards[job_id]
            candidate = ranked_by_job[job_id]
            citations.append(
                Citation(
                    card_id=card.id,
                    job_id=card.job_id,
                    document_id=card.document_id,
                    document_version_id=card.document_version_id,
                    summary=card.analysis.summary,
                    original_url=card.original_url,
                )
            )
            paths.append(
                EvidencePath(
                    job_id=job_id,
                    concepts=[
                        item["name"]
                        for item in candidate["path"]
                        if any(
                            UUID(job_id) in cards for job_id in item["job_ids"]
                        )
                    ],
                    score=round(candidate["score"], 6),
                )
            )
        if not citations:
            raise RetrievalUnavailable("responder_returned_no_valid_sources")
        logger.info(
            "retrieval_completed",
            candidate_count=len(candidates),
            source_count=len(sources),
            citation_count=len(citations),
        )
        return AnswerResponse(
            answer=answer,
            citations=citations,
            evidence_paths=paths,
        )
