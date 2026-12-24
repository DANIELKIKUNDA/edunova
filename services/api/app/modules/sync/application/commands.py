"""Write side of sync: each command is one transaction."""
from __future__ import annotations
from app.modules.sync.application.policy import SyncPolicy
from app.modules.sync.application.ports import SyncRepository
from app.modules.sync.domain.model import DeviceRegistration, MutationOutcome, SyncMutation, policy_for, validate_payload_size
from app.modules.sync.domain.payload_rules import validate_sync_payload
from app.modules.sync.domain.policies import ensure_batch_size, ensure_unique_in_batch, ensure_valid_cursor
from app.modules.sync.application.queries import SyncQueries
from app.shared.application.ports.unit_of_work import transactional


class SyncCommands(SyncPolicy):
    def __init__(self, queries: SyncQueries, unit_of_work, repository: SyncRepository, now):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repository = repository
        self.now = now
    @transactional
    def register_device(self, *, account_id: str, registration: DeviceRegistration) -> None:
        registration.ensure_registrable()
        self.repository.register_device(account_id=account_id, registration=registration, now=self.now())
    @transactional
    def revoke_device(self, *, account_id: str, device_id: str) -> None:
        self.repository.revoke_device(account_id=account_id, device_id=device_id, now=self.now())
    @transactional
    def acknowledge(self, *, account_id: str, device_id: str, cursor: int) -> int:
        ensure_valid_cursor(cursor)
        return self.repository.acknowledge(account_id=account_id, device_id=device_id, cursor=cursor, now=self.now())
    @transactional
    def compact(self, *, account_id: str) -> dict:
        return self.repository.compact(account_id=account_id, now=self.now())
    @transactional
    def push(self, *, account_id: str, device_id: str, mutations: tuple[SyncMutation, ...]) -> tuple[MutationOutcome, ...]:
        if not mutations:
            return ()
        ensure_batch_size(len(mutations), self.MAX_BATCH)
        seen: set[str] = set()
        outcomes: list[MutationOutcome] = []
        now = self.now()
        for mutation in mutations:
            ensure_unique_in_batch(mutation.mutation_id, seen)
            policy = policy_for(mutation.entity_type)
            policy.ensure_pushable()
            validate_payload_size(mutation.payload, policy)
            if mutation.operation.value == "upsert":
                validate_sync_payload(mutation.entity_type, mutation.payload)
            outcomes.append(self.repository.apply_mutation(account_id=account_id, device_id=device_id, mutation=mutation, now=now))
        return tuple(outcomes)
