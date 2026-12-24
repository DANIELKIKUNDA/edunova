"""Rules shared by the read and write sides of institutional_analytics."""
from app.modules.campus.application.contracts import MemberRole


class InstitutionalAnalyticsPolicy:
    STAFF={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN,MemberRole.TEACHER,MemberRole.AUDITOR}
    ARCHIVE_CONTRACT_VERSION=5
    INTELLIGENCE_ROLES={MemberRole.OWNER,MemberRole.RECTOR,MemberRole.ADMIN,
                        MemberRole.ACADEMIC_ADMIN,MemberRole.FACULTY_ADMIN,MemberRole.AUDITOR}
    MIN_DISCLOSURE_STUDENTS=3
    MIN_PERIOD_COMPARISON_STUDENTS=5
    STUDENT_METRICS=frozenset({'attendance.attendance_rate',
        'assignments.submission_rate','results.pass_rate'})
    INTELLIGENCE_METRICS={
        'teaching.completion_rate':('teaching','completion_rate','sessions_total'),
        'teaching.syllabus_coverage_rate':('teaching','syllabus_coverage_rate','topics_total'),
        'attendance.attendance_rate':('attendance','attendance_rate','records'),
        'assignments.submission_rate':('assignments','submission_rate','submission_opportunities'),
        'results.pass_rate':('results','pass_rate','complete_results'),
    }
    SOURCE_CONTRACTS={
        'teaching':'institutional_teaching_sessions',
        'attendance':'closed_clear_attendance',
        'assignments':'eligible_assignment_submissions',
        'results':'published_validated_gradebook',
    }
    SOURCE_LINEAGE_VERSION=2
    MIN_COMPARABLE_REACH_PERCENT=80.0
    REACH_METRICS=frozenset({'attendance.attendance_rate','results.pass_rate'})
    MIN_SAFE_COMPLEMENT_STUDENTS=3
    EXECUTIVE_ACTIONS={
        'teaching.completion_rate': 'Vérifier avec la direction des études la réalisation des séances prévues.',
        'teaching.syllabus_coverage_rate': 'Examiner la progression des contenus avec les départements.',
        'attendance.attendance_rate': 'Examiner les modalités de suivi des présences sans cibler d’étudiant.',
        'assignments.submission_rate': 'Examiner les modalités institutionnelles de remise des travaux.',
        'results.pass_rate': 'Demander une revue pédagogique des évaluations publiées, sans décision automatique.',
    }
