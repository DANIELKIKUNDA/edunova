"""Read side of delivery: never writes."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.modules.delivery.application.ports import DeliveryStoragePort
from app.modules.delivery.domain.model import ByteSlice, DeliveryGrant, bounded_grant_ttl
from app.modules.library.application.contracts import LibraryResource
from app.modules.delivery.application.ranges import DeliveryError, RangeNotSatisfiable, parse_single_range


class DeliveryQueries:
    def __init__(self, *, library_repository, library_access, token_verifier, storage: DeliveryStoragePort, now=None) -> None:
        self.library_repository = library_repository
        self.library_access = library_access
        self.token_verifier = token_verifier
        self.storage = storage
        self.now = now or (lambda: datetime.now(UTC))
    def _resource(self, resource_id: str) -> LibraryResource:
        resource = self.library_repository.get_resource(resource_id)
        if resource is None or not resource.storage_locator:
            raise DeliveryError("delivery_resource_not_found")
        return resource
    def _authorize(self, *, account_id: str, resource: LibraryResource, token: str) -> None:
        if not self.token_verifier.verify_delivery_token(account_id=account_id, resource_id=resource.id, token=token):
            raise DeliveryError("delivery_token_invalid_or_expired")
        course = self.library_repository.get_course_for_version(resource.version_id)
        if course is None or course.publication_state.value != "published":
            raise DeliveryError("delivery_course_not_published")
        if (course.premium_required or resource.premium_required) and not self.library_access.is_premium(account_id):
            raise DeliveryError("delivery_premium_required")
    def grant(self, *, account_id: str, resource_id: str, token: str, public_base_url: str, ttl_seconds: int = 300, purpose: str = "stream") -> DeliveryGrant:
        resource = self._resource(resource_id)
        self._authorize(account_id=account_id, resource=resource, token=token)
        if purpose not in {"stream", "offline"}:
            raise DeliveryError("delivery_invalid_purpose")
        if purpose == "offline" and not resource.offline_allowed:
            raise DeliveryError("delivery_offline_not_allowed")
        stat = self.storage.stat(resource.storage_locator)
        if resource.size_bytes is not None and stat.size_bytes != resource.size_bytes:
            raise DeliveryError("delivery_size_mismatch")
        if resource.checksum_sha256 and stat.checksum_sha256 and resource.checksum_sha256.lower() != stat.checksum_sha256.lower():
            raise DeliveryError("delivery_storage_checksum_mismatch")
        ttl_seconds = bounded_grant_ttl(int(ttl_seconds))
        direct = self.storage.presign_get(resource.storage_locator, ttl_seconds=ttl_seconds)
        url = direct or f"{public_base_url.rstrip('/')}/v1/delivery/resources/{resource.id}/content?token={token}"
        return DeliveryGrant(
            resource_id=resource.id,
            url=url,
            expires_at=self.now() + timedelta(seconds=ttl_seconds),
            size_bytes=stat.size_bytes,
            checksum_sha256=resource.checksum_sha256,
            etag=stat.etag,
            content_type=resource.mime_type or stat.content_type,
            supports_range=True,
            requires_app_auth=(direct is None),
        )
    def prepare_proxy(self, *, account_id: str, resource_id: str, token: str, range_header: str | None):
        resource = self._resource(resource_id)
        self._authorize(account_id=account_id, resource=resource, token=token)
        stat = self.storage.stat(resource.storage_locator)
        slice_ = parse_single_range(range_header, stat.size_bytes)
        return resource, stat, slice_
