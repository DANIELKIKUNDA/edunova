"""Test helpers: one object over the command and query sides, for in-memory fakes."""
from contextlib import nullcontext

from app.modules.gradebook.application.commands import GradebookCommands
from app.modules.gradebook.application.queries import GradebookQueries
from app.modules.jury.application.commands import JuryCommands
from app.modules.jury.application.queries import JuryQueries
from app.modules.service_desk.application.commands import ServiceDeskCommands
from app.modules.service_desk.application.queries import ServiceDeskQueries
from app.modules.placements.application.commands import PlacementCommands
from app.modules.placements.application.queries import PlacementQueries
from app.modules.research.application.commands import ResearchCommands
from app.modules.research.application.queries import ResearchQueries
from app.modules.academic_catalog.application.commands import AcademicCatalogViewCommands
from app.modules.academic_catalog.application.queries import AcademicCatalogViewQueries
from app.modules.academic_delivery.application.commands import AcademicDeliveryCommands
from app.modules.academic_delivery.application.queries import AcademicDeliveryQueries
from app.modules.engagement.application.commands import EngagementCommands
from app.modules.engagement.application.queries import EngagementQueries
from app.modules.library.application.commands import LibraryCommands
from app.modules.library.application.queries import LibraryQueries
from app.modules.official_documents.application.commands import OfficialDocumentCommands
from app.modules.official_documents.application.queries import OfficialDocumentQueries
from app.modules.student_success.application.commands import StudentSuccessCommands
from app.modules.student_success.application.queries import StudentSuccessQueries
from app.modules.sync.application.commands import SyncCommands
from app.modules.sync.application.queries import SyncQueries
from app.modules.platform_governance.application.commands import PlatformGovernanceCommands
from app.modules.platform_governance.application.queries import PlatformGovernanceQueries


from app.modules.editorial.application.commands import EditorialCommands
from app.modules.editorial.application.queries import EditorialQueries


class NoTransaction:
    def transaction(self):
        return nullcontext()


class _Both:
    def __init__(self, commands, queries):
        object.__setattr__(self, "_commands", commands)
        object.__setattr__(self, "_queries", queries)

    def __setattr__(self, name, value):
        # Collaborators plugged in after construction go to both sides, as in the runtime.
        setattr(self._commands, name, value)
        setattr(self._queries, name, value)

    def __getattr__(self, name):
        if hasattr(self._queries, name):
            return getattr(self._queries, name)
        return getattr(self._commands, name)


def gradebook_service(repo, campus, teaching, assignments, now, **kwargs):
    if not hasattr(repo, "lock_gradebook"):
        repo.lock_gradebook = lambda *args: None
    commands = GradebookCommands(repo, campus, teaching, assignments, NoTransaction(), now, **kwargs)
    return _Both(commands, GradebookQueries(repo, commands.access))


def jury_service(repo, campus, students, now, **kwargs):
    if not hasattr(repo, "lock_session"):
        repo.lock_session = lambda *args: None
    commands = JuryCommands(repo, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, JuryQueries(repo, campus))


def service_desk_service(repo, campus, students, now, **kwargs):
    queries = ServiceDeskQueries(repo, campus, students)
    commands = ServiceDeskCommands(repo, queries, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, queries)


def placements_service(repo, campus, students, now, **kwargs):
    queries = PlacementQueries(repo, campus, students)
    commands = PlacementCommands(repo, queries, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, queries)


def research_service(repo, campus, students, now, **kwargs):
    queries = ResearchQueries(repo, campus, students)
    commands = ResearchCommands(repo, queries, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, queries)


def academic_catalog_service(*args, **kwargs):
    queries = AcademicCatalogViewQueries(*args, **kwargs)
    return _Both(AcademicCatalogViewCommands(queries, NoTransaction(), *args, **kwargs), queries)


def academic_delivery_service(*args, **kwargs):
    queries = AcademicDeliveryQueries(*args, **kwargs)
    return _Both(AcademicDeliveryCommands(queries, NoTransaction(), *args, **kwargs), queries)


