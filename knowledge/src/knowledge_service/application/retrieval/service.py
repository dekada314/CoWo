from dataclasses import dataclass
from uuid import UUID

from knowledge_service.application.graph.ports import GraphStorage
from knowledge_service.core.settings import RetrievalSettings


@dataclass(frozen=True)
class ConceptCandidate:
    id: str
    name: str
    summary: str
    score: float
    path: tuple[str, ...]


@dataclass(frozen=True)
class CardCandidate:
    job_id: UUID
    score: float
    path: tuple[str, ...]


class GraphRetrieval:
    def __init__(self, graph: GraphStorage, config: RetrievalSettings):
        self.graph = graph
        self.config = config

    async def _entry_concepts(
        self,
        embedding: list[float],
    ) -> dict[str, ConceptCandidate]:
        records = await self.graph.find_similar_concepts(
            embedding, self.config.entry_top_k
        )
        return {
            record["id"]: ConceptCandidate(
                id=record["id"],
                name=record["name"],
                summary=record["summary"],
                score=max(0.0, min(1.0, float(record["score"]))),
                path=(record["id"],),
            )
            for record in records
            if float(record["score"]) >= self.config.min_entry_similarity
        }

    async def _expand(
        self, entries: dict[str, ConceptCandidate]
    ) -> dict[str, ConceptCandidate]:
        candidates = dict(entries)
        frontier = list(entries.values())
        for _ in range(self.config.max_hops):
            frontier = sorted(
                frontier, key=lambda item: item.score, reverse=True
            )[: self.config.beam_width]
            if not frontier:
                break
            frontier_by_id = {candidate.id: candidate for candidate in frontier}
            records = await self.graph.get_concept_neighbors(
                list(frontier_by_id),
                per_concept=self.config.neighbors_per_concept,
            )
            per_source: dict[str, int] = {}
            next_frontier: dict[str, ConceptCandidate] = {}
            for record in records:
                source_id = record["source_id"]
                source = frontier_by_id.get(source_id)
                if source is None:
                    continue
                used = per_source.get(source_id, 0)
                if used >= self.config.neighbors_per_concept:
                    continue
                per_source[source_id] = used + 1
                weight = max(0.0, float(record["weight"] or 0.0))
                edge_strength = 0.5 + 0.5 * weight / (weight + 1.0)
                score = source.score * self.config.path_decay * edge_strength
                known = candidates.get(record["id"])
                if known is not None and known.score >= score:
                    continue
                candidate = ConceptCandidate(
                    id=record["id"],
                    name=record["name"],
                    summary=record["summary"],
                    score=score,
                    path=(*source.path, record["id"]),
                )
                candidates[candidate.id] = candidate
                next_frontier[candidate.id] = candidate
            frontier = list(next_frontier.values())
        return candidates

    async def search(self, embedding: list[float]) -> list[dict]:
        entries = await self._entry_concepts(embedding)
        concepts = await self._expand(entries)
        links = await self.graph.get_cards_for_concepts(
            list(concepts),
            limit=min(
                2000, max(100, len(concepts) * self.config.max_cards * 2)
            ),
        )
        matches: dict[UUID, dict[str, float]] = {}
        concept_cards: dict[str, list[str]] = {}
        for link in links:
            concept = concepts.get(link["concept_id"])
            if concept is None:
                continue
            try:
                job_id = UUID(link["id"])
            except ValueError:
                continue
            relevance = max(0.0, float(link["relevance"] or 0.0))
            matches.setdefault(job_id, {})[concept.id] = (
                concept.score * relevance
            )
            concept_cards.setdefault(concept.id, []).append(str(job_id))
        ranked: list[CardCandidate] = []
        for job_id, scores in matches.items():
            best_concept_id, best_score = max(
                scores.items(), key=lambda item: item[1]
            )
            coverage = min(0.2, 0.03 * (len(scores) - 1))
            ranked.append(
                CardCandidate(
                    job_id=job_id,
                    score=min(1.0, best_score + coverage),
                    path=concepts[best_concept_id].path,
                )
            )
        ranked.sort(key=lambda item: (-item.score, str(item.job_id)))
        return [
            {
                "job_id": str(candidate.job_id),
                "score": candidate.score,
                "path": [
                    {
                        "name": concepts[item].name,
                        "job_ids": concept_cards.get(item, []),
                    }
                    for item in candidate.path
                ],
            }
            for candidate in ranked
        ]
