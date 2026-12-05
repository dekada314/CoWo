import structlog

from knowledge_service.application.graph.ports import (
    GraphProjection,
    GraphStorage,
)
from knowledge_service.application.projection.contracts import (
    KnowledgeCard,
    ProjectionClaim,
)
from knowledge_service.application.projection.normalizer import (
    NormalizedKnowledge,
    topic_id,
)

logger = structlog.get_logger(__name__)


class LinkerAgent:
    def __init__(self, graph: GraphStorage):
        self.graph = graph

    async def link(
        self,
        claim: ProjectionClaim,
        card: KnowledgeCard,
        knowledge: NormalizedKnowledge,
    ) -> None:
        await self.graph.project(
            GraphProjection(
                card_id=str(claim.id),
                community_id=topic_id("community", card.community.name),
                community_name=card.community.name,
                community_summary=card.community.description,
                domain=knowledge.domain,
                concepts=knowledge.concepts,
            )
        )
        logger.info(
            "linking_completed",
            concept_count=len(knowledge.concepts),
            relation_count=(
                len(knowledge.concepts) * (len(knowledge.concepts) - 1) // 2
            ),
        )
