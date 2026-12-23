"""Write side of library: each command is one transaction."""
from __future__ import annotations
from app.modules.library.application.ports import LibraryAccessPort, LibraryRepository, ResourceDeliveryPort
from app.modules.library.domain.model import ResourceManifestItem
from app.modules.library.application.queries import LibraryQueries
from app.shared.application.ports.unit_of_work import transactional


class LibraryCommands:
    def __init__(self, queries: LibraryQueries, unit_of_work, repository: LibraryRepository, access: LibraryAccessPort, delivery: ResourceDeliveryPort):
        self.queries = queries
        self.unit_of_work = unit_of_work
        self.repository = repository
        self.access = access
        self.delivery = delivery
    @transactional
    def manifest(self, *, account_id: str, course_id: str) -> dict:
        course = self.queries.get_course(course_id)
        if not course.active_version_id:
            raise ValueError("library_course_has_no_active_version")
        version = self.repository.get_version(course.active_version_id)
        if version is None:
            raise ValueError("library_course_version_not_found")
        premium = self.access.is_premium(account_id)
        items = []
        for r in self.repository.list_resources(version.id):
            locked = (course.premium_required or r.premium_required) and not premium
            token = None if locked else self.delivery.create_delivery_token(account_id=account_id, resource=r)
            items.append(ResourceManifestItem(
                id=r.id, kind=r.kind, title=r.title, mime_type=r.mime_type, size_bytes=r.size_bytes,
                checksum_sha256=r.checksum_sha256, premium_required=(course.premium_required or r.premium_required),
                offline_allowed=(r.offline_allowed and not locked), access="locked" if locked else "available",
                delivery_token=token,
            ))
        return {"course": course, "version": version, "resources": tuple(items), "premium": premium}