def engagement_service(*args, **kwargs):
    queries = EngagementQueries(*args, **kwargs)
    return _Both(EngagementCommands(queries, NoTransaction(), *args, **kwargs), queries)


def library_service(*args, **kwargs):
    queries = LibraryQueries(*args, **kwargs)
    return _Both(LibraryCommands(queries, NoTransaction(), *args, **kwargs), queries)


def official_documents_service(*args, **kwargs):
    queries = OfficialDocumentQueries(*args, **kwargs)
    return _Both(OfficialDocumentCommands(queries, NoTransaction(), *args, **kwargs), queries)


def student_success_service(*args, **kwargs):
    queries = StudentSuccessQueries(*args, **kwargs)
    return _Both(StudentSuccessCommands(queries, NoTransaction(), *args, **kwargs), queries)


def sync_service(*args, **kwargs):
    queries = SyncQueries(*args, **kwargs)
    return _Both(SyncCommands(queries, NoTransaction(), *args, **kwargs), queries)


def platform_governance_service(*args, **kwargs):
    queries = PlatformGovernanceQueries(*args, **kwargs)
    return _Both(PlatformGovernanceCommands(queries, NoTransaction(), *args, **kwargs), queries)


def objective_evidence_repo(sf):
    from app.modules.academic_delivery.infrastructure.read_queries import SqlAcademicDeliveryReads
    from app.modules.assessment.infrastructure.read_queries import SqlAssessmentReads
    from app.modules.campus_operations.infrastructure.read_queries import SqlAttendanceReads
    from app.modules.gradebook.infrastructure.read_queries import SqlGradebookReads
    from app.modules.pedagogical_intelligence.infrastructure import SqlObjectiveEvidenceRepository
    return SqlObjectiveEvidenceRepository(sf, SqlAcademicDeliveryReads(sf), SqlAttendanceReads(sf),
                                          SqlAssessmentReads(sf), SqlGradebookReads(sf))


def success_repo(sf):
    from app.modules.academic_delivery.infrastructure.read_queries import SqlAcademicDeliveryReads
    from app.modules.campus_operations.infrastructure.read_queries import SqlAttendanceReads
    from app.modules.student_success.infrastructure.sqlalchemy_repo import SqlSuccessRepository
    return SqlSuccessRepository(sf, SqlAcademicDeliveryReads(sf), SqlAttendanceReads(sf))


def campus_services_repo(sf):
    from app.modules.campus_operations.infrastructure.read_queries import SqlCalendarAdapter
    from app.modules.campus_services.infrastructure.sqlalchemy_repo import SqlCampusServicesRepository
    from app.modules.teaching.infrastructure.read_queries import SqlTeachingSessionReads
    return SqlCampusServicesRepository(sf, SqlCalendarAdapter(sf), SqlTeachingSessionReads(sf))


def event_registration_repo(sf):
    from app.modules.campus_operations.infrastructure.read_queries import SqlCalendarAdapter
    from app.modules.campus_services.infrastructure.event_registration_repo import SqlCampusEventRegistrationRepository
    return SqlCampusEventRegistrationRepository(sf, SqlCalendarAdapter(sf))


def campus_alerts_repo(sf):
    from app.modules.campus_operations.infrastructure.read_queries import SqlCalendarAdapter
    from app.modules.campus_services.infrastructure.campus_alerts_repo import SqlCampusAlertsRepository
    return SqlCampusAlertsRepository(sf, SqlCalendarAdapter(sf))


def official_document_repo(sf):
    from app.modules.official_documents.infrastructure.sqlalchemy_repo import SqlOfficialDocumentRepository
    from app.modules.service_desk.infrastructure.fulfilment import SqlRequestFulfilment
    return SqlOfficialDocumentRepository(sf, SqlRequestFulfilment())


def academic_delivery_repo(sf):
    from app.modules.academic_delivery.infrastructure.sqlalchemy_repo import SqlAcademicDeliveryRepository
    from app.modules.student_records.infrastructure.registration_adapter import SqlCourseRegistrationAdapter
    return SqlAcademicDeliveryRepository(sf, SqlCourseRegistrationAdapter(sf))


