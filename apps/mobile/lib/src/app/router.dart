import 'package:flutter/foundation.dart';
import '../features/contributions/presentation/shared_papers_page.dart';
import '../features/commerce/presentation/platform_campus_offers_page.dart';
import '../features/campus_services/presentation/campus_alumni_page.dart';
import '../features/campus_services/presentation/campus_academic_resources_page.dart';
import '../features/campus_services/presentation/campus_services_page.dart';
import '../features/campus_services/presentation/campus_events_page.dart';
import '../features/campus_services/presentation/physical_library_page.dart';
import 'package:go_router/go_router.dart';
import '../features/identity/infrastructure/secure_session_store.dart';

import '../features/calendar/presentation/calendar_page.dart';
import '../features/calendar/presentation/schedule_import_page.dart';
import '../features/courses/presentation/courses_page.dart';
import '../features/document_engine/presentation/document_workspace_page.dart';
import '../features/home/presentation/home_page.dart';
import '../features/onboarding/presentation/bootstrap_page.dart';
import '../features/onboarding/presentation/onboarding_page.dart';
import '../features/profile/presentation/profile_page.dart';
import '../features/identity/presentation/login_page.dart';
import '../features/identity/presentation/register_page.dart';
import '../features/identity/presentation/security_page.dart';
import '../features/identity/presentation/recovery_page.dart';
import '../features/commerce/presentation/premium_page.dart';
import '../features/assistant/presentation/assistant_page.dart';
import '../features/assistant/presentation/assistant_history_page.dart';
import '../features/pedagogy/presentation/pedagogy_hub_page.dart';
import '../features/pedagogy/presentation/flashcard_session_page.dart';
import '../features/pedagogy/presentation/quiz_session_page.dart';
import '../features/assessment/presentation/exam_simulator_page.dart';
import '../features/revision/presentation/revision_page.dart';
import '../features/revision/presentation/planning_preferences_page.dart';
import '../features/sync/presentation/sync_status_page.dart';
import '../features/library/presentation/library_course_page.dart';
import '../features/delivery/presentation/offline_storage_page.dart';
import '../features/engagement/presentation/engagement_page.dart';
import '../features/audio/presentation/audio_summary_page.dart';
import '../features/analytics/presentation/analytics_page.dart';
import '../shared/presentation/edunova_shell.dart';
import '../features/remediation/presentation/remediation_page.dart';
import '../features/campus/presentation/campus_page.dart';
import '../features/admissions/presentation/candidate_admissions_page.dart';
import '../features/admissions/presentation/staff_campaign_pages.dart';
import '../features/admissions/presentation/staff_review_pages.dart';
import '../features/admissions/presentation/staff_committee_page.dart';
import '../features/admissions/presentation/student_records_pages.dart';
import '../features/campus/presentation/campus_setup_page.dart';
import '../features/campus/presentation/campus_workspace_page.dart';
import '../features/campus/presentation/campus_directory_page.dart';
import '../features/campus_intelligence/presentation/institution_intelligence_page.dart';
import '../features/campus_tp/presentation/campus_courses_page.dart';
import '../features/university_pedagogy/presentation/teaching_page.dart';
import '../features/university_pedagogy/presentation/attendance_page.dart';
import '../features/university_pedagogy/presentation/assessment_page.dart';
import '../features/university_pedagogy/presentation/marks_list_page.dart';
import '../features/graduation/presentation/graduation_page.dart';
import '../features/resits/presentation/resit_pages.dart';
import '../features/university_pedagogy/presentation/jury_page.dart';
import '../features/university_finance/presentation/finance_page.dart';
import '../features/campus_tp/presentation/campus_tp_page.dart';
import '../features/pilot/presentation/pilot_center_page.dart';
import '../features/daily_work/presentation/help_desk_page.dart';
import '../features/access_control/presentation/access_settings_page.dart';
import '../features/campus_invitations/presentation/invitations_page.dart';
import '../features/campus_invitations/presentation/join_page.dart';
import '../features/student_lists/presentation/claim_page.dart';
import '../features/student_lists/presentation/student_list_page.dart';
import '../features/next_cycle/presentation/next_cycle_page.dart';
import '../features/year_moves/presentation/year_moves_page.dart';
import '../features/access_control/presentation/student_holds_page.dart';
import '../features/student_overview/presentation/student_overview_page.dart';

