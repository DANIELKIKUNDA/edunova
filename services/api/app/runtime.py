from __future__ import annotations

from app.modules.campus_operations.infrastructure.read_queries import SqlCalendarAdapter
from app.modules.teaching.infrastructure.read_queries import SqlTeachingSessionReads, SqlTeachingReads
from app.modules.campus.infrastructure.read_queries import SqlCampusReads, SqlCampusPlatformAdapter
from app.modules.identity.infrastructure.read_queries import SqlAccountStatusReads
from app.modules.service_desk.infrastructure.fulfilment import SqlRequestFulfilment
from app.modules.student_records.infrastructure.registration_adapter import SqlCourseRegistrationAdapter
from app.modules.assignments.infrastructure.read_queries import SqlAssignmentReads
from app.modules.knowledge_graph.infrastructure.read_queries import SqlKnowledgeGraphReads
from app.modules.academic_delivery.infrastructure.read_queries import SqlAcademicDeliveryReads
from app.modules.campus_operations.infrastructure.read_queries import SqlAttendanceReads
from app.modules.assessment.infrastructure.read_queries import SqlAssessmentReads
from app.modules.gradebook.infrastructure.read_queries import SqlGradebookReads
from app.modules.assistant.application.commands import AssistantCommands
from app.modules.assistant.domain.model import ModelProfile
from app.modules.assistant.infrastructure.memory import InMemoryAssistantCache, StaticModelCatalog, FakeLlmProvider, CommerceCreditGate
from app.modules.assistant.infrastructure.redis_cache import RedisAssistantCache
from app.modules.assistant.infrastructure.scientific import SympyScientificSolver
from app.modules.assistant.infrastructure.budget import InMemoryDailyAiBudgetGate, RedisDailyAiBudgetGate
from app.modules.assistant.infrastructure.sqlalchemy_knowledge import SqlAlchemyKnowledgeRepository
from app.modules.assistant.infrastructure.provider_config import load_external_ai_providers

from app.modules.sync.application.commands import SyncCommands
from app.modules.sync.application.queries import SyncQueries
from app.modules.sync.infrastructure.sqlalchemy_repo import SqlAlchemySyncRepository
from app.modules.library.application.commands import LibraryCommands
from app.modules.library.application.queries import LibraryQueries
from app.modules.library.infrastructure.sqlalchemy_repo import SqlAlchemyLibraryRepository
from app.modules.library.infrastructure.access import CommerceLibraryAccess, HmacResourceDelivery
from app.modules.delivery.application.queries import DeliveryQueries
from app.modules.delivery.infrastructure.storage import LocalFileDeliveryStorage, S3PresignedDeliveryStorage
from app.modules.engagement.application.commands import EngagementCommands
from app.modules.engagement.application.queries import EngagementQueries
from app.modules.engagement.infrastructure.sqlalchemy_repo import SqlAlchemyEngagementRepository, SqlAlchemyPushRegistry
from app.modules.engagement.infrastructure.push import DisabledPushSender, FirebaseAdminPushSender
from app.modules.analytics.application.queries import AnalyticsQueries

from app.modules.editorial.application.commands import EditorialCommands
from app.modules.editorial.application.queries import EditorialQueries
from app.modules.editorial.infrastructure.sqlalchemy_repo import SqlAlchemyEditorialRepository
from app.modules.editorial.infrastructure.library_projector import LibraryPublicationProjector
from app.modules.editorial.domain.model import EditorialMember, EditorialRole

