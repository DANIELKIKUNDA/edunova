"""Test helpers: one object over the command and query sides, for in-memory fakes."""
from types import SimpleNamespace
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
    return _Both(commands, GradebookQueries(repo, commands.access, NoHold()))


def jury_service(repo, campus, students, now, **kwargs):
    if not hasattr(repo, "lock_session"):
        repo.lock_session = lambda *args: None
    commands = JuryCommands(repo, campus, students, NoTransaction(), now, **kwargs)
    return _Both(commands, JuryQueries(repo, campus))


class RoleRights:
    """What each role allows before an institution changes anything."""

    def __init__(self, campus):
        self.campus = campus

    def rights_of(self, institution_id, account_id):
        from app.modules.access_control.application.contracts import default_rights
        member = self.campus.active_member(institution_id, account_id)
        return default_rights(str(member.role) if member else "")


class NoHold:
    def ensure_clear(self, *args):
        pass

    ensure_account_clear = ensure_clear


def service_desk_service(repo, campus, students, now, **kwargs):
    queries = ServiceDeskQueries(repo, campus, students, RoleRights(campus))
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


def official_documents_service(*args, degrees=None, **kwargs):
    from app.modules.official_documents.infrastructure.diploma_pdf import render_diploma
    kwargs.setdefault("campus", args[2] if len(args) > 2 else None)
    campus = kwargs.pop("campus")
    queries = OfficialDocumentQueries(*args, rights=RoleRights(campus), **kwargs)
    return _Both(OfficialDocumentCommands(queries, NoTransaction(), *args, holds=NoHold(), degrees=degrees,
                                          render_diploma=render_diploma, **kwargs), queries)


class ClassesOf:
    """{teacher: classes}"""
    def __init__(self, classes=()):
        self.classes = dict(classes)

    def taught_by(self, _institution, account):
        return tuple(SimpleNamespace(cohort_id=c) for c in self.classes.get(account, ()))


def student_success_service(*args, classes=(), **kwargs):
    queries = StudentSuccessQueries(*args, courses=ClassesOf(classes), **kwargs)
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


def adaptive_learning_service(*args, **kwargs):
    from app.modules.adaptive_learning.application.queries import AdaptiveLearningQueries
    from app.modules.adaptive_learning.application.commands import AdaptiveLearningCommands
    queries = AdaptiveLearningQueries(*args, **kwargs)
    return _Both(AdaptiveLearningCommands(queries, NoTransaction(), *args, **kwargs), queries)


def admission_center_service(*args, **kwargs):
    from app.modules.admissions_center.application.queries import AdmissionCenterQueries
    from app.modules.admissions_center.application.commands import AdmissionCenterCommands
    queries = AdmissionCenterQueries(*args, **kwargs)
    return _Both(AdmissionCenterCommands(queries, NoTransaction(), *args, **kwargs), queries)


def analytics_service(*args, **kwargs):
    from app.modules.analytics.application.queries import AnalyticsQueries
    return AnalyticsQueries(*args, **kwargs)


def applications_service(*args, **kwargs):
    from app.modules.applications.application.queries import ApplicationQueries
    from app.modules.applications.application.commands import ApplicationCommands
    queries = ApplicationQueries(*args, **kwargs)
    return _Both(ApplicationCommands(queries, NoTransaction(), *args, **kwargs), queries)


def assistant_service(*args, **kwargs):
    from app.modules.assistant.application.commands import AssistantCommands
    return AssistantCommands(NoTransaction(), *args, **kwargs)


def campus_operations_service(*args, **kwargs):
    from app.modules.campus_operations.application.queries import CampusOperationsQueries
    from app.modules.campus_operations.application.commands import CampusOperationsCommands
    queries = CampusOperationsQueries(*args, **kwargs)
    return _Both(CampusOperationsCommands(queries, NoTransaction(), *args, **kwargs), queries)


def campus_services_service(*args, **kwargs):
    from app.modules.campus_services.application.queries import CampusServicesQueries
    from app.modules.campus_services.application.commands import CampusServicesCommands
    queries = CampusServicesQueries(*args, **kwargs)
    return _Both(CampusServicesCommands(queries, NoTransaction(), *args, **kwargs), queries)


def campus_alumni_service(*args, **kwargs):
    from app.modules.campus_services.application.alumni_queries import CampusAlumniQueries
    from app.modules.campus_services.application.alumni_commands import CampusAlumniCommands
    queries = CampusAlumniQueries(*args, **kwargs)
    return _Both(CampusAlumniCommands(queries, NoTransaction(), *args, **kwargs), queries)


def campus_alerts_service(*args, **kwargs):
    from app.modules.campus_services.application.campus_alerts_queries import CampusAlertsQueries
    return CampusAlertsQueries(*args, **kwargs)


def campus_events_service(*args, **kwargs):
    from app.modules.campus_services.application.event_registration_queries import CampusEventRegistrationQueries
    from app.modules.campus_services.application.event_registration_commands import CampusEventRegistrationCommands
    queries = CampusEventRegistrationQueries(*args, **kwargs)
    return _Both(CampusEventRegistrationCommands(queries, NoTransaction(), *args, **kwargs), queries)


