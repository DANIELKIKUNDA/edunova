"""What other contexts may ask about the published concept graph."""
from typing import Protocol


class KnowledgeGraphReads(Protocol):
    def published_concepts(self, tenant_id: str, course_ids) -> tuple: ...

    def published_relations(self, tenant_id: str, concept_ids) -> tuple: ...