final edunovaRouter = GoRouter(
  initialLocation: '/bootstrap',
  // Fail closed for direct navigation and deep links: no private screen may be
  // constructed before the durable installation identity has been checked.
  // Bootstrap remains responsible for ownerless legacy SQLite/file inspection.
  redirect: (context, state) async {
    final path = state.uri.path;
    const publicPaths = {'/bootstrap', '/login', '/register', '/recovery', '/join', '/claim'};
    if (publicPaths.contains(path)) return null;
    try {
      final store = SecureSessionStore();
      final session = await store.read();
      if (session != null) return null;
      // Private screens read data that belongs to one identified account.
      // Without a session, bootstrap decides where to go (sign-in for a new
      // installation as for a signed-out one) after its legacy-data checks.
      return '/bootstrap';
    } catch (_) {
      // Secure storage failure or inconsistent ownership must never allow a
      // private route to render.
      return '/login';
    }
  },
  routes: [
    GoRoute(path: '/bootstrap', builder: (_, __) => const BootstrapPage()),
    GoRoute(path: '/onboarding', builder: (_, __) => const OnboardingPage()),
    GoRoute(path: '/login', builder: (_, __) => const LoginPage()),
    GoRoute(path: '/join', builder: (_, s) => JoinPage(key:ValueKey(s.uri.toString()),code:s.uri.queryParameters['code'])),
    GoRoute(path: '/campus/invitations/:institutionId', builder: (_, s) => InvitationsPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/register', builder: (_, __) => const RegisterPage()),
    GoRoute(path: '/security', builder: (_, __) => const SecurityPage()),
    GoRoute(path: '/recovery', builder: (_, __) => const RecoveryPage()),
    GoRoute(path: '/platform/campus-offers', builder: (_, __) => const PlatformCampusOffersPage()),
    GoRoute(path: '/shared-papers', builder: (_, __) => const SharedPapersPage()),
    GoRoute(path: '/premium', builder: (_, __) => const PremiumPage()),
    GoRoute(path: '/sync', builder: (_, __) => const SyncStatusPage()),
    GoRoute(path: '/offline-storage', builder: (_, __) => const OfflineStoragePage()),
    GoRoute(path: '/engagement', builder: (_, __) => const EngagementPage()),
    GoRoute(path: '/analytics', builder: (_, __) => const AnalyticsPage()),
    // Older links: the real progress and planning screens live elsewhere.
    GoRoute(path: '/adaptive-learning', redirect: (_, __) => '/analytics'),
    GoRoute(path: '/study-planner', redirect: (_, __) => '/revision'),
    GoRoute(path: '/remediation', builder: (_, __) => const RemediationPage()),
    GoRoute(path: '/campus', builder: (_, __) => const CampusPage()),
    GoRoute(path: '/campus/admissions/:institutionId', builder: (_, s) => StaffCampaignsPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/admissions/:institutionId/campaign/:campaignId', builder: (_, s) => StaffCampaignPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!,campaignId:s.pathParameters['campaignId']!)),
    GoRoute(path: '/campus/admissions/:institutionId/queue', builder: (_, s) => StaffAdmissionQueuePage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/admissions/:institutionId/review/:reviewId', builder: (_, s) => StaffAdmissionReviewPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!,reviewId:s.pathParameters['reviewId']!)),
    GoRoute(path: '/campus/admission-committees/:institutionId', builder: (_, s) => StaffCommitteePage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/student-records/:institutionId', builder: (_, s) => StudentRecordsPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/claim', builder: (_, __) => const ClaimPage()),
    GoRoute(path: '/campus/student-records/:institutionId/next-cycle', builder: (_, s) => NextCyclePage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/student-records/:institutionId/next-year', builder: (_, s) => YearMovesPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/student-records/:institutionId/list', builder: (_, s) => StudentListPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/student-records/:institutionId/dossier/:studentId', builder: (_, s) => StudentDossierPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!,studentId:s.pathParameters['studentId']!)),
    GoRoute(path: '/campus/my-student-record/:institutionId', builder: (_, s) => StudentDossierPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/help-desk/:institutionId', builder: (_, s) => HelpDeskPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/access-settings/:institutionId', builder: (_, s) => AccessSettingsPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/student-search/:institutionId', builder: (_, s) => StudentSearchPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/student-search/:institutionId/student/:studentId', builder: (_, s) => StudentOverviewPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!,studentId:s.pathParameters['studentId']!)),
    GoRoute(path: '/campus/student-search/:institutionId/student/:studentId/holds', builder: (_, s) => StudentHoldsPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!,studentId:s.pathParameters['studentId']!)),
    GoRoute(path: '/campus/my-student-overview/:institutionId', builder: (_, s) => StudentOverviewPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/admissions', builder: (_, __) => const CandidateAdmissionsPage()),
    GoRoute(path: '/admissions/application/:applicationId', builder: (_, state) => CandidateApplicationPage(key: ValueKey(state.pathParameters['applicationId']), id:state.pathParameters['applicationId']!)),
    GoRoute(path: '/campus/workspace/:institutionId', builder: (_, state) =>
      CampusWorkspacePage(key: ValueKey(state.pathParameters['institutionId']),
        institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/members/:institutionId', builder: (_, state) =>
      CampusDirectoryPage(key: ValueKey(state.pathParameters['institutionId']),
        institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/setup', builder: (_, __) => const CampusSetupPage()),
    GoRoute(path: '/campus/setup/:institutionId', builder: (_, state) =>
      CampusSetupPage(key: ValueKey(state.pathParameters['institutionId']),
        institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/alumni/:institutionId', builder: (_, state) =>
      CampusAlumniPage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/academic-rooms/:institutionId', builder: (_, state) =>
      CampusAcademicResourcesPage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/services/:institutionId', builder: (_, state) =>
      CampusServicesPage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/events/:institutionId', builder: (_, state) =>
      CampusEventsPage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/physical-library/:institutionId', builder: (_, state) =>
      PhysicalLibraryPage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/intelligence/:institutionId', builder: (_, state) =>
      InstitutionIntelligencePage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/finance/:institutionId', builder: (_, s) => FinancePage(key:ValueKey(s.uri.toString()),institutionId:s.pathParameters['institutionId']!,section:s.uri.queryParameters['section'],studentId:s.uri.queryParameters['student'])),
    GoRoute(path: '/campus/graduation/:institutionId', builder: (_, s) => GraduationPage(key:ValueKey(s.uri.path),id:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/resits/:institutionId', builder: (_, s) => ResitsPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/resits/:institutionId/:courseId', builder: (_, s) => ResitSheetPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,courseId:s.pathParameters['courseId']!)),
    GoRoute(path: '/campus/jury/:institutionId', builder: (_, s) => JuryPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/jury/:institutionId/:sessionId/grid', builder: (_, s) => JuryGridPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,sessionId:s.pathParameters['sessionId']!)),
    GoRoute(path: '/campus/jury/:institutionId/:sessionId', builder: (_, s) => JurySessionPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,sessionId:s.pathParameters['sessionId']!)),
    GoRoute(path: '/campus/pedagogy/:institutionId', builder: (_, s) => TeachingPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/pedagogy/:institutionId/:offeringId/marks-list', builder: (_, s) => MarksListPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,offeringId:s.pathParameters['offeringId']!)),
    GoRoute(path: '/campus/pedagogy/:institutionId/:offeringId/assessments', builder: (_, s) => AssessmentPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,offeringId:s.pathParameters['offeringId']!)),
    GoRoute(path: '/campus/pedagogy/:institutionId/attendance/:lessonId', builder: (_, s) => AttendancePage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,lessonId:s.pathParameters['lessonId']!)),
    GoRoute(path: '/campus/pedagogy/:institutionId/:offeringId', builder: (_, s) => TeachingPage(key:ValueKey(s.uri.path),institutionId:s.pathParameters['institutionId']!,offeringId:s.pathParameters['offeringId']!)),
    GoRoute(path: '/campus/courses/:institutionId', builder: (_, state) =>
      CampusCoursesPage(institutionId: state.pathParameters['institutionId']!)),
    GoRoute(path: '/campus/courses/:institutionId/:offeringId', builder: (_, state) =>
      CampusCoursePage(institutionId: state.pathParameters['institutionId']!,
        offeringId: state.pathParameters['offeringId']!)),
    GoRoute(path: '/campus/tp/:institutionId/:assignmentId', builder: (_, state) =>
      CampusTpPage(institutionId: state.pathParameters['institutionId']!,
        assignmentId: state.pathParameters['assignmentId']!,
        offeringId: state.uri.queryParameters['offering'])),
    GoRoute(path: '/pilot', builder: (_, __) => const PilotCenterPage()),
    GoRoute(path: '/audio/:courseId', builder: (_, state) => AudioSummaryPage(courseId: state.pathParameters['courseId']!, summaryId: state.uri.queryParameters['summaryId'])),
    GoRoute(path: '/library/:courseId', builder: (_, state) => LibraryCoursePage(courseId: state.pathParameters['courseId']!, title: state.uri.queryParameters['title'] ?? 'Cours EduNova')),
    GoRoute(path: '/assistant', builder: (_, state) => AssistantPage(courseId: state.uri.queryParameters['courseId'], documentId: state.uri.queryParameters['documentId'], subjectDomain: state.uri.queryParameters['subjectDomain'] ?? 'general', existingConversationId: state.uri.queryParameters['conversationId'])),
    GoRoute(path: '/assistant/history', builder: (_, __) => const AssistantHistoryPage()),
    GoRoute(path: '/calendar/import', builder: (_, __) => const ScheduleImportPage()),
    GoRoute(path: '/revision/planning-settings', builder: (_, __) => const PlanningPreferencesPage()),
    GoRoute(
      path: '/documents/:id',
      builder: (_, state) => DocumentWorkspacePage(documentId: state.pathParameters['id']!, initialPage: int.tryParse(state.uri.queryParameters['page'] ?? '')),
    ),
    GoRoute(
      path: '/workspace/:courseId',
      redirect: (_, state) => Uri(path: '/study/${state.pathParameters['courseId']}', queryParameters: state.uri.queryParameters.isEmpty ? null : state.uri.queryParameters).toString(),
    ),
    GoRoute(
      path: '/study/:courseId',
      builder: (_, state) => PedagogyHubPage(
        courseId: state.pathParameters['courseId']!,
        title: state.uri.queryParameters['title'] ?? 'Cours',
      ),
    ),
    GoRoute(
      path: '/study/:courseId/flashcards',
      builder: (_, state) => FlashcardSessionPage(
        courseId: state.pathParameters['courseId']!,
        title: state.uri.queryParameters['title'] ?? 'Flashcards',
      ),
    ),
    GoRoute(
      path: '/study/:courseId/quiz',
      builder: (_, state) => QuizSessionPage(
        courseId: state.pathParameters['courseId']!,
        title: state.uri.queryParameters['title'] ?? 'Quiz',
      ),
    ),
    GoRoute(
      path: '/study/:courseId/exam',
      builder: (_, state) => ExamSimulatorPage(
        courseId: state.pathParameters['courseId']!,
        title: state.uri.queryParameters['title'] ?? 'Examen blanc',
      ),
    ),
    StatefulShellRoute.indexedStack(
      builder: (context, state, navigationShell) => EduNovaShell(navigationShell: navigationShell),
      branches: [
        StatefulShellBranch(routes: [
          GoRoute(path: '/home', builder: (_, __) => const HomePage()),
        ]),
        StatefulShellBranch(routes: [
          GoRoute(path: '/courses', builder: (_, __) => const CoursesPage()),
        ]),
        StatefulShellBranch(routes: [
          GoRoute(path: '/revision', builder: (_, __) => const RevisionPage()),
        ]),
        StatefulShellBranch(routes: [
          GoRoute(path: '/calendar', builder: (_, __) => const CalendarPage()),
        ]),
        StatefulShellBranch(routes: [
          GoRoute(path: '/profile', builder: (_, __) => const ProfilePage()),
        ]),
      ],
    ),
  ],
);
