from dishka import Provider, Scope, provide

from src.application.graph.ports import GraphStorage
from src.application.graph.service import KnowledgeGraphService
from src.application.knowledge.ports import KnowledgeStore


class GraphProvider(Provider):
    @provide(scope=Scope.APP)
    def graph_service(
        self,
        graph: GraphStorage,
        store: KnowledgeStore,
    ) -> KnowledgeGraphService:
        return KnowledgeGraphService(graph, store)