def physical_library_service(*args, **kwargs):
    from app.modules.campus_services.application.physical_library_queries import PhysicalLibraryQueries
    from app.modules.campus_services.application.physical_library_commands import PhysicalLibraryCommands
    queries = PhysicalLibraryQueries(*args, **kwargs)
    return _Both(PhysicalLibraryCommands(queries, NoTransaction(), *args, holds=NoHold(), **kwargs), queries)


def commercial_service(*args, **kwargs):
    from app.modules.commerce.application.commercial_queries import CommercialQueries
    from app.modules.commerce.application.commercial_commands import CommercialCommands
    platform = kwargs.pop('platform', None)
    queries = CommercialQueries(*args, platform=platform, **kwargs)
    return _Both(CommercialCommands(queries, NoTransaction(), *args, **kwargs), queries)


def commerce_service(*args, **kwargs):
    from app.modules.commerce.application.queries import CommerceQueries
    from app.modules.commerce.application.commands import CommerceCommands
    queries = CommerceQueries(*args, **kwargs)
    return _Both(CommerceCommands(queries, NoTransaction(), *args, **kwargs), queries)


def delivery_service(*args, **kwargs):
    from app.modules.delivery.application.queries import DeliveryQueries
    return DeliveryQueries(*args, **kwargs)


def identity_service(*args, **kwargs):
    from app.modules.identity.application.queries import IdentityQueries
    from app.modules.identity.application.commands import IdentityCommands
    queries = IdentityQueries(*args, **kwargs)
    return _Both(IdentityCommands(queries, NoTransaction(), *args, **kwargs), queries)


def institutional_analytics_service(*args, **kwargs):
    from app.modules.institutional_analytics.application.queries import InstitutionalAnalyticsQueries
    from app.modules.institutional_analytics.application.commands import InstitutionalAnalyticsCommands
    queries = InstitutionalAnalyticsQueries(*args, **kwargs)
    return _Both(InstitutionalAnalyticsCommands(queries, NoTransaction(), *args, **kwargs), queries)


def learning_experience_service(*args, **kwargs):
    from app.modules.learning_experience.application.queries import LearningExperienceQueries
    from app.modules.learning_experience.application.commands import LearningExperienceCommands
    queries = LearningExperienceQueries(*args, **kwargs)
    return _Both(LearningExperienceCommands(queries, NoTransaction(), *args, **kwargs), queries)


def payment_gateway_service(*args, **kwargs):
    from app.modules.payment_gateway.application.queries import PaymentGatewayQueries
    from app.modules.payment_gateway.application.commands import PaymentGatewayCommands
    queries = PaymentGatewayQueries(*args, **kwargs)
    return _Both(PaymentGatewayCommands(queries, NoTransaction(), *args, **kwargs), queries)


def pedagogical_intelligence_service(*args, **kwargs):
    from app.modules.pedagogical_intelligence.application.queries import PedagogicalIntelligenceQueries
    from app.modules.pedagogical_intelligence.application.commands import PedagogicalIntelligenceCommands
    queries = PedagogicalIntelligenceQueries(*args, **kwargs)
    return _Both(PedagogicalIntelligenceCommands(queries, NoTransaction(), *args, **kwargs), queries)


def pilot_readiness_service(*args, **kwargs):
    from app.modules.pilot_readiness.application.queries import PilotReadinessQueries
    from app.modules.pilot_readiness.application.commands import PilotReadinessCommands
    queries = PilotReadinessQueries(*args, **kwargs)
    return _Both(PilotReadinessCommands(queries, NoTransaction(), *args, **kwargs), queries)


def planning_service(*args, **kwargs):
    from app.modules.planning.application.queries import PlanningQueries
    return PlanningQueries(*args, **kwargs)


def remediation_service(*args, **kwargs):
    from app.modules.remediation.application.queries import RemediationQueries
    from app.modules.remediation.application.commands import RemediationCommands
    queries = RemediationQueries(*args, **kwargs)
    return _Both(RemediationCommands(queries, NoTransaction(), *args, **kwargs), queries)


def study_planner_service(*args, **kwargs):
    from app.modules.study_orchestration.application.queries import StudyPlannerQueries
    from app.modules.study_orchestration.application.commands import StudyPlannerCommands
    queries = StudyPlannerQueries(*args, **kwargs)
    return _Both(StudyPlannerCommands(queries, NoTransaction(), *args, **kwargs), queries)


def trust_governance_service(*args, **kwargs):
    from app.modules.trust_governance.application.queries import TrustGovernanceQueries
    from app.modules.trust_governance.application.commands import TrustGovernanceCommands
    queries = TrustGovernanceQueries(*args, **kwargs)
    return _Both(TrustGovernanceCommands(queries, NoTransaction(), *args, **kwargs), queries)


def tutor_service(*args, **kwargs):
    from app.modules.tutor.application.commands import TutorCommands
    return TutorCommands(NoTransaction(), *args, **kwargs)