from app.modules.ingestion.application.commands import IngestionCommands
from app.modules.ingestion.application.queries import IngestionQueries
from app.modules.ingestion.application.preflight import PreflightPolicy, PreflightValidator
from app.modules.ingestion.infrastructure.sqlalchemy_repo import SqlAlchemyIngestionRepository
from app.modules.ingestion.infrastructure.storage import LocalStagingStorage, S3StagingStorage
from app.modules.ingestion.infrastructure.security import DisabledMalwareScanner, ClamAvTcpScanner
from app.modules.ingestion.infrastructure.editorial_bridge import EditorialIngestionBridge
from app.modules.content_factory.application.commands import ContentFactoryCommands
from app.factory_provider_config import load_content_factory_writer
from app.modules.content_factory.infrastructure.study_shelf import LibraryStudyShelf
from app.modules.content_factory.application.queries import ContentFactoryQueries
from app.modules.content_factory.infrastructure.sqlalchemy_repo import SqlAlchemyContentFactoryRepository
from app.modules.publication.application.commands import PublicationCommands
from app.modules.publication.application.queries import PublicationQueries
from app.modules.publication.infrastructure.sqlalchemy_repo import SqlAlchemyPublicationRepository
from app.modules.learning_experience.application.queries import LearningExperienceQueries
from app.modules.learning_experience.application.commands import LearningExperienceCommands
from app.modules.learning_experience.infrastructure.sqlalchemy_repo import SqlAlchemyLearningRepository
from app.modules.adaptive_learning.application.queries import AdaptiveLearningQueries
from app.modules.adaptive_learning.application.commands import AdaptiveLearningCommands
from app.modules.adaptive_learning.infrastructure.sqlalchemy_repo import SqlAlchemyAdaptiveLearningRepository
from app.modules.study_orchestration.application.queries import StudyPlannerQueries
from app.modules.study_orchestration.application.commands import StudyPlannerCommands
from app.modules.study_orchestration.infrastructure.sqlalchemy_repo import SqlAlchemyStudyPlannerRepository
from app.modules.assessment.application.commands import AssessmentCommands
from app.modules.contributions.application.commands import ContributionCommands
from app.modules.contributions.application.queries import ContributionQueries
from app.modules.contributions.infrastructure.sqlalchemy_repo import SqlAlchemyPaperRepository
from app.modules.assessment.application.queries import AssessmentQueries
from app.modules.assessment.infrastructure.sqlalchemy_repo import SqlAlchemyAssessmentRepository
from app.modules.remediation.application.queries import RemediationQueries
from app.modules.remediation.application.commands import RemediationCommands
from app.modules.remediation.infrastructure.sqlalchemy_repo import SqlAlchemyRemediationRepository
from app.modules.knowledge_graph.application.commands import KnowledgeGraphCommands
from app.modules.knowledge_graph.application.queries import KnowledgeGraphQueries
from app.modules.knowledge_graph.application.editorial_commands import EditorialGraphCommands
from app.modules.knowledge_graph.application.editorial_queries import EditorialGraphQueries
from app.modules.knowledge_graph.infrastructure.sqlalchemy_repo import SqlAlchemyKnowledgeGraphRepository
from app.modules.tutor.application.commands import TutorCommands
from app.modules.tutor.application.queries import TutorQueries
from app.modules.tutor.infrastructure.sqlalchemy_repo import SqlAlchemyTutorRepository
from app.modules.campus.application.commands import CampusCommands
from app.modules.campus.application.directory import MemberDirectoryQueries
from app.modules.campus.application.invitations import InvitationCommands, InvitationQueries
from app.modules.campus.application.queries import CampusQueries
from app.modules.campus.infrastructure.invitations_repo import SqlInvitationReads, SqlInvitationStore
from app.modules.campus.infrastructure.sqlalchemy_repo import SqlAlchemyCampusRepository
from app.modules.teaching.application.access import TeachingAccessQueries
from app.modules.teaching.application.commands import TeachingCommands
from app.modules.teaching.application.queries import TeachingQueries
from app.modules.teaching.infrastructure.sqlalchemy_repo import SqlAlchemyTeachingRepository
from app.modules.assignments.application.commands import AssignmentCommands
from app.modules.assignments.application.queries import AssignmentQueries
from app.modules.assignments.infrastructure.sqlalchemy_repo import SqlAlchemyAssignmentRepository
from app.modules.assignments.infrastructure.ai_grading import LlmGradingAssistant, pick_grading_provider
from app.modules.engagement.application.campus_notifier import CampusNotifier
from app.modules.gradebook.application.commands import GradebookCommands
from app.modules.gradebook.application.queries import GradebookQueries
from app.modules.gradebook.application.marks_lists import MarksListCommands, MarksListQueries, MarksListReader
from app.modules.gradebook.infrastructure.marks_files import MarksSpreadsheets
from app.modules.gradebook.infrastructure.sqlalchemy_repo import SqlAlchemyGradebookRepository
from app.modules.campus_services.application.queries import CampusServicesQueries
from app.modules.campus_services.application.commands import CampusServicesCommands
from app.modules.campus_services.application.alumni_queries import CampusAlumniQueries
from app.modules.campus_services.application.alumni_commands import CampusAlumniCommands
from app.modules.campus_services.infrastructure.alumni_repo import SqlCampusAlumniRepository
from app.modules.campus_services.infrastructure.sqlalchemy_repo import SqlCampusServicesRepository
from app.modules.campus_services.application.physical_library_queries import PhysicalLibraryQueries
from app.modules.campus_services.application.physical_library_commands import PhysicalLibraryCommands
from app.modules.campus_services.infrastructure.physical_library_repo import SqlPhysicalLibraryRepository
from app.modules.campus_services.infrastructure.event_registration_repo import SqlCampusEventRegistrationRepository
from app.modules.campus_services.application.event_registration_queries import CampusEventRegistrationQueries
from app.modules.campus_services.application.event_registration_commands import CampusEventRegistrationCommands
from app.modules.campus_services.infrastructure.campus_alerts_repo import SqlCampusAlertsRepository
from app.modules.campus_services.application.campus_alerts_queries import CampusAlertsQueries
from app.modules.campus_operations.application.queries import CampusOperationsQueries
from app.modules.campus_operations.application.commands import CampusOperationsCommands
from app.modules.campus_operations.infrastructure.sqlalchemy_repo import SqlAlchemyCampusOperationsRepository
from app.modules.institutional_analytics.application.queries import InstitutionalAnalyticsQueries
from app.modules.institutional_analytics.application.commands import InstitutionalAnalyticsCommands
from app.modules.institutional_analytics.infrastructure.sqlalchemy_repo import SqlAlchemyInstitutionalAnalyticsRepository
from app.modules.trust_governance.application.queries import TrustGovernanceQueries
from app.modules.trust_governance.application.commands import TrustGovernanceCommands
from app.modules.trust_governance.infrastructure.sqlalchemy_repo import SqlTrustGovernanceRepository
from app.modules.trust_governance.infrastructure.mfa import MfaVault
from app.modules.platform_governance.application.commands import PlatformGovernanceCommands
from app.modules.platform_governance.application.queries import PlatformGovernanceQueries
from app.modules.platform_governance.infrastructure.sqlalchemy_repo import SqlPlatformGovernanceRepository
from app.modules.platform_governance.infrastructure.institution_registry import InstitutionControlRepository
from app.modules.platform_governance.infrastructure.central_operations import CentralOperationsRepository, PlatformSupportTicketRow
from app.modules.academic_catalog.application.commands import AcademicCatalogViewCommands
from app.modules.academic_catalog.application.queries import AcademicCatalogViewQueries
from app.modules.academic_catalog.infrastructure.sqlalchemy_repo import SqlAcademicCatalogRepository
from app.modules.admissions_catalog.application.commands import AdmissionCampaignCommands
from app.modules.admissions_catalog.application.queries import AdmissionCampaignQueries
from app.modules.admissions_catalog.infrastructure.sqlalchemy_repo import SqlAdmissionsCatalogRepository
from app.modules.applications.application.queries import ApplicationQueries
from app.modules.applications.application.commands import ApplicationCommands
from app.modules.applications.infrastructure.sqlalchemy_repo import SqlApplicationRepository
from app.modules.admissions_center.application.queries import AdmissionCenterQueries
from app.modules.admissions_center.application.commands import AdmissionCenterCommands
from app.modules.admissions_center.infrastructure.sqlalchemy_repo import SqlAdmissionReviewRepository
from app.modules.student_records.application.commands import StudentRecordCommands
from app.modules.student_records.application.queries import StudentRecordQueries
from app.modules.student_records.application.student_lists import StudentAccessCommands, StudentListCommands, StudentListQueries, StudentListReader
from app.modules.student_records.infrastructure.list_files import SpreadsheetFiles, render_access_slips
from app.modules.identity.application.claims import AccountClaimCommands, AccountClaimQueries
from app.modules.identity.domain.claims import LIFETIME as CLAIM_LIFETIME
from app.modules.identity.infrastructure.claims_repo import SqlClaimReads, SqlClaimStore
from app.shared.infrastructure.unit_of_work import SessionProvider
from app.modules.campus.application.commands import CampusStudentCommands
from app.modules.academic_catalog.application.access import AcademicCatalogQueries
from app.modules.admissions_center.application.access import AdmissionQueries
from app.modules.student_records.infrastructure.sqlalchemy_repo import SqlStudentRecordRepository
from app.modules.student_finance.application.commands import StudentFinanceCommands
from app.modules.student_finance.application.queries import StudentFinanceQueries
from app.modules.student_finance.infrastructure.sqlalchemy_repo import SqlStudentFinanceRepository
from app.modules.student_finance.infrastructure.receipt_pdf import render_receipt
from app.modules.student_finance.infrastructure.read_queries import SqlStudentBalanceReads
from app.modules.student_overview.application.queries import StudentOverviewQueries
from app.modules.access_control.application.commands import AccessCommands
from app.modules.access_control.application.queries import AccessQueries
from app.modules.access_control.infrastructure.sqlalchemy_repo import SqlAccessRepository
from app.modules.campus_services.infrastructure.read_queries import SqlLateLoanReads
from app.modules.admissions_catalog.infrastructure.read_queries import SqlCampaignReads
from app.modules.admissions_center.infrastructure.read_queries import SqlAdmissionFileReads
from app.modules.applications.infrastructure.read_queries import SqlApplicationReads
from app.modules.daily_work.application.learning import StudentDayQueries
from app.modules.daily_work.application.faculty import FacultyDayQueries
from app.modules.jury.infrastructure.read_queries import SqlJuryProgressReads
from app.modules.daily_work.application.leadership import LeadershipDayQueries
from app.modules.daily_work.application.money import MoneyDayQueries
from app.modules.identity.infrastructure.read_queries import SqlAccountLogins, SqlAccountNames
from app.modules.payment_gateway.infrastructure.read_queries import SqlOnlinePaymentReads
from app.modules.student_finance.infrastructure.read_queries import SqlMoneyDayReads
from app.modules.daily_work.application.queries import DailyWorkQueries
from app.modules.daily_work.application.teaching import TeacherDayQueries
from app.modules.student_success.infrastructure.read_queries import SqlFollowUpReads
from app.modules.student_holds.application.commands import StudentHoldCommands
from app.modules.student_holds.application.queries import StudentHoldQueries
from app.modules.student_holds.infrastructure.sqlalchemy_repo import SqlStudentHoldRepository
from app.modules.student_records.infrastructure.read_queries import SqlStudentFileReads
from app.modules.service_desk.infrastructure.read_queries import SqlStudentRequestReads
from app.modules.official_documents.infrastructure.read_queries import SqlIssuedDocumentReads
from app.modules.payment_gateway.application.queries import PaymentGatewayQueries
from app.modules.payment_gateway.application.commands import PaymentGatewayCommands
from app.modules.payment_gateway.infrastructure.sqlalchemy_repo import SqlPaymentGatewayRepository
from app.modules.placements.application.commands import PlacementCommands
from app.modules.placements.application.queries import PlacementQueries
from app.modules.placements.infrastructure.sqlalchemy_repo import SqlPlacementRepository
from app.modules.research.application.commands import ResearchCommands
from app.modules.research.application.queries import ResearchQueries
from app.modules.research.infrastructure.sqlalchemy_repo import SqlResearchRepository
from app.modules.student_success.application.commands import StudentSuccessCommands
from app.modules.student_success.application.queries import StudentSuccessQueries
from app.modules.student_success.infrastructure.sqlalchemy_repo import SqlSuccessRepository
from app.modules.service_desk.application.commands import ServiceDeskCommands
from app.modules.service_desk.application.queries import ServiceDeskQueries
from app.modules.service_desk.infrastructure.sqlalchemy_repo import SqlServiceDeskRepository
from app.modules.official_documents.infrastructure.sqlalchemy_repo import SqlOfficialDocumentRepository
from app.modules.official_documents.application.commands import OfficialDocumentCommands
from app.modules.official_documents.application.queries import OfficialDocumentQueries
from app.modules.jury.application.commands import JuryCommands
from app.modules.jury.application.queries import JuryQueries
from app.modules.jury.application.retakes import JuryRetakes
from app.modules.jury.application.standings import JuryStandings
from app.modules.student_records.application.next_cycle import NextCycleCommands, NextCycleQueries, NextCycleReader
from app.modules.student_records.application.year_moves import YearMoveCommands, YearMoveQueries, YearMoveReader
from app.modules.graduation.application.commands import GraduationCommands
from app.modules.graduation.application.queries import DegreeRegister, GraduationQueries
from app.modules.graduation.application.reader import GraduationReader
from app.modules.graduation.infrastructure.sqlalchemy_repo import SqlGraduationRepository
from app.modules.official_documents.infrastructure.diploma_pdf import bind_pages, render_diploma
from app.modules.resits.application.access import ResitAccess
from app.modules.resits.application.commands import ResitCommands
from app.modules.resits.application.queries import ResitQueries, ResitsForJury
from app.modules.resits.infrastructure.sqlalchemy_repo import SqlResitRepository
from app.modules.jury.infrastructure.sqlalchemy_repo import SqlJuryRepository
from app.modules.jury.infrastructure.result_pdf import render_grid, render_honours_list
from app.modules.academic_delivery.application.commands import AcademicDeliveryCommands
from app.modules.academic_delivery.application.queries import AcademicDeliveryQueries
from app.modules.academic_delivery.infrastructure.sqlalchemy_repo import SqlAcademicDeliveryRepository
from app.modules.curriculum.application.queries import CurriculumCatalogService
from app.modules.pedagogical_intelligence.infrastructure import SqlObjectiveEvidenceRepository
from app.modules.pedagogical_intelligence.application.queries import PedagogicalIntelligenceQueries
from app.modules.pedagogical_intelligence.application.commands import PedagogicalIntelligenceCommands
import os
from datetime import UTC, datetime

