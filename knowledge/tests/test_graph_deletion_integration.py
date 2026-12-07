import asyncio
import os
from uuid import uuid4

import pytest
from falkordb.asyncio import FalkorDB

from knowledge_service.application.graph.ports import (
    EmbeddedTopic,
    GraphProjection,
)
from knowledge_service.application.retrieval.service import GraphRetrieval
from knowledge_service.core.settings import RetrievalSettings
from knowledge_service.infrastructure.storages.falkor import FalkorDBStorage
from knowledge_service.infrastructure.storages.registry import GraphRegistry

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("COWO_TEST_FALKOR_PORT"),
        reason="configure a disposable FalkorDB integration server",
    ),
]


def test_card_removal_recalculates_graph_and_removes_orphans():
    async def scenario():
        client = FalkorDB(
            host="127.0.0.1",
            port=int(os.environ["COWO_TEST_FALKOR_PORT"]),
        )
        graph_name = "cowo_test_" + uuid4().hex
        graph = client.select_graph(graph_name)
        storage = FalkorDBStorage(client, graph_name)
        try:
            assert await storage.detect_communities() == []
            await graph.query(
                """
                CREATE (community:Community {id: 'community'})
                CREATE (domain:Domain {id: 'domain'})
                CREATE (first:Concept {
                    id: 'first', card_ids: ['remove', 'keep']
                })
                CREATE (second:Concept {
                    id: 'second', card_ids: ['remove']
                })
                CREATE (first)-[:IN_DOMAIN {
                    card_ids: ['remove', 'keep'], weight: 2
                }]->(domain)
                CREATE (second)-[:IN_DOMAIN {
                    card_ids: ['remove'], weight: 1
                }]->(domain)
                CREATE (first)-[:RELATED_TO {
                    card_ids: ['remove'], weight: 1
                }]->(second)
                CREATE (domain)-[:IN_COMMUNITY]->(community)
                """
            )

            await storage.remove_cards(["remove"])

            concepts = (
                await graph.query(
                    """
                    MATCH (concept:Concept)-[relation:IN_DOMAIN]->(:Domain)
                    RETURN concept.id, concept.card_ids, relation.weight
                    """
                )
            ).result_set
            assert concepts == [["first", ["keep"], 1]]
            assert (
                await graph.query("MATCH ()-[r:RELATED_TO]->() RETURN count(r)")
            ).result_set == [[0]]

            await storage.remove_cards(["keep"])

            counts = (
                await graph.query(
                    """
                    MATCH (node)
                    RETURN count(node)
                    """
                )
            ).result_set
            assert counts == [[0]]
        finally:
            await graph.delete()
            await client.aclose()

    asyncio.run(scenario())


def test_user_graphs_isolate_projection_search_and_deletion():
    async def scenario():
        client = FalkorDB(
            host="127.0.0.1", port=int(os.environ["COWO_TEST_FALKOR_PORT"])
        )
        prefix = "cowo_isolation_" + uuid4().hex
        registry = GraphRegistry(client, prefix, 2)
        first_id, second_id = uuid4(), uuid4()
        first_card, second_card = uuid4(), uuid4()
        try:
            first = await registry.for_user(first_id)
            second = await registry.for_user(second_id)
            for graph, card_id, label in (
                (first, first_card, "Первый"),
                (second, second_card, "Второй"),
            ):
                await graph.project(
                    GraphProjection(
                        card_id=str(card_id),
                        community_id="shared-community",
                        community_name=label,
                        community_summary=label,
                        domain=EmbeddedTopic(
                            "shared-domain", label, label, [1.0, 0.0]
                        ),
                        concepts=[
                            EmbeddedTopic(
                                "shared-concept", label, label, [1.0, 0.0]
                            )
                        ],
                    )
                )
            assert {first_id, second_id} <= set(await registry.user_ids())
            assert (await first.get_visual_graph())["concepts"][0][
                "name"
            ] == "Первый"
            assert (await second.get_visual_graph())["concepts"][0][
                "name"
            ] == "Второй"
            config = RetrievalSettings(_env_file=None, min_entry_similarity=0)
            assert (await GraphRetrieval(first, config).search([1.0, 0.0]))[0][
                "job_id"
            ] == str(first_card)
            assert (await GraphRetrieval(second, config).search([1.0, 0.0]))[0][
                "job_id"
            ] == str(second_card)
            await first.remove_cards([str(first_card)])
            assert (await first.get_visual_graph())["concepts"] == []
            assert (await second.get_visual_graph())["concepts"][0][
                "name"
            ] == "Второй"
        finally:
            for user_id in (first_id, second_id):
                await client.select_graph(
                    registry.prefix + user_id.hex
                ).delete()
            await client.aclose()

    asyncio.run(scenario())