def institutional_analytics_repo(sf):
    from app.modules.assessment.infrastructure.read_queries import SqlAssessmentReads
    from app.modules.assignments.infrastructure.read_queries import SqlAssignmentReads
    from app.modules.campus.infrastructure.read_queries import SqlCampusReads
    from app.modules.campus_operations.infrastructure.read_queries import SqlAttendanceReads
    from app.modules.gradebook.infrastructure.read_queries import SqlGradebookReads
    from app.modules.institutional_analytics.infrastructure.sqlalchemy_repo import (
        SqlAlchemyInstitutionalAnalyticsRepository)
    from app.modules.knowledge_graph.infrastructure.read_queries import SqlKnowledgeGraphReads
    from app.modules.teaching.infrastructure.read_queries import SqlTeachingReads
    return SqlAlchemyInstitutionalAnalyticsRepository(
        sf, SqlCampusReads(sf), SqlTeachingReads(sf), SqlAssignmentReads(sf), SqlGradebookReads(sf),
        SqlAttendanceReads(sf), SqlAssessmentReads(sf), SqlKnowledgeGraphReads(sf))


def institution_control_repo(sf):
    from app.modules.campus.infrastructure.read_queries import SqlCampusPlatformAdapter
    from app.modules.platform_governance.infrastructure.institution_registry import InstitutionControlRepository
    return InstitutionControlRepository(sf, SqlCampusPlatformAdapter(sf))


def central_operations_repo(sf):
    from app.modules.campus.infrastructure.read_queries import SqlCampusPlatformAdapter
    from app.modules.identity.infrastructure.read_queries import SqlAccountStatusReads
    from app.modules.platform_governance.infrastructure.central_operations import CentralOperationsRepository
    return CentralOperationsRepository(sf, SqlCampusPlatformAdapter(sf), SqlAccountStatusReads())


def editorial_service(repo, audit=None, projector=None, **kwargs):
    queries = EditorialQueries(repo, audit=audit, **kwargs)
    return _Both(EditorialCommands(queries, NoTransaction(), repo, audit=audit, projector=projector, **kwargs), queries)


def teaching_service(*args, **kwargs):
    from app.modules.teaching.application.commands import TeachingCommands
    from app.modules.teaching.application.queries import TeachingQueries
    queries = TeachingQueries(*args, **kwargs)
    return _Both(TeachingCommands(queries, NoTransaction(), *args, **kwargs), queries)


def assignments_service(*args, **kwargs):
    from app.modules.assignments.application.commands import AssignmentCommands
    from app.modules.assignments.application.queries import AssignmentQueries
    queries = AssignmentQueries(*args, **kwargs)
    return _Both(AssignmentCommands(queries, NoTransaction(), *args, **kwargs), queries)


def assessment_service(*args, **kwargs):
    from app.modules.assessment.application.commands import AssessmentCommands
    from app.modules.assessment.application.queries import AssessmentQueries
    queries = AssessmentQueries(*args, **kwargs)
    return _Both(AssessmentCommands(queries, NoTransaction(), *args, **kwargs), queries)


def knowledge_graph_service(*args, **kwargs):
    from app.modules.knowledge_graph.application.commands import KnowledgeGraphCommands
    from app.modules.knowledge_graph.application.queries import KnowledgeGraphQueries
    queries = KnowledgeGraphQueries(*args, **kwargs)
    return _Both(KnowledgeGraphCommands(queries, NoTransaction(), *args, **kwargs), queries)


def publication_service(*args, **kwargs):
    from app.modules.publication.application.commands import PublicationCommands
    from app.modules.publication.application.queries import PublicationQueries
    queries = PublicationQueries(*args, **kwargs)
    return _Both(PublicationCommands(queries, NoTransaction(), *args, **kwargs), queries)


def campus_service(*args, **kwargs):
    from app.modules.campus.application.commands import CampusCommands
    from app.modules.campus.application.queries import CampusQueries
    queries = CampusQueries(*args, **kwargs)
    return _Both(CampusCommands(queries, NoTransaction(), *args, **kwargs), queries)