from app.modules.commerce.application.queries import CommerceQueries
from app.modules.commerce.application.commands import CommerceCommands
from app.modules.commerce.domain.model import Money, Plan
from app.modules.commerce.infrastructure.memory import FakeMobileMoneyProvider, StaticPlanCatalog
from app.modules.commerce.infrastructure.sqlalchemy_repo import (
    SqlAlchemyAiWalletRepository,
    SqlAlchemyEntitlementRepository,
    SqlAlchemyPaymentRepository,
    SqlAlchemyReceiptRepository,
    SqlAlchemyWebhookInbox,
    SqlAlchemyCommerceSettlement,
    SqlAlchemyCommercialRepository,
)
from app.modules.commerce.application.commercial_queries import CommercialQueries
from app.modules.commerce.application.commercial_commands import CommercialCommands
from app.modules.identity.application.auth_context import Authenticator
from app.modules.identity.application.queries import IdentityQueries
from app.modules.identity.application.commands import IdentityCommands
from app.modules.identity.infrastructure.security import Argon2PasswordHasher, JwtTokenIssuer
from app.modules.identity.infrastructure.memory import InMemoryVerificationSender, DisabledVerificationSender
from app.modules.identity.infrastructure.sqlalchemy_repo import SqlAlchemyAccountRepository, SqlAlchemySessionRepository, SqlAlchemyRecoveryChallengeRepository
from app.shared.infrastructure.database import Base, build_engine, build_session_factory
from app.shared.infrastructure.audit import SqlAuditSink
from app.shared.config.environment import is_production_like_env, payment_gateway_sandbox_secret, sandbox_payments_enabled
from app.shared.security.rate_limit import InMemoryRateLimiter, RedisRateLimiter
from app.modules.operations.application.health import OperationalHealthService
from app.modules.operations.infrastructure.probes import database_probe, redis_probe
from app.version import __version__


def _now():
    return datetime.now(UTC)


