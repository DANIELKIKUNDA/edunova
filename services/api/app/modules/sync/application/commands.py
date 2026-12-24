"""Write side of sync: each command is one transaction."""
from __future__ import annotations
from app.modules.sync.application.policy import SyncPolicy
from app.modules.sync.application.ports import SyncRepository
from app.modules.sync.domain.model import DeviceRegistration, MutationOutcome, SyncMutation, MergePolicy, policy_for, validate_payload_size
from app.modules.sync.application.validation import validate_sync_payload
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
        if not registration.device_id.strip() or len(registration.device_id) > 128:
            raise ValueError("invalid_device_id")
        if registration.platform not in {"android", "ios", "web", "windows", "macos", "linux", "unknown"}:
            raise ValueError("invalid_device_platform")
        self.repository.register_device(account_id=account_id, registration=registration, now=self.now())
    @transactional
    def revoke_device(self, *, account_id: str, device_id: str) -> None:
        self.repository.revoke_device(account_id=account_id, device_id=device_id, now=self.now())
    @transactional
    def acknowledge(self, *, account_id: str, device_id: str, cursor: int) -> int:
        if cursor < 0:
            raise ValueError("invalid_sync_cursor")
        return self.repository.acknowledge(account_id=account_id, device_id=device_id, cursor=cursor, now=self.now())
    @transactional
    def compact(self, *, account_id: str) -> dict:
        return self.repository.compact(account_id=account_id, now=self.now())
    @transactional
    def push(self, *, account_id: str, device_id: str, mutations: tuple[SyncMutation, ...]) -> tuple[MutationOutcome, ...]:
        if not mutations:
            return ()
        if len(mutations) > self.MAX_BATCH:
            raise ValueError("sync_batch_too_large")
        seen: set[str] = set()
        outcomes: list[MutationOutcome] = []
        now = self.now()
        for mutation in mutations:
            if mutation.mutation_id in seen:
                raise ValueError("duplicate_mutation_id_in_batch")
            seen.add(mutation.mutation_id)
            policy = policy_for(mutation.entity_type)
            if policy.policy is MergePolicy.LOCAL_ONLY:
                raise ValueError("local_only_entity_cannot_sync")
            if policy.policy is MergePolicy.SERVER_AUTHORITATIVE:
                raise ValueError("server_authoritative_entity_cannot_push")
            validate_payload_size(mutation.payload, policy)
            if mutation.operation.value == "upsert":
                validate_sync_payload(mutation.entity_type, mutation.payload)
            outcomes.append(self.repository.apply_mutation(account_id=account_id, device_id=device_id, mutation=mutation, now=now))
        return tuple(outcomes)
