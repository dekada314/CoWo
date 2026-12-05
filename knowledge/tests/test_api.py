import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx

from knowledge_service.main import app, settings


def test_internal_access_and_graph_read():
    async def scenario():
        graph = AsyncMock()
        graph.get_visual_graph.return_value = {
            "domains": [],
            "concepts": [],
            "edges": [],
        }
        app.state.graphs = AsyncMock()
        app.state.graphs.for_user.return_value = graph
        user_id = uuid4()
        headers = {
            "Authorization": "Bearer "
            + settings.backend.service_token.get_secret_value()
        }
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            denied = await client.get(
                "/internal/graph", params={"user_id": str(user_id)}
            )
            assert denied.status_code == 401
            missing_user = await client.get("/internal/graph", headers=headers)
            assert missing_user.status_code == 422
            result = await client.get(
                "/internal/graph",
                headers=headers,
                params={"user_id": str(user_id)},
            )
            assert result.status_code == 200
            app.state.graphs.for_user.assert_awaited_once_with(user_id)
            assert result.json()["concepts"] == []
            deleted = await client.post(
                "/internal/cards/delete",
                headers=headers,
                json={"ids": ["card"], "user_id": str(user_id)},
            )
            assert deleted.status_code == 200
            graph.remove_cards.assert_awaited_once_with(["card"])

    asyncio.run(scenario())


def test_retrieval_ranks_cards_from_local_graph():
    async def scenario():
        job_id = uuid4()
        graph = AsyncMock()
        graph.find_similar_concepts.return_value = [
            {
                "id": "c1",
                "name": "Концепция",
                "summary": "Описание",
                "score": 0.9,
            }
        ]
        graph.get_concept_neighbors.return_value = []
        graph.get_cards_for_concepts.return_value = [
            {"id": str(job_id), "concept_id": "c1", "relevance": 1.0}
        ]
        app.state.graphs = AsyncMock()
        app.state.graphs.for_user.return_value = graph
        user_id = uuid4()
        headers = {
            "Authorization": "Bearer "
            + settings.backend.service_token.get_secret_value()
        }
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            denied = await client.post(
                "/internal/retrieval",
                json={"embedding": [0.1], "user_id": str(user_id)},
            )
            assert denied.status_code == 401
            response = await client.post(
                "/internal/retrieval",
                headers=headers,
                json={"embedding": [0.1], "user_id": str(user_id)},
            )
            assert response.status_code == 200
            assert response.json()[0]["job_id"] == str(job_id)
            assert response.json()[0]["path"] == [
                {"name": "Концепция", "job_ids": [str(job_id)]}
            ]

    asyncio.run(scenario())
