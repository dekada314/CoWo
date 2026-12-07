import structlog

from knowledge_service.application.projection.contracts import (
    KnowledgeCard,
    ProjectionClaim,
)
from knowledge_service.application.projection.linker import LinkerAgent
from knowledge_service.application.projection.normalizer import NormalizerAgent

logger = structlog.get_logger(__name__)


class GraphProjector:
    def __init__(self, normalizer: NormalizerAgent, linker: LinkerAgent):
        self.normalizer = normalizer
        self.linker = linker

    async def project(
        self, claim: ProjectionClaim, card: KnowledgeCard
    ) -> None:
        logger.info(
            "graph_projection_started", concept_count=len(card.concepts)
        )
        knowledge = await self.normalizer.normalize(card)
        await self.linker.link(claim, card, knowledge)
        logger.info(
            "graph_projection_completed",
            concept_count=len(knowledge.concepts),
        )