class Runtime:
    def __init__(self) -> None:
        self.env = os.getenv("EDUNOVA_ENV", "development").lower()
        self.production_like = is_production_like_env(self.env)
        self.engine = build_engine()
        self.sessions = SessionProvider(build_session_factory(self.engine))
        self.redis = None
        if self.production_like:
            import redis
            self.redis = redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
            self.rate_limiter = RedisRateLimiter(self.redis)
        else:
            self.rate_limiter = InMemoryRateLimiter()
        # Production schema must be migrated before API rollout; auto-create is dev/test only.
        if not self.production_like:
            import app.modules.commerce.infrastructure.campus_sqlalchemy  # noqa: F401 (registers tables)
            import app.shared.infrastructure.idempotency  # noqa: F401
            Base.metadata.create_all(self.engine)

        self.audit = SqlAuditSink(self.sessions)
        self.operations = OperationalHealthService({"database": database_probe(self.engine), "redis": redis_probe(self.redis)}, version=__version__)
        # LOT 22 — institutional multi-tenant Campus Core.
        self.campus_repo = SqlAlchemyCampusRepository(self.sessions)
        self.campus_queries = CampusQueries(self.campus_repo, _now, audit=self.audit)
        self.member_directory_queries = MemberDirectoryQueries(self.campus_queries, SqlAccountNames(self.sessions))
        self.campus_commands = CampusCommands(self.campus_queries, self.sessions, self.campus_repo, _now, audit=self.audit)
        logins = SqlAccountLogins(self.sessions)
        self.invitation_queries = InvitationQueries(
            self.campus_queries, self.campus_repo, SqlInvitationReads(self.sessions), logins, _now)
        self.invitation_commands = InvitationCommands(
            self.campus_queries, self.sessions, self.campus_repo, SqlInvitationStore(self.sessions), logins, _now,
            audit=self.audit)
        from app.modules.campus.application.access import CampusAccessQueries
        self.campus_access = CampusAccessQueries(self.campus_repo)
        # What each function allows, as every institution sets it.
        self.access_repo = SqlAccessRepository(self.sessions)
        self.access_queries = AccessQueries(self.access_repo, self.campus_access, self._person_name)
        self.access_commands = AccessCommands(self.access_queries, self.sessions, self.access_repo, self.campus_access, _now, self.audit)
        self.campus_access.rights_source = self.campus_queries.rights_source = self.access_queries
        self.student_hold_repo = SqlStudentHoldRepository(self.sessions)
        self.student_hold_queries = StudentHoldQueries(
            self.student_hold_repo, SqlStudentFileReads(self.sessions), SqlStudentBalanceReads(self.sessions),
            SqlLateLoanReads(self.sessions), self.access_queries, _now)
        self.student_hold_commands = StudentHoldCommands(self.student_hold_queries, self.sessions, self.student_hold_repo, _now, self.audit)
        self.academic_catalog_repo = SqlAcademicCatalogRepository(self.sessions)
        self.academic_catalog_queries = AcademicCatalogViewQueries(self.academic_catalog_repo, self.campus_queries, self.campus_access, CurriculumCatalogService(), _now, audit=self.audit)
        self.academic_catalog_commands = AcademicCatalogViewCommands(self.academic_catalog_queries, self.sessions, self.academic_catalog_repo, self.campus_queries, self.campus_access, CurriculumCatalogService(), _now, audit=self.audit)
        self.admissions_catalog_repo = SqlAdmissionsCatalogRepository(self.sessions)
        self.academic_catalog_access = AcademicCatalogQueries(self.academic_catalog_repo)
        self.admission_campaign_commands = AdmissionCampaignCommands(self.admissions_catalog_repo, self.campus_access, self.academic_catalog_access, _now, audit=self.audit)
        self.admission_campaign_queries = AdmissionCampaignQueries(self.admissions_catalog_repo, self.campus_access, self.academic_catalog_access, _now)
        self.teaching_repo = SqlAlchemyTeachingRepository(self.sessions)
        self.teaching_queries = TeachingQueries(self.teaching_repo, self.campus_access, _now, audit=self.audit)
        self.teaching_commands = TeachingCommands(self.teaching_queries, self.sessions, self.teaching_repo, self.campus_access, _now, audit=self.audit)
        self.assignment_repo = SqlAlchemyAssignmentRepository(self.sessions)
        self.assignments_queries = AssignmentQueries(self.assignment_repo, self.campus_access, self.teaching_repo, _now, audit=self.audit)
        self.assignments_commands = AssignmentCommands(self.assignments_queries, self.sessions, self.assignment_repo, self.campus_access, self.teaching_repo, _now, audit=self.audit)
        self.gradebook_repo = SqlAlchemyGradebookRepository(self.sessions)
        self.gradebook_commands = GradebookCommands(self.gradebook_repo, self.campus_access, self.teaching_repo, self.assignment_repo, self.sessions, _now, audit=self.audit)
        self.gradebook_queries = GradebookQueries(self.gradebook_repo, self.gradebook_commands.access, self.student_hold_queries)
        self.campus_services_repo = SqlCampusServicesRepository(self.sessions, SqlCalendarAdapter(self.sessions), SqlTeachingSessionReads(self.sessions))
        self.campus_services_queries = CampusServicesQueries(self.campus_services_repo, self.campus_access, _now, audit=self.audit)
        self.campus_services_commands = CampusServicesCommands(self.campus_services_queries, self.sessions, self.campus_services_repo, self.campus_access, _now, audit=self.audit)
        self.campus_alumni_queries = CampusAlumniQueries(SqlCampusAlumniRepository(self.sessions), self.campus_access, _now, audit=self.audit)
        self.campus_alumni_commands = CampusAlumniCommands(self.campus_alumni_queries, self.sessions, SqlCampusAlumniRepository(self.sessions), self.campus_access, _now, audit=self.audit)
        self.physical_library_repo = SqlPhysicalLibraryRepository(self.sessions)
        self.physical_library_queries = PhysicalLibraryQueries(self.physical_library_repo, self.campus_access, _now, audit=self.audit)
        self.physical_library_commands = PhysicalLibraryCommands(self.physical_library_queries, self.sessions, self.physical_library_repo, self.campus_access, _now, self.student_hold_queries, audit=self.audit)
        self.campus_operations_repo = SqlAlchemyCampusOperationsRepository(self.sessions)
        attendance_secret = os.getenv('ATTENDANCE_QR_SECRET')
        if self.production_like and not attendance_secret:
            raise RuntimeError('ATTENDANCE_QR_SECRET is mandatory in production')
        proximity_secret = os.getenv('ATTENDANCE_PROXIMITY_SECRET')
        if self.production_like and not proximity_secret:
            raise RuntimeError('ATTENDANCE_PROXIMITY_SECRET is mandatory in production')
        self.campus_operations_queries = CampusOperationsQueries(self.campus_operations_repo, self.campus_access, self.teaching_repo, _now, audit=self.audit, secret=attendance_secret, proximity_secret=proximity_secret)
        self.campus_operations_commands = CampusOperationsCommands(self.campus_operations_queries, self.sessions, self.campus_operations_repo, self.campus_access, self.teaching_repo, _now, audit=self.audit, secret=attendance_secret, proximity_secret=proximity_secret)
        self.campus_event_registration_repo = SqlCampusEventRegistrationRepository(self.sessions, SqlCalendarAdapter(self.sessions))
        self.campus_events_queries = CampusEventRegistrationQueries(self.campus_event_registration_repo, self.campus_services_queries, self.campus_operations_queries, _now, audit=self.audit)
        self.campus_events_commands = CampusEventRegistrationCommands(self.campus_events_queries, self.sessions, self.campus_event_registration_repo, self.campus_services_queries, self.campus_operations_queries, _now, audit=self.audit)
        self.campus_alerts_queries = CampusAlertsQueries(SqlCampusAlertsRepository(self.sessions, SqlCalendarAdapter(self.sessions)), self.campus_services_queries, _now)
        self.institutional_analytics_repo = SqlAlchemyInstitutionalAnalyticsRepository(self.sessions, SqlCampusReads(self.sessions), SqlTeachingReads(self.sessions), SqlAssignmentReads(self.sessions), SqlGradebookReads(self.sessions), SqlAttendanceReads(self.sessions), SqlAssessmentReads(self.sessions), SqlKnowledgeGraphReads(self.sessions))
        self.institutional_analytics_queries = InstitutionalAnalyticsQueries(self.institutional_analytics_repo, self.campus_access, self.teaching_repo, audit=self.audit)
        self.institutional_analytics_commands = InstitutionalAnalyticsCommands(self.institutional_analytics_queries, self.sessions, self.institutional_analytics_repo, self.campus_access, self.teaching_repo, audit=self.audit)
        self.trust_governance_repo = SqlTrustGovernanceRepository(self.sessions)
        mfa_key = os.getenv('MFA_ENCRYPTION_KEY')
        if self.production_like and not mfa_key:
            raise RuntimeError('MFA_ENCRYPTION_KEY is mandatory in production')
        self.mfa_vault = MfaVault(mfa_key or 'development-mfa-key-change-me-32-characters')
        self.trust_governance_queries = TrustGovernanceQueries(self.trust_governance_repo, _now, self.mfa_vault)
        self.trust_governance_commands = TrustGovernanceCommands(self.trust_governance_queries, self.sessions, self.trust_governance_repo, _now, self.mfa_vault)
        self.platform_governance_repo = SqlPlatformGovernanceRepository(self.sessions)
        self.platform_institution_controls = InstitutionControlRepository(self.sessions, SqlCampusPlatformAdapter(self.sessions))
        self.platform_central_operations = CentralOperationsRepository(self.sessions, SqlCampusPlatformAdapter(self.sessions), SqlAccountStatusReads())
        self.platform_governance_queries = PlatformGovernanceQueries(self.platform_governance_repo, _now, audit=self.audit)
        self.platform_governance_commands = PlatformGovernanceCommands(self.platform_governance_queries, self.sessions, self.platform_governance_repo, _now, audit=self.audit)
        platform_owner = os.getenv('PLATFORM_OWNER_ACCOUNT_ID')
        if platform_owner:
            self.platform_governance_commands.bootstrap_owner(platform_owner)
        self.tutor_repo = SqlAlchemyTutorRepository(self.sessions)
        self.tutor_queries = TutorQueries(self.tutor_repo)
        self.tutor_commands = TutorCommands(self.sessions, self.tutor_repo, _now)
        self.accounts = SqlAlchemyAccountRepository(self.sessions)
        self.refresh_sessions = SqlAlchemySessionRepository(self.sessions)
        self.password_hasher = Argon2PasswordHasher()
        self.recovery_challenges = SqlAlchemyRecoveryChallengeRepository(self.sessions)
        self.verification_sender = InMemoryVerificationSender() if self.env in {"development", "test"} else DisabledVerificationSender()
        secret = os.getenv("JWT_SECRET")
        if not secret and self.production_like:
            raise RuntimeError("JWT_SECRET is mandatory in production")
        secret = secret or "development-secret-change-me-32-characters-minimum"
        self.token_issuer = JwtTokenIssuer(secret=secret)
        self.identity_queries = IdentityQueries(accounts=self.accounts, sessions=self.refresh_sessions, hasher=self.password_hasher, tokens=self.token_issuer, now=_now, recovery=self.recovery_challenges, verification_sender=self.verification_sender)
        self.identity_commands = IdentityCommands(self.identity_queries, self.sessions, accounts=self.accounts, sessions=self.refresh_sessions, hasher=self.password_hasher, tokens=self.token_issuer, now=_now, recovery=self.recovery_challenges, verification_sender=self.verification_sender)
        self.account_claim_queries = AccountClaimQueries(self.accounts, SqlClaimReads(self.sessions), _now)
        self.account_claim_commands = AccountClaimCommands(self.sessions, self.accounts, SqlClaimStore(self.sessions), self.password_hasher, _now)
        self.authenticator = Authenticator(accounts=self.accounts, tokens=self.token_issuer)

        self.payments = SqlAlchemyPaymentRepository(self.sessions)
        self.entitlements = SqlAlchemyEntitlementRepository(self.sessions)
        self.ai_wallets = SqlAlchemyAiWalletRepository(self.sessions)
        self.receipts = SqlAlchemyReceiptRepository(self.sessions)
        self.webhook_inbox = SqlAlchemyWebhookInbox(self.sessions)
        self.commerce_settlement = SqlAlchemyCommerceSettlement(self.sessions)
        self.commercial_repo = SqlAlchemyCommercialRepository(self.sessions)
        self.commercial_queries = CommercialQueries(self.commercial_repo, self.campus_access, _now, audit=self.audit, platform=self.platform_governance_queries)
        self.commercial_commands = CommercialCommands(self.commercial_queries, self.sessions, self.commercial_repo, self.campus_access, _now, audit=self.audit)
        from app.modules.commerce.application.campus_offers import CampusOfferService
        from app.modules.commerce.infrastructure.campus_sqlalchemy import SqlAlchemyCampusCheckoutUnitOfWork, SqlAlchemyCampusOfferRepository
        self.campus_offers = CampusOfferService(SqlAlchemyCampusOfferRepository(self.sessions), self.platform_governance_queries, _now)
        from app.modules.commerce.application.campus_paid_checkout import CampusPaidCheckoutService
        self.campus_paid = CampusPaidCheckoutService(SqlAlchemyCampusCheckoutUnitOfWork(self.sessions), self.commercial_queries, {}, _now)

        price = int(os.getenv("PREMIUM_PRICE_CDF", "3000"))
        ai_credits = int(os.getenv("PREMIUM_AI_CREDITS", "25"))
        products = [Plan(code="premium-30d", name="Premium", price=Money(price), kind="subscription", duration_days=30, included_ai_credits=ai_credits, max_personal_documents=100, offline_enabled=True)]
        pack10_price = int(os.getenv("AI_PACK_10_PRICE_CDF", "0"))
        pack25_price = int(os.getenv("AI_PACK_25_PRICE_CDF", "0"))
        if pack10_price > 0:
            products.append(Plan(code="ai-pack-10", name="Pack IA 10", price=Money(pack10_price), kind="ai_pack", duration_days=0, included_ai_credits=10, max_personal_documents=0, offline_enabled=False))
        if pack25_price > 0:
            products.append(Plan(code="ai-pack-25", name="Pack IA 25", price=Money(pack25_price), kind="ai_pack", duration_days=0, included_ai_credits=25, max_personal_documents=0, offline_enabled=False))
        self.catalog = StaticPlanCatalog(products)
        sandbox = FakeMobileMoneyProvider()
        payment_mode = os.getenv("PAYMENT_PROVIDER", "disabled")
        self.payment_providers = (
            {sandbox.name: sandbox}
            if sandbox_payments_enabled(self.env, payment_mode)
            else {}
        )
        self.campus_paid.providers = self.payment_providers
        self.commerce_queries = CommerceQueries(payments=self.payments, entitlements=self.entitlements, wallets=self.ai_wallets, receipts=self.receipts, inbox=self.webhook_inbox, catalog=self.catalog, providers=self.payment_providers, settlement=self.commerce_settlement, now=_now)
        self.commerce_commands = CommerceCommands(self.commerce_queries, self.sessions, payments=self.payments, entitlements=self.entitlements, wallets=self.ai_wallets, receipts=self.receipts, inbox=self.webhook_inbox, catalog=self.catalog, providers=self.payment_providers, settlement=self.commerce_settlement, now=_now)

        # LOT 6 — Assistant/RAG. Shared-course knowledge is server-side; personal
        # document context is supplied ephemerally by the client and never indexed here.
        self.knowledge = SqlAlchemyKnowledgeRepository(self.sessions)
        self.assistant_cache = RedisAssistantCache(self.redis) if self.redis is not None else InMemoryAssistantCache()
        profiles = []
        providers = {}
        if self.env in {"development", "test"}:
            flash = FakeLlmProvider("sandbox-ai", "flash")
            reasoning = FakeLlmProvider("sandbox-ai", "reasoning")
            providers[(flash.name, flash.model)] = flash
            providers[(reasoning.name, reasoning.model)] = reasoning
            profiles = [
                ModelProfile(provider="sandbox-ai",model="flash",quality_tier=1,cost_units=1,max_context_tokens=8000,capabilities=frozenset({"chat"})),
                ModelProfile(provider="sandbox-ai",model="reasoning",quality_tier=2,cost_units=2,max_context_tokens=16000,capabilities=frozenset({"chat","reasoning","high_reliability"})),
            ]
        else:
            providers, loaded_profiles = load_external_ai_providers()
            profiles.extend(loaded_profiles)
        self.assistant_models = StaticModelCatalog(tuple(profiles))
        if self.production_like:
            daily_budget = int(os.getenv("AI_DAILY_CREDIT_BUDGET", "0"))
            self.assistant_global_budget = RedisDailyAiBudgetGate(self.redis, daily_limit_units=daily_budget) if daily_budget > 0 else RedisDailyAiBudgetGate(self.redis, daily_limit_units=0)
            allow_personal_remote = os.getenv("AI_ALLOW_PERSONAL_DOCUMENTS", "false").strip().lower() in {"1", "true", "yes"}
        else:
            self.assistant_global_budget = InMemoryDailyAiBudgetGate()
            allow_personal_remote = True
        self.assistant_personal_documents_allowed = allow_personal_remote
        self.assistant_commands = AssistantCommands(self.sessions, retriever=self.knowledge, providers=providers, models=self.assistant_models, cache=self.assistant_cache, credits=CommerceCreditGate(self.commerce_commands), scientific_solver=SympyScientificSolver(), global_budget=self.assistant_global_budget, allow_personal_remote=allow_personal_remote)


        # LOT 7 — lightweight cloud synchronization and shared EduNova library.
        self.sync_repository = SqlAlchemySyncRepository(self.sessions)
        self.sync_queries = SyncQueries(self.sync_repository, now=_now)
        self.sync_commands = SyncCommands(self.sync_queries, self.sessions, self.sync_repository, now=_now)
        self.library_repository = SqlAlchemyLibraryRepository(self.sessions)
        delivery_secret = os.getenv("RESOURCE_DELIVERY_SECRET")
        if not delivery_secret and self.production_like:
            raise RuntimeError("RESOURCE_DELIVERY_SECRET is mandatory in production")
        delivery_secret = delivery_secret or "development-resource-secret-change-me"
        self.library_access = CommerceLibraryAccess(self.commerce_queries)
        self.resource_delivery = HmacResourceDelivery(delivery_secret)
        self.library_queries = LibraryQueries(repository=self.library_repository, access=self.library_access, delivery=self.resource_delivery)
        self.library_commands = LibraryCommands(self.library_queries, self.sessions, repository=self.library_repository, access=self.library_access, delivery=self.resource_delivery)

        # LOT 8 — object delivery. Production prefers direct short-lived S3/R2 URLs
        # so the small VPS never becomes the bandwidth bottleneck. Development/test
        # use an app-owned local object root with real HTTP Range support.
        if self.production_like:
            storage_backend = os.getenv("CONTENT_STORAGE_BACKEND", "s3").strip().lower()
            if storage_backend != "s3":
                raise RuntimeError("CONTENT_STORAGE_BACKEND must be s3 in production")
            bucket = os.getenv("CONTENT_STORAGE_BUCKET")
            if not bucket:
                raise RuntimeError("CONTENT_STORAGE_BUCKET is mandatory in production")
            self.delivery_storage = S3PresignedDeliveryStorage(
                bucket=bucket,
                endpoint_url=os.getenv("CONTENT_STORAGE_ENDPOINT"),
                region=os.getenv("CONTENT_STORAGE_REGION"),
            )
        else:
            self.delivery_storage = LocalFileDeliveryStorage(os.getenv("CONTENT_STORAGE_LOCAL_ROOT", "/tmp/edunova-content"))
        self.delivery_queries = DeliveryQueries(library_repository=self.library_repository, library_access=self.library_access, token_verifier=self.resource_delivery, storage=self.delivery_storage, now=_now)

        # LOT 9 — engagement and notification policy. Personal reminders stay local
        # on the device; this server module stores preferences, push registrations
        # and lightweight engagement aggregates only.
        self.engagement_repository = SqlAlchemyEngagementRepository(self.sessions)
        self.push_registry = SqlAlchemyPushRegistry(self.sessions)
        push_sender = FirebaseAdminPushSender() if self.production_like and os.getenv("FCM_ENABLED", "false").lower() in {"1","true","yes"} else None

        # LOT 10 — deterministic learning analytics and recommendations.
        # No LLM is required; the engine consumes aggregate learning signals only.
        self.analytics_queries = AnalyticsQueries()
        self.engagement_queries = EngagementQueries(self.engagement_repository, self.push_registry, now=_now, push_sender=push_sender)
        self.engagement_commands = EngagementCommands(self.engagement_queries, self.sessions, self.engagement_repository, self.push_registry, now=_now, push_sender=push_sender)
        self.campus_operations_queries.engagement = self.campus_operations_commands.engagement = self.engagement_commands

        # LOT 11 — private editorial back-office. These are EduNova internal roles,
        # never university roles. Production owner bootstrap is explicit by account id.
        self.editorial_repository = SqlAlchemyEditorialRepository(self.sessions)
        self.editorial_queries = EditorialQueries(self.editorial_repository, audit=self.audit, now=_now)
        self.editorial_commands = EditorialCommands(self.editorial_queries, self.sessions, self.editorial_repository, audit=self.audit, projector=LibraryPublicationProjector(self.library_repository), now=_now)
        owner_id = os.getenv("EDITORIAL_OWNER_ACCOUNT_ID")
        if owner_id and self.editorial_repository.get_member(owner_id) is None:
            self.editorial_repository.save_member(EditorialMember(account_id=owner_id, role=EditorialRole.OWNER, active=True))

        # LOT 12 — industrial content ingestion. API only stages and schedules work;
        # OCR/extraction runs in a dedicated worker with DB leases and heartbeats.
        self.ingestion_repository = SqlAlchemyIngestionRepository(self.sessions)
        if self.production_like:
            bucket = os.getenv("INGESTION_STORAGE_BUCKET") or os.getenv("CONTENT_STORAGE_BUCKET")
            if not bucket:
                raise RuntimeError("INGESTION_STORAGE_BUCKET is mandatory in production")
            self.ingestion_storage = S3StagingStorage(
                bucket=bucket, endpoint_url=os.getenv("CONTENT_STORAGE_ENDPOINT"),
                region=os.getenv("CONTENT_STORAGE_REGION"), prefix=os.getenv("INGESTION_STORAGE_PREFIX", "ingestion")
            )
            self.ingestion_scanner = ClamAvTcpScanner(
                host=os.getenv("CLAMAV_HOST", "clamav"),
                port=int(os.getenv("CLAMAV_PORT", "3310")),
                timeout_seconds=float(os.getenv("CLAMAV_TIMEOUT_SECONDS", "30")),
            )
        else:
            self.ingestion_storage = LocalStagingStorage(os.getenv("INGESTION_STAGING_DIR", "/tmp/edunova-ingestion"))
            self.ingestion_scanner = DisabledMalwareScanner()
        self.application_repo = SqlApplicationRepository(self.sessions)
        self.applications_queries = ApplicationQueries(self.application_repo, self.admissions_catalog_repo, self.campus_repo, self.ingestion_storage, _now, audit=self.audit, scanner=self.ingestion_scanner)
        self.applications_commands = ApplicationCommands(self.applications_queries, self.sessions, self.application_repo, self.admissions_catalog_repo, self.campus_repo, self.ingestion_storage, _now, audit=self.audit, scanner=self.ingestion_scanner)
        self.admission_review_repo = SqlAdmissionReviewRepository(self.sessions)
        self.admission_center_queries = AdmissionCenterQueries(self.admission_review_repo, self.applications_queries, self.campus_queries, _now, audit=self.audit)
        self.admission_center_commands = AdmissionCenterCommands(self.admission_center_queries, self.sessions, self.admission_review_repo, self.applications_queries, self.campus_queries, _now, audit=self.audit)
        self.admission_center_queries.catalog = self.admission_center_commands.catalog = self.admissions_catalog_repo
        self.admission_center_commands.application_commands = self.applications_commands
        self.applications_commands.admission_final = self.admission_center_queries.is_application_final
        self.student_record_repo = SqlStudentRecordRepository(self.sessions)
        self.academic_delivery_repo = SqlAcademicDeliveryRepository(self.sessions, SqlCourseRegistrationAdapter(self.sessions))
        self.academic_delivery_queries = AcademicDeliveryQueries(self.academic_delivery_repo, self.campus_access, self.teaching_repo, self.academic_catalog_repo, self.student_record_repo, _now, audit=self.audit)
        self.academic_delivery_commands = AcademicDeliveryCommands(self.academic_delivery_queries, self.sessions, self.academic_delivery_repo, self.campus_access, self.teaching_repo, self.academic_catalog_repo, self.student_record_repo, _now, audit=self.audit)
        self.placement_repo = SqlPlacementRepository(self.sessions)
        self.placements_queries = PlacementQueries(self.placement_repo,self.campus_access,self.student_record_repo)
        self.placements_commands = PlacementCommands(self.placement_repo,self.placements_queries,self.campus_access,self.student_record_repo,self.sessions,_now,audit=self.audit)
        self.research_repo = SqlResearchRepository(self.sessions)
        self.research_queries = ResearchQueries(self.research_repo,self.campus_access,self.student_record_repo)
        self.research_commands = ResearchCommands(self.research_repo,self.research_queries,self.campus_access,self.student_record_repo,self.sessions,_now,audit=self.audit)
        self.student_success_repo = SqlSuccessRepository(self.sessions, SqlAcademicDeliveryReads(self.sessions), SqlAttendanceReads(self.sessions))
        self.student_success_queries = StudentSuccessQueries(self.student_success_repo, self.campus_access, self.student_record_repo, _now, SqlTeachingReads(self.sessions))
        self.student_success_commands = StudentSuccessCommands(self.student_success_queries, self.sessions, self.student_success_repo, self.campus_access, self.student_record_repo, _now)
        self.pedagogical_intelligence_repo = SqlObjectiveEvidenceRepository(self.sessions, SqlAcademicDeliveryReads(self.sessions), SqlAttendanceReads(self.sessions), SqlAssessmentReads(self.sessions), SqlGradebookReads(self.sessions))
        self.pedagogical_intelligence_queries = PedagogicalIntelligenceQueries(self.pedagogical_intelligence_repo, self.campus_access, TeachingAccessQueries(self.teaching_repo, self.teaching_queries))
        self.pedagogical_intelligence_commands = PedagogicalIntelligenceCommands(self.pedagogical_intelligence_queries, self.sessions, self.pedagogical_intelligence_repo, self.campus_access, TeachingAccessQueries(self.teaching_repo, self.teaching_queries))
        self.service_desk_repo = SqlServiceDeskRepository(self.sessions)
        self.service_desk_queries = ServiceDeskQueries(self.service_desk_repo,self.campus_access,self.student_record_repo,self.access_queries)
        self.service_desk_commands = ServiceDeskCommands(self.service_desk_repo,self.service_desk_queries,self.campus_access,self.student_record_repo,self.sessions,_now,audit=self.audit)
        self.graduation_repo = SqlGraduationRepository(self.sessions)
        self.official_document_repo = SqlOfficialDocumentRepository(self.sessions, SqlRequestFulfilment())
        self.jury_repo = SqlJuryRepository(self.sessions)
        self.official_documents_queries = OfficialDocumentQueries(self.official_document_repo, self.service_desk_queries, self.campus_access, self.student_record_repo, _now, self.access_queries, bind=bind_pages, audit=self.audit, academic_delivery_repo=self.academic_delivery_repo)
        self.official_documents_commands = OfficialDocumentCommands(self.official_documents_queries, self.sessions, self.official_document_repo, self.service_desk_queries, self.campus_access, self.student_record_repo, _now, self.student_hold_queries, DegreeRegister(self.graduation_repo), render_diploma, audit=self.audit, academic_delivery_repo=self.academic_delivery_repo)
        self.resit_repo = SqlResitRepository(self.sessions)
        resits_for_jury = ResitsForJury(self.resit_repo)
        self.jury_commands = JuryCommands(self.jury_repo,self.campus_access,self.student_record_repo,self.sessions,_now,audit=self.audit,academic=self.academic_catalog_repo,results=SqlAcademicDeliveryReads(self.sessions),resits=resits_for_jury)
        self.jury_queries = JuryQueries(self.jury_repo,self.campus_access,self.student_record_repo,self.academic_catalog_repo,results=SqlAcademicDeliveryReads(self.sessions),holds=self.student_hold_queries,renderers={'grille':render_grid,'palmares':render_honours_list},resits=resits_for_jury)
        self.gradebook_commands.delivery = self.academic_delivery_commands
        self.campus_operations_queries.delivery = self.campus_operations_commands.delivery = self.academic_delivery_queries
        standings = JuryStandings(self.jury_repo, self.student_record_repo, self.academic_catalog_repo, SqlAcademicDeliveryReads(self.sessions), self.campus_access, resits_for_jury)
        self.student_record_commands = StudentRecordCommands(
            self.student_record_repo, self.campus_access, CampusStudentCommands(self.campus_queries, self.campus_commands, _now),
            AdmissionQueries(self.admission_review_repo, self.applications_queries, self.admissions_catalog_repo),
            self.academic_catalog_access, self.sessions, _now, self.access_queries, self.student_hold_queries, audit=self.audit, standings=standings)
        self.student_record_queries = StudentRecordQueries(self.student_record_repo, self.campus_access, self.access_queries, self.account_claim_queries)
        move_reader = YearMoveReader(self.student_record_repo, self.campus_access, self.academic_catalog_access, self.access_queries, standings, self.student_hold_queries)
        self.year_move_queries = YearMoveQueries(move_reader)
        self.year_move_commands = YearMoveCommands(move_reader, self.student_record_commands, self.sessions)
        cycle_reader = NextCycleReader(self.student_record_repo, self.campus_access, self.academic_catalog_access, self.access_queries, standings, _now)
        self.next_cycle_queries = NextCycleQueries(cycle_reader, DegreeRegister(self.graduation_repo))
        self.next_cycle_commands = NextCycleCommands(cycle_reader, self.student_record_commands, self.student_hold_queries, self.sessions)
        graduation_reader = GraduationReader(self.graduation_repo, self.student_record_repo, self.campus_access, self.academic_catalog_access, self.access_queries, standings, _now)
        self.graduation_queries = GraduationQueries(graduation_reader, self.graduation_repo, SqlIssuedDocumentReads(self.sessions))
        self.graduation_commands = GraduationCommands(graduation_reader, self.graduation_repo, self.student_record_commands, self.official_documents_commands, self.sessions, _now, audit=self.audit)
        list_reader = StudentListReader(self.student_record_repo, self.campus_access, self.academic_catalog_access,
                                        self.access_queries, SpreadsheetFiles(), _now)
        self.student_list_queries = StudentListQueries(list_reader)
        self.student_list_commands = StudentListCommands(
            list_reader, self.student_record_commands, self.account_claim_commands, self.sessions)
        self.student_access_commands = StudentAccessCommands(
            self.student_record_repo, self.campus_access, self.access_queries, self.account_claim_commands, self.sessions,
            audit=self.audit)
        self.access_slips = lambda institution, issued, now: render_access_slips(institution, issued, now + CLAIM_LIFETIME)

        # TP and course documents end to end: files in the staging storage (virus
        # scanned in production), students told at once, names shown to teachers.
        self.campus_notifier = CampusNotifier(self.engagement_commands, _now)
        for service in (self.assignments_queries, self.assignments_commands, self.teaching_queries, self.teaching_commands):
            service.storage = self.ingestion_storage
            service.scanner = self.ingestion_scanner
            service.notifier = self.campus_notifier
        def _campus_person(institution_id: str, account_id: str) -> dict:
            record = self.student_record_repo.by_account(institution_id, account_id)
            if record:
                name = f"{record.given_names} {record.family_name}".strip()
                return {"display_name": name, "matricule": record.matricule}
            account = self.accounts.get(account_id)
            return {"display_name": account.display_name if account else None, "matricule": None}
        self.assignments_queries.people = self.assignments_commands.people = _campus_person
        self.admission_center_queries.people = _campus_person
        self.teaching_queries.people = self.gradebook_queries.people = self.campus_operations_queries.people = self.jury_queries.people = _campus_person
        resit_access = ResitAccess(self.campus_access, self.teaching_repo)
        retakes = JuryRetakes(self.jury_repo, self.student_record_repo, self.academic_catalog_repo, SqlAcademicDeliveryReads(self.sessions))
        self.resit_queries = ResitQueries(self.resit_repo, resit_access, retakes, self.student_record_repo, self.student_hold_queries, _campus_person)
        self.resit_commands = ResitCommands(self.resit_repo, resit_access, retakes, self.academic_delivery_commands, self.sessions, _now, audit=self.audit)
        marks_reader = MarksListReader(self.gradebook_repo, self.gradebook_commands.access, _campus_person, MarksSpreadsheets())
        self.marks_list_queries = MarksListQueries(marks_reader)
        self.marks_list_commands = MarksListCommands(marks_reader, self.gradebook_commands, self.sessions)
        # AI grading help sends a student's answer to the AI provider when a teacher
        # asks. Outside development/test the institution must switch it on.
        ai_grading_on = self.env in {"development", "test"} or os.getenv("ASSIGNMENT_AI_GRADING_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
        grading_provider = pick_grading_provider(providers, profiles) if ai_grading_on else None
        self.assignments_commands.ai_grader = LlmGradingAssistant(grading_provider) if grading_provider else None
        self.student_finance_repo = SqlStudentFinanceRepository(self.sessions)
        self.student_finance_commands = StudentFinanceCommands(self.student_finance_repo, self.campus_queries, self.campus_access, self.student_record_repo, self.sessions, _now, self.access_queries, audit=self.audit)
        self.student_finance_queries = StudentFinanceQueries(self.student_finance_repo, self.campus_queries, self.student_record_repo, _now, self.access_queries, render_receipt)
        self.student_overview_queries = StudentOverviewQueries(
            self.campus_access, SqlStudentFileReads(self.sessions), SqlAcademicDeliveryReads(self.sessions),
            SqlAttendanceReads(self.sessions), SqlStudentBalanceReads(self.sessions),
            SqlStudentRequestReads(self.sessions), SqlIssuedDocumentReads(self.sessions), _now,
            self.access_queries, self.student_hold_queries)
        self.daily_work_queries = DailyWorkQueries(
            self.campus_access, SqlApplicationReads(self.sessions), SqlAdmissionFileReads(self.sessions),
            SqlCampaignReads(self.sessions), SqlStudentRequestReads(self.sessions), SqlStudentFileReads(self.sessions),
            SqlFollowUpReads(self.sessions), self.access_queries, _now, TeacherDayQueries(
                self.campus_access, SqlTeachingReads(self.sessions), SqlAssignmentReads(self.sessions),
                SqlGradebookReads(self.sessions), SqlAttendanceReads(self.sessions)), StudentDayQueries(
                self.campus_access, SqlTeachingReads(self.sessions), SqlAssignmentReads(self.sessions),
                SqlGradebookReads(self.sessions), SqlAcademicDeliveryReads(self.sessions),
                self.student_overview_queries), MoneyDayQueries(
                self.campus_access, SqlMoneyDayReads(self.sessions), SqlOnlinePaymentReads(self.sessions),
                SqlStudentFileReads(self.sessions), SqlAccountNames(self.sessions)), FacultyDayQueries(
                self.campus_access, SqlTeachingReads(self.sessions), SqlGradebookReads(self.sessions),
                SqlJuryProgressReads(self.sessions), SqlAccountNames(self.sessions)), LeadershipDayQueries(
                self.campus_access, SqlStudentFileReads(self.sessions), SqlApplicationReads(self.sessions),
                SqlAdmissionFileReads(self.sessions), SqlCampaignReads(self.sessions),
                SqlTeachingReads(self.sessions), SqlMoneyDayReads(self.sessions)))
        self.payment_gateway_repo = SqlPaymentGatewayRepository(self.sessions)
        # The sandbox provider can settle student fees: never in production, explicit and
        # strongly keyed in staging/preproduction, default key only in development/test.
        gateway_sandbox_secret = payment_gateway_sandbox_secret(self.env, payment_mode, os.getenv("PAYMENT_SANDBOX_SECRET"))
        gateway_secrets = {"sandbox": gateway_sandbox_secret} if gateway_sandbox_secret else {}
        self.payment_gateway_queries = PaymentGatewayQueries(self.payment_gateway_repo, self.student_finance_commands, self.student_finance_queries, self.student_record_repo, self.campus_queries, _now, audit=self.audit, secrets=gateway_secrets)
        self.payment_gateway_commands = PaymentGatewayCommands(self.payment_gateway_queries, self.sessions, self.payment_gateway_repo, self.student_finance_commands, self.student_finance_queries, self.student_record_repo, self.campus_queries, _now, audit=self.audit, secrets=gateway_secrets)

        ingestion_actor = os.getenv("INGESTION_SYSTEM_ACCOUNT_ID") or None
        if ingestion_actor and self.editorial_repository.get_member(ingestion_actor) is None:
            self.editorial_repository.save_member(EditorialMember(account_id=ingestion_actor, role=EditorialRole.EDITOR, active=True))
        from app.modules.document_engine.infrastructure.pipeline_factory import build_document_pipeline
        self.ingestion_queries = IngestionQueries(
            repository=self.ingestion_repository, storage=self.ingestion_storage, editorial=self.editorial_queries,
            now=_now, audit=self.audit, sla_pending_minutes=int(os.getenv("INGESTION_PENDING_SLA_MINUTES", "30")),
        )
        self.ingestion_commands = IngestionCommands(
            self.ingestion_queries, self.sessions,
            pipeline_factory=build_document_pipeline,
            repository=self.ingestion_repository, storage=self.ingestion_storage, scanner=self.ingestion_scanner,
            preflight=PreflightValidator(PreflightPolicy(
                max_file_bytes=int(os.getenv("INGESTION_MAX_FILE_BYTES", str(80 * 1024 * 1024))),
                max_pdf_pages=int(os.getenv("INGESTION_MAX_PDF_PAGES", "600")),
                max_image_pixels=int(os.getenv("INGESTION_MAX_IMAGE_PIXELS", "70000000")),
            )),
            editorial_bridge=EditorialIngestionBridge(self.editorial_queries, self.editorial_commands), now=_now,
            max_batch_files=int(os.getenv("INGESTION_MAX_BATCH_FILES", "1000")),
            max_attempts=int(os.getenv("INGESTION_MAX_ATTEMPTS", "3")),
            lease_seconds=int(os.getenv("INGESTION_LEASE_SECONDS", "180")),
            
            processing_actor_id=ingestion_actor,
            audit=self.audit,
        )


        # Papers students offer to their promotion; the EduNova team approves them.
        self.paper_repository = SqlAlchemyPaperRepository(self.sessions)
        self.contribution_queries = ContributionQueries(self.paper_repository, self.ingestion_storage, self.editorial_queries)
        self.contribution_commands = ContributionCommands(
            self.contribution_queries, self.sessions, repo=self.paper_repository, storage=self.ingestion_storage,
            scanner=self.ingestion_scanner, inspector=self.ingestion_commands.preflight, now=_now, audit=self.audit)

        # LOT 13 — industrial pedagogical Content Factory. It consumes only successfully
        # processed LOT 12 artifacts and emits source-grounded drafts with page evidence.
        # Its terminal success state is READY_FOR_REVIEW, never PUBLISHED.
        self.content_factory_repository = SqlAlchemyContentFactoryRepository(self.sessions)
        factory_actor = os.getenv("CONTENT_FACTORY_SYSTEM_ACCOUNT_ID") or None
        if factory_actor and self.editorial_repository.get_member(factory_actor) is None:
            self.editorial_repository.save_member(EditorialMember(account_id=factory_actor, role=EditorialRole.EDITOR, active=True))
        self.content_factory_queries = ContentFactoryQueries(self.content_factory_repository, self.editorial_queries)
        # A remote writer is optional; both factory and global gates must reserve
        # its bounded call before any course text can leave the service.
        study_writer = load_content_factory_writer(global_budget=self.assistant_global_budget,
            redis_client=self.redis, production_like=self.production_like)
        self.content_factory_commands = ContentFactoryCommands(
            self.content_factory_queries, self.sessions,
            self.content_factory_repository, self.ingestion_repository, self.ingestion_storage,
            now=_now, audit=self.audit,
            lease_seconds=int(os.getenv("CONTENT_FACTORY_LEASE_SECONDS", "3600" if study_writer else "300")),
            writer=study_writer,
            shelf=LibraryStudyShelf(self.library_repository),
            max_attempts=int(os.getenv("CONTENT_FACTORY_MAX_ATTEMPTS", "3")),
        )

        # LOT 14 — controlled academic publishing and catalog distribution.
        self.publication_repository = SqlAlchemyPublicationRepository(self.sessions)
        self.publication_queries = PublicationQueries(self.publication_repository, self.editorial_repository, self.library_repository, audit=self.audit, now=_now)
        self.publication_commands = PublicationCommands(self.publication_queries, self.sessions, self.publication_repository, self.editorial_repository, self.library_repository, audit=self.audit, now=_now)

        # LOT 15 — student Learning Experience Engine / Study Workspace.
        self.learning_repository = SqlAlchemyLearningRepository(self.sessions)
        self.learning_experience_queries = LearningExperienceQueries(self.learning_repository, now=_now, audit=self.audit)
        self.learning_experience_commands = LearningExperienceCommands(self.learning_experience_queries, self.sessions, self.learning_repository, now=_now, audit=self.audit)
        self.adaptive_learning_repository=SqlAlchemyAdaptiveLearningRepository(self.sessions)
        self.adaptive_learning_queries = AdaptiveLearningQueries(self.learning_repository, self.adaptive_learning_repository, _now)
        self.adaptive_learning_commands = AdaptiveLearningCommands(self.adaptive_learning_queries, self.sessions, self.learning_repository, self.adaptive_learning_repository, _now)
        # LOT 17 — adaptive daily/weekly academic orchestration.
        self.study_planner_repository=SqlAlchemyStudyPlannerRepository(self.sessions)
        self.study_planner_queries = StudyPlannerQueries(self.study_planner_repository, self.adaptive_learning_commands, self.learning_repository, _now, audit=self.audit)
        self.study_planner_commands = StudyPlannerCommands(self.study_planner_queries, self.sessions, self.study_planner_repository, self.adaptive_learning_commands, self.learning_repository, _now, audit=self.audit)
        # LOT 18 — versioned assessment and exam simulation engine.
        self.assessment_repository=SqlAlchemyAssessmentRepository(self.sessions)
        self.assessment_queries = AssessmentQueries(self.assessment_repository,_now,audit=self.audit)
        self.assessment_commands = AssessmentCommands(self.assessment_queries, self.sessions, self.assessment_repository,_now,audit=self.audit)
        self.remediation_repository=SqlAlchemyRemediationRepository(self.sessions)
        self.remediation_queries = RemediationQueries(self.remediation_repository, self.learning_repository, self.adaptive_learning_commands, _now, audit=self.audit)
        self.remediation_commands = RemediationCommands(self.remediation_queries, self.sessions, self.remediation_repository, self.learning_repository, self.adaptive_learning_commands, _now, audit=self.audit)
        self.knowledge_graph_repository=SqlAlchemyKnowledgeGraphRepository(self.sessions)
        self.knowledge_graph_queries = KnowledgeGraphQueries(self.knowledge_graph_repository,_now)
        self.knowledge_graph_commands = KnowledgeGraphCommands(self.knowledge_graph_queries, self.sessions, self.knowledge_graph_repository,_now)
        self.editorial_graph_commands = EditorialGraphCommands(self.knowledge_graph_commands, self.editorial_queries)
        self.editorial_graph_queries = EditorialGraphQueries(self.knowledge_graph_queries, self.knowledge_graph_commands, self.editorial_queries)

    def _person_name(self, institution_id: str, account_id: str) -> str:
        account = self.accounts.get(account_id)
        return account.display_name if account else account_id


runtime = Runtime()
