"""Writes on the shared concept graph, each behind the editorial role it needs."""
from app.modules.knowledge_graph.domain.policies import EDITORIAL_TENANT as TEAM, ensure_graph_role


class EditorialGraphCommands:
    def __init__(self, commands, editors):
        self.commands = commands
        self.editors = editors  # .member(account_id) -> active editorial member, or PermissionError

    def _as(self, account_id, action):
        ensure_graph_role(self.editors.member(account_id).role, action)

    def create_node(self, account_id, **fields):
        self._as(account_id, 'write')
        return self.commands.create_node(TEAM, **fields)

    def propose_relation(self, account_id, **fields):
        self._as(account_id, 'write')
        return self.commands.propose_relation(TEAM, actor=account_id, **fields)

    def start_extraction(self, account_id, source_revision_id, source_sha256, course_id, candidates):
        self._as(account_id, 'write')
        return self.commands.start_extraction(TEAM, source_revision_id, source_sha256, course_id, account_id, candidates)

    def submit_extraction_review(self, account_id, batch_id):
        self._as(account_id, 'write')
        return self.commands.submit_extraction_review(TEAM, batch_id, account_id)

    def accept_candidate(self, account_id, candidate_id, high_stakes=False):
        self._as(account_id, 'review')
        return self.commands.accept_candidate(TEAM, candidate_id, account_id, high_stakes)

    def reject_candidate(self, account_id, candidate_id):
        self._as(account_id, 'review')
        return self.commands.reject_candidate(TEAM, candidate_id, account_id)

    def validate_relation(self, account_id, relation_id):
        self._as(account_id, 'review')
        return self.commands.validate_relation(TEAM, relation_id, account_id)

    def publish_relation(self, account_id, relation_id, high_stakes=False):
        self._as(account_id, 'publish')
        return self.commands.publish_relation(TEAM, relation_id, account_id, high_stakes)

    def retire_relation(self, account_id, relation_id, expected_version=None):
        self._as(account_id, 'publish')
        return self.commands.retire_relation(TEAM, relation_id, account_id, expected_version)

    def create_snapshot(self, account_id, reason='manual'):
        self._as(account_id, 'publish')
        return self.commands.create_snapshot(TEAM, account_id, reason)
