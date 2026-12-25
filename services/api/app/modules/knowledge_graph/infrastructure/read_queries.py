from sqlalchemy import select

from app.modules.knowledge_graph.application.read_models import ConceptView, RelationView
from app.modules.knowledge_graph.infrastructure.sqlalchemy_repo import NodeRow, RelationRow
from app.shared.infrastructure.views import views
from app.modules.knowledge_graph.domain.policies import EDITORIAL_TENANT


class SqlKnowledgeGraphReads:
    def __init__(self, sessions):
        self.sessions = sessions

    def published_concepts(self, tenant_id, course_ids):
        if not course_ids:
            return ()
        with self.sessions() as s:
            return views(ConceptView, s.scalars(select(NodeRow).where(
                NodeRow.tenant_id.in_((tenant_id, EDITORIAL_TENANT)), NodeRow.course_id.in_(course_ids),
                NodeRow.state == 'published')).all())

    def published_relations(self, tenant_id, concept_ids):
        if not concept_ids:
            return ()
        with self.sessions() as s:
            return views(RelationView, s.scalars(select(RelationRow).where(
                RelationRow.tenant_id.in_((tenant_id, EDITORIAL_TENANT)), RelationRow.state == 'published',
                RelationRow.source_id.in_(concept_ids), RelationRow.target_id.in_(concept_ids))).all())
