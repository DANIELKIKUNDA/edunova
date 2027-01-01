"""Reads of the shared concept graph, drafts included: the editorial team only."""
from app.modules.knowledge_graph.domain.policies import EDITORIAL_TENANT as TEAM, ensure_graph_role


class EditorialGraphQueries:
    def __init__(self, queries, commands, editors):
        self.queries = queries
        self.commands = commands  # impact analysis is computed there and writes nothing
        self.editors = editors

    def _member(self, account_id):
        ensure_graph_role(self.editors.member(account_id).role, 'read')

    def prerequisites(self, account_id, concept_id, depth):
        self._member(account_id)
        return self.queries.prerequisites(TEAM, concept_id, depth)

    def assessment_context(self, account_id, concept_id):
        self._member(account_id)
        return self.queries.assessment_context(TEAM, concept_id)

    def learning_sequence(self, account_id, concept_id):
        self._member(account_id)
        return self.queries.learning_sequence(TEAM, concept_id)

    def graph_health(self, account_id):
        self._member(account_id)
        return self.queries.graph_health(TEAM)

    def prerequisite_plan(self, account_id, concept_id, mastery):
        self._member(account_id)
        return self.queries.prerequisite_plan(TEAM, concept_id, mastery)

    def impact_analysis(self, account_id, relation_id):
        self._member(account_id)
        return self.commands.impact_analysis(TEAM, relation_id)
