"""Every permission an institution can tick. A box exists here only if the server obeys it.

One box is one gesture, never a whole module. `_box(code, label, roles, flags, needs)`:
roles are the built-in functions that start with it (the rector starts with all of them);
flags: L may be limited to one section, faculty or programme; C a teacher has it in their own
courses; W it changes something; S it is sensitive.
"""
from dataclasses import dataclass
from enum import StrEnum


class Permission(StrEnum):
    STUDENT_OPEN = 'student.open'
    STUDENT_CONTACTS = 'student.contacts'
    STUDENT_ACADEMICS = 'student.academics'
    STUDENT_ATTENDANCE = 'student.attendance'
    STUDENT_FINANCE_STATUS = 'student.finance_status'
    STUDENT_FINANCE = 'student.finance'
    STUDENT_REQUESTS = 'student.requests'
    STUDENT_DOCUMENTS = 'student.documents'
    STUDENT_HISTORY = 'student.history'
    RECORDS_VIEW = 'records.view'
    RECORDS_MATRICULATE = 'records.matriculate'
    RECORDS_REENROL = 'records.reenrol'
    RECORDS_REGISTRATION_STATE = 'records.registration_state'
    RECORDS_CORRECT = 'records.correct'
    RECORDS_STATE = 'records.state'
    HOLDS_VIEW = 'holds.view'
    HOLDS_PLACE = 'holds.place'
    HOLDS_RELEASE = 'holds.release'
    HOLDS_OVERRIDE = 'holds.override'
    SUCCESS_VIEW = 'success.view'
    SUCCESS_DASHBOARD = 'success.dashboard'
    SUCCESS_OPEN = 'success.open'
    SUCCESS_SCAN = 'success.scan'
    SUCCESS_TRANSITION = 'success.transition'
    SUCCESS_PLAN = 'success.plan'
    SUCCESS_ACTIONS = 'success.actions'
    SUCCESS_SUPERVISE = 'success.supervise'
    CAMPAIGNS_VIEW = 'campaigns.view'
    CAMPAIGNS_CREATE = 'campaigns.create'
    CAMPAIGNS_EDIT = 'campaigns.edit'
    CAMPAIGNS_REQUIREMENTS = 'campaigns.requirements'
    CAMPAIGNS_PUBLISH = 'campaigns.publish'
    CAMPAIGNS_CLOSE = 'campaigns.close'
    CAMPAIGNS_ARCHIVE = 'campaigns.archive'
    ADMISSIONS_VIEW = 'admissions.view'
    ADMISSIONS_DOCUMENTS_OPEN = 'admissions.documents_open'
    ADMISSIONS_DASHBOARD = 'admissions.dashboard'
    ADMISSIONS_INTAKE = 'admissions.intake'
    ADMISSIONS_ASSIGN = 'admissions.assign'
    ADMISSIONS_DOCUMENTS_REVIEW = 'admissions.documents_review'
    ADMISSIONS_CORRECTION = 'admissions.correction'
    ADMISSIONS_COMPLETE = 'admissions.complete'
    ADMISSIONS_DECIDE = 'admissions.decide'
    ADMISSIONS_COMMITTEE = 'admissions.committee'
    ADMISSIONS_VOTE = 'admissions.vote'
    CURRICULA_VIEW = 'curricula.view'
    CURRICULA_CREATE = 'curricula.create'
    CURRICULA_COURSES = 'curricula.courses'
    CURRICULA_PREREQUISITES = 'curricula.prerequisites'
    CURRICULA_IMPORT = 'curricula.import'
    CURRICULA_PUBLISH = 'curricula.publish'
    CURRICULA_RETIRE = 'curricula.retire'
    CURRICULA_COHORTS = 'curricula.cohorts'
    COURSES_CATALOGUE = 'courses.catalogue'
    COURSES_CREATE = 'courses.create'
    COURSES_VIEW_ALL = 'courses.view_all'
    COURSES_OPEN = 'courses.open'
    COURSES_PUBLISH = 'courses.publish'
    COURSES_LINK = 'courses.link'
    COURSES_TEACHERS = 'courses.teachers'
    COURSES_SESSIONS = 'courses.sessions'
    COURSES_LOGBOOK = 'courses.logbook'
    COURSES_SYLLABUS = 'courses.syllabus'
    COURSES_SYLLABUS_APPROVE = 'courses.syllabus_approve'
    COURSES_PROGRESS = 'courses.progress'
    COURSES_RESOURCES = 'courses.resources'
    COURSES_RESOURCES_PUBLISH = 'courses.resources_publish'
    ATTENDANCE_VIEW = 'attendance.view'
    ATTENDANCE_OPEN = 'attendance.open'
    ATTENDANCE_CLOSE = 'attendance.close'
    ATTENDANCE_CORRECT = 'attendance.correct'
    ATTENDANCE_ABSENCES_VIEW = 'attendance.absences_view'
    ATTENDANCE_ABSENCES_DECIDE = 'attendance.absences_decide'
    ATTENDANCE_RULES = 'attendance.rules'
    WORK_VIEW = 'work.view'
    WORK_CREATE = 'work.create'
    WORK_PUBLISH = 'work.publish'
    WORK_STATE = 'work.state'
    WORK_GROUPS = 'work.groups'
    WORK_GRADE = 'work.grade'
    WORK_GRADE_AI = 'work.grade_ai'
    WORK_VALIDATE = 'work.validate'
    WORK_REOPEN = 'work.reopen'
    WORK_SIMILARITY = 'work.similarity'
    WORK_RESULTS_PUBLISH = 'work.results_publish'
    WORK_RESULTS_RETRACT = 'work.results_retract'
    MARKS_VIEW = 'marks.view'
    MARKS_CREATE = 'marks.create'
    MARKS_OPEN = 'marks.open'
    MARKS_ENTER = 'marks.enter'
    MARKS_IMPORT = 'marks.import'
    MARKS_EXAMS = 'marks.exams'
    MARKS_LOCK = 'marks.lock'
    MARKS_PUBLISH = 'marks.publish'
    MARKS_UNLOCK = 'marks.unlock'
    MARKS_RETRACT = 'marks.retract'
    JURY_VIEW = 'jury.view'
    JURY_CREATE = 'jury.create'
    JURY_MEMBERS = 'jury.members'
    JURY_EVALUATE = 'jury.evaluate'
    JURY_VOTE = 'jury.vote'
    JURY_MINUTES = 'jury.minutes'
    JURY_LOCK = 'jury.lock'
    JURY_PUBLISH = 'jury.publish'
    JURY_DOCUMENTS = 'jury.documents'
    GRADUATION_VIEW = 'graduation.view'
    GRADUATION_CREDITS = 'graduation.credits'
    GRADUATION_CONFER = 'graduation.confer'
    GRADUATION_WITHDRAW = 'graduation.withdraw'
    PLACEMENTS_VIEW = 'placements.view'
    PLACEMENTS_CREATE = 'placements.create'
    PLACEMENTS_TRANSITION = 'placements.transition'
    RESEARCH_VIEW = 'research.view'
    RESEARCH_CREATE = 'research.create'
    RESEARCH_TRANSITION = 'research.transition'
    RESEARCH_REVIEW = 'research.review'
    RESEARCH_DEFENCE = 'research.defence'
    RESEARCH_DEFENCE_RESULT = 'research.defence_result'
    REQUESTS_VIEW = 'requests.view'
    REQUESTS_DASHBOARD = 'requests.dashboard'
    REQUESTS_ASSIGN = 'requests.assign'
    REQUESTS_DECIDE = 'requests.decide'
    REQUESTS_FULFIL = 'requests.fulfil'
    DOCUMENTS_VIEW = 'documents.view'
    DOCUMENTS_ISSUE = 'documents.issue'
    DOCUMENTS_TEMPLATES_CREATE = 'documents.templates_create'
    DOCUMENTS_TEMPLATES_PUBLISH = 'documents.templates_publish'
    DOCUMENTS_REVOKE = 'documents.revoke'
    COMMUNICATION_ANNOUNCE = 'communication.announce'
    COMMUNICATION_RETRACT = 'communication.retract'
    CALENDAR_CREATE = 'calendar.create'
    CALENDAR_MANAGE = 'calendar.manage'
    OPERATIONS_DASHBOARD = 'operations.dashboard'
    FINANCE_VIEW = 'finance.view'
    FINANCE_STUDENT_VIEW = 'finance.student_view'
    FINANCE_RECEIPTS = 'finance.receipts'
    FINANCE_DRAWERS = 'finance.drawers'
    FINANCE_CASH_OPEN = 'finance.cash_open'
    FINANCE_COLLECT = 'finance.collect'
    FINANCE_CASH_CLOSE = 'finance.cash_close'
    FINANCE_REFUND = 'finance.refund'
    FINANCE_SCHEDULES = 'finance.schedules'
    FINANCE_SCHEDULES_PUBLISH = 'finance.schedules_publish'
    FINANCE_ASSESS = 'finance.assess'
    FINANCE_CREDITS = 'finance.credits'
    FINANCE_SPONSORS = 'finance.sponsors'
    FINANCE_SPONSORS_APPLY = 'finance.sponsors_apply'
    FINANCE_PLANS = 'finance.plans'
    FINANCE_ONLINE_VIEW = 'finance.online_view'
    FINANCE_ONLINE_START = 'finance.online_start'
    FINANCE_ONLINE_CANCEL = 'finance.online_cancel'
    FINANCE_ONLINE_RECONCILE = 'finance.online_reconcile'
    ROOMS_MANAGE = 'rooms.manage'
    ROOMS_BOOKINGS_ALL = 'rooms.bookings_all'
    ROOMS_BOOKINGS_CANCEL = 'rooms.bookings_cancel'
    ROOMS_ALLOCATE = 'rooms.allocate'
    ROOMS_MAINTENANCE_ALL = 'rooms.maintenance_all'
    ROOMS_MAINTENANCE = 'rooms.maintenance'
    EVENTS_CAPACITY = 'events.capacity'
    LIBRARY_LOANS_ALL = 'library.loans_all'
    LIBRARY_BOOKS = 'library.books'
    LIBRARY_RETURNS = 'library.returns'
    LIBRARY_INCIDENTS = 'library.incidents'
    LIBRARY_RULES = 'library.rules'
    ALUMNI_VERIFY = 'alumni.verify'
    ALUMNI_OPPORTUNITIES = 'alumni.opportunities'
    ANALYTICS_VIEW = 'analytics.view'
    ANALYTICS_REPORTS = 'analytics.reports'
    ANALYTICS_EXPORT = 'analytics.export'
    ANALYTICS_ARCHIVE = 'analytics.archive'
    QUALITY_VIEW = 'quality.view'
    QUALITY_OBJECTIVES = 'quality.objectives'
    STRUCTURE_IDENTITY = 'structure.identity'
    STRUCTURE_UNITS = 'structure.units'
    STRUCTURE_UNITS_RENAME = 'structure.units_rename'
    STRUCTURE_YEARS = 'structure.years'
    STRUCTURE_YEARS_RENAME = 'structure.years_rename'
    STRUCTURE_COHORTS = 'structure.cohorts'
    STRUCTURE_COHORTS_RENAME = 'structure.cohorts_rename'
    STRUCTURE_COHORTS_PLACE = 'structure.cohorts_place'
    MEMBERS_VIEW = 'members.view'
    MEMBERS_INVITE = 'members.invite'
    MEMBERS_STATE = 'members.state'
    MEMBERS_ROLE = 'members.role'
    SETTINGS_ACCESS_VIEW = 'settings.access_view'
    SETTINGS_ACCESS = 'settings.access'
    SETTINGS_ASSIGN = 'settings.assign'
    SETTINGS_HOLDS = 'settings.holds'
    SETTINGS_LICENSE = 'settings.license'
    SETTINGS_RETENTION = 'settings.retention'


@dataclass(frozen=True)
class PermissionInfo:
    code: Permission
    module: str
    group: str
    label: str
    roles: frozenset[str]
    limitable: bool
    own_courses: bool
    writes: bool
    sensitive: bool
    needs: frozenset[Permission]


P = Permission
_ROLES = {'A': 'admin', 'S': 'academic_admin', 'F': 'faculty_admin', 'G': 'registrar', 'O': 'finance_officer',
          'K': 'cashier', 'U': 'auditor', 'T': 'teacher'}


def _group(module, group, *boxes):
    return tuple(PermissionInfo(code, module, group, label, frozenset(_ROLES[r] for r in roles) | {'rector'},
                                'L' in flags, 'C' in flags, 'W' in flags, 'S' in flags, frozenset(needs))
                 for code, label, roles, flags, *needs in boxes)


CATALOG = (
    *_group('Dossier étudiant', 'Consultation',
            (P.STUDENT_OPEN, 'Trouver un étudiant et ouvrir son dossier', 'ASFGOK', 'L'),
            (P.STUDENT_CONTACTS, 'Voir le téléphone et l’e-mail', 'ASFGO', 'L', P.STUDENT_OPEN),
            (P.STUDENT_ACADEMICS, 'Voir les cours et les cotes publiées', 'ASFG', 'L', P.STUDENT_OPEN),
            (P.STUDENT_ATTENDANCE, 'Voir les présences', 'ASFG', 'L', P.STUDENT_OPEN),
            (P.STUDENT_FINANCE_STATUS, 'Voir si les frais sont en ordre', 'ASGOK', 'L', P.STUDENT_OPEN),
            (P.STUDENT_FINANCE, 'Voir les montants des frais', 'ASOK', 'LS', P.STUDENT_OPEN, P.STUDENT_FINANCE_STATUS),
            (P.STUDENT_REQUESTS, 'Voir ses demandes', 'ASFG', 'L', P.STUDENT_OPEN),
            (P.STUDENT_DOCUMENTS, 'Voir ses documents délivrés', 'ASFG', 'L', P.STUDENT_OPEN),
            (P.STUDENT_HISTORY, 'Voir l’historique du dossier', 'ASG', 'L', P.STUDENT_OPEN)),
    *_group('Dossier étudiant', 'Inscriptions',
            (P.RECORDS_VIEW, 'Voir les inscriptions et la liste des étudiants', 'ASG', 'L', P.STUDENT_OPEN),
            (P.RECORDS_MATRICULATE, 'Matriculer un candidat admis', 'ASG', 'LW', P.RECORDS_VIEW),
            (P.RECORDS_REENROL, 'Réinscrire pour une nouvelle année', 'ASG', 'LW', P.RECORDS_VIEW),
            (P.RECORDS_REGISTRATION_STATE, 'Suspendre, terminer ou annuler une inscription', 'ASG', 'LWS', P.RECORDS_VIEW),
            (P.RECORDS_CORRECT, 'Corriger une identité', 'ASG', 'LWS', P.RECORDS_VIEW),
            (P.RECORDS_STATE, 'Suspendre, réactiver ou clôturer un dossier', 'ASG', 'LWS', P.RECORDS_VIEW)),
    *_group('Dossier étudiant', 'Blocages et dérogations',
            (P.HOLDS_VIEW, 'Voir les blocages d’un étudiant', 'ASFGOK', 'L', P.STUDENT_OPEN),
            (P.HOLDS_PLACE, 'Placer un blocage sur un étudiant', 'ASGO', 'LWS', P.HOLDS_VIEW),
            (P.HOLDS_RELEASE, 'Lever un blocage placé à la main', 'ASGO', 'LWS', P.HOLDS_VIEW),
            (P.HOLDS_OVERRIDE, 'Accorder une dérogation temporaire', 'ASO', 'LWS', P.HOLDS_VIEW)),
    *_group('Dossier étudiant', 'Suivi et accompagnement',
            (P.SUCCESS_VIEW, 'Voir les situations suivies', 'AST', 'LC'),
            (P.SUCCESS_DASHBOARD, 'Voir le tableau de bord du suivi', 'AST', ''),
            (P.SUCCESS_OPEN, 'Signaler une situation', 'AST', 'LCW', P.SUCCESS_VIEW),
            (P.SUCCESS_SCAN, 'Rechercher les signaux d’alerte d’un étudiant', 'AST', 'LCW', P.SUCCESS_VIEW),
            (P.SUCCESS_TRANSITION, 'Faire avancer ou clore une situation', 'AST', 'LCW', P.SUCCESS_VIEW),
            (P.SUCCESS_PLAN, 'Créer, réévaluer et clore un plan d’aide', 'AST', 'LCW', P.SUCCESS_VIEW),
            (P.SUCCESS_ACTIONS, 'Ajouter et terminer ses actions d’aide', 'AST', 'LCW', P.SUCCESS_VIEW),
            (P.SUCCESS_SUPERVISE, 'Terminer l’action confiée à un collègue', 'AS', 'LW', P.SUCCESS_VIEW, P.SUCCESS_ACTIONS)),
    *_group('Admissions', 'Campagnes',
            (P.CAMPAIGNS_VIEW, 'Voir les campagnes', 'ASF', 'L'),
            (P.CAMPAIGNS_CREATE, 'Créer une campagne', 'ASF', 'LW', P.CAMPAIGNS_VIEW),
            (P.CAMPAIGNS_EDIT, 'Modifier un brouillon de campagne', 'ASF', 'LW', P.CAMPAIGNS_VIEW),
            (P.CAMPAIGNS_REQUIREMENTS, 'Choisir les pièces demandées', 'ASF', 'LW', P.CAMPAIGNS_VIEW),
            (P.CAMPAIGNS_PUBLISH, 'Publier une campagne', 'ASF', 'LWS', P.CAMPAIGNS_VIEW),
            (P.CAMPAIGNS_CLOSE, 'Fermer une campagne', 'ASF', 'LW', P.CAMPAIGNS_VIEW),
            (P.CAMPAIGNS_ARCHIVE, 'Archiver une campagne', 'ASF', 'LW', P.CAMPAIGNS_VIEW)),
    *_group('Admissions', 'Candidatures',
            (P.ADMISSIONS_VIEW, 'Voir les candidatures', 'ASFG', 'L'),
            (P.ADMISSIONS_DOCUMENTS_OPEN, 'Ouvrir les pièces d’un candidat', 'ASFG', 'L', P.ADMISSIONS_VIEW),
            (P.ADMISSIONS_DASHBOARD, 'Voir le tableau de bord des admissions', 'ASFG', ''),
            (P.ADMISSIONS_INTAKE, 'Prendre en charge une candidature', 'ASFG', 'LW', P.ADMISSIONS_VIEW),
            (P.ADMISSIONS_ASSIGN, 'Confier un dossier à un collègue', 'ASFG', 'LW', P.ADMISSIONS_VIEW),
            (P.ADMISSIONS_DOCUMENTS_REVIEW, 'Accepter ou refuser une pièce', 'ASFG', 'LW', P.ADMISSIONS_VIEW, P.ADMISSIONS_DOCUMENTS_OPEN),
            (P.ADMISSIONS_CORRECTION, 'Demander une correction au candidat', 'ASFG', 'LW', P.ADMISSIONS_VIEW),
            (P.ADMISSIONS_COMPLETE, 'Déclarer un dossier complet', 'ASFG', 'LW', P.ADMISSIONS_VIEW),
            (P.ADMISSIONS_DECIDE, 'Admettre, refuser ou mettre en attente', 'AS', 'LWS', P.ADMISSIONS_VIEW)),
    *_group('Admissions', 'Commission',
            (P.ADMISSIONS_COMMITTEE, 'Créer une commission et suivre ses votes', 'AS', 'LWS', P.ADMISSIONS_VIEW),
            (P.ADMISSIONS_VOTE, 'Siéger et voter en commission', 'ASFT', 'LW')),
    *_group('Études', 'Programmes d’études',
            (P.CURRICULA_VIEW, 'Voir les programmes d’études', 'ASFTGUOK', 'L'),
            (P.CURRICULA_CREATE, 'Créer un programme ou une nouvelle version', 'AS', 'LW', P.CURRICULA_VIEW),
            (P.CURRICULA_COURSES, 'Ajouter, modifier ou retirer des cours', 'AS', 'LW', P.CURRICULA_VIEW),
            (P.CURRICULA_PREREQUISITES, 'Régler les prérequis', 'AS', 'LW', P.CURRICULA_VIEW),
            (P.CURRICULA_IMPORT, 'Importer un programme type', 'AS', 'LW', P.CURRICULA_VIEW),
            (P.CURRICULA_PUBLISH, 'Publier un programme', 'AS', 'LWS', P.CURRICULA_VIEW),
            (P.CURRICULA_RETIRE, 'Retirer un programme', 'AS', 'LWS', P.CURRICULA_VIEW),
            (P.CURRICULA_COHORTS, 'Attribuer un programme à une promotion', 'AS', 'LW', P.CURRICULA_VIEW)),
    *_group('Études', 'Cours et enseignants',
            (P.COURSES_CATALOGUE, 'Voir le catalogue des cours', 'ASF', ''),
            (P.COURSES_CREATE, 'Créer un cours', 'ASF', 'W', P.COURSES_CATALOGUE),
            (P.COURSES_VIEW_ALL, 'Voir les cours ouverts sans y enseigner', 'ASF', 'L'),
            (P.COURSES_OPEN, 'Ouvrir un cours pour une promotion', 'ASF', 'LW', P.COURSES_VIEW_ALL),
            (P.COURSES_PUBLISH, 'Publier un cours ouvert', 'ASFT', 'LCW'),
            (P.COURSES_LINK, 'Relier un cours au programme', 'ASF', 'LW', P.COURSES_VIEW_ALL),
            (P.COURSES_TEACHERS, 'Affecter ou retirer un enseignant', 'ASF', 'LW', P.COURSES_VIEW_ALL),
            (P.COURSES_SESSIONS, 'Planifier et annuler des séances', 'ASFT', 'LCW'),
            (P.COURSES_LOGBOOK, 'Remplir le cahier de cours', 'ASFT', 'LCW'),
            (P.COURSES_SYLLABUS, 'Rédiger le plan de cours', 'ASFT', 'LCW'),
            (P.COURSES_SYLLABUS_APPROVE, 'Approuver le plan de cours', 'ASFT', 'LCWS'),
            (P.COURSES_PROGRESS, 'Marquer les chapitres enseignés', 'ASFT', 'LCW'),
            (P.COURSES_RESOURCES, 'Ajouter et modifier des supports', 'ASFT', 'LCW'),
            (P.COURSES_RESOURCES_PUBLISH, 'Publier ou retirer des supports', 'ASFT', 'LCW')),
    *_group('Études', 'Présences',
            (P.ATTENDANCE_VIEW, 'Voir la liste des présences', 'AST', 'LC'),
            (P.ATTENDANCE_OPEN, 'Ouvrir l’appel et afficher le code', 'AST', 'LCW', P.ATTENDANCE_VIEW),
            (P.ATTENDANCE_CLOSE, 'Clôturer l’appel', 'AST', 'LCW', P.ATTENDANCE_VIEW),
            (P.ATTENDANCE_CORRECT, 'Corriger une présence', 'AST', 'LCWS', P.ATTENDANCE_VIEW),
            (P.ATTENDANCE_ABSENCES_VIEW, 'Voir les justificatifs d’absence', 'AST', 'LC'),
            (P.ATTENDANCE_ABSENCES_DECIDE, 'Accepter ou refuser un justificatif', 'AST', 'LCW', P.ATTENDANCE_ABSENCES_VIEW),
            (P.ATTENDANCE_RULES, 'Régler les règles de présence', 'AS', 'WS')),
    *_group('Évaluations', 'Travaux pratiques et devoirs',
            (P.WORK_VIEW, 'Voir les travaux et les remises', 'ASFT', 'LC'),
            (P.WORK_CREATE, 'Créer un travail, ses critères et ses questions', 'ASFT', 'LCW', P.WORK_VIEW),
            (P.WORK_PUBLISH, 'Publier un travail', 'ASFT', 'LCW', P.WORK_VIEW),
            (P.WORK_STATE, 'Clôturer, corriger ou archiver un travail', 'ASFT', 'LCW', P.WORK_VIEW),
            (P.WORK_GROUPS, 'Former les groupes', 'ASFT', 'LCW', P.WORK_VIEW),
            (P.WORK_GRADE, 'Proposer une cote', 'ASFT', 'LCW', P.WORK_VIEW),
            (P.WORK_GRADE_AI, 'Demander une proposition de l’assistant', 'ASFT', 'LCW', P.WORK_VIEW, P.WORK_GRADE),
            (P.WORK_VALIDATE, 'Valider une cote de travail', 'ASFT', 'LCWS', P.WORK_VIEW),
            (P.WORK_REOPEN, 'Accorder un délai exceptionnel', 'ASFT', 'LCWS', P.WORK_VIEW),
            (P.WORK_SIMILARITY, 'Rechercher et examiner les ressemblances', 'ASFT', 'LCW', P.WORK_VIEW),
            (P.WORK_RESULTS_PUBLISH, 'Publier les résultats d’un travail', 'ASFT', 'LCWS', P.WORK_VIEW),
            (P.WORK_RESULTS_RETRACT, 'Retirer des résultats publiés', 'ASFT', 'LCWS', P.WORK_VIEW)),
    *_group('Évaluations', 'Cotes et examens',
            (P.MARKS_VIEW, 'Voir le cahier de cotes', 'AST', 'LC'),
            (P.MARKS_CREATE, 'Créer le cahier et ses pondérations', 'AST', 'LCW', P.MARKS_VIEW),
            (P.MARKS_OPEN, 'Ouvrir la saisie des cotes', 'AST', 'LCW', P.MARKS_VIEW),
            (P.MARKS_ENTER, 'Saisir et modifier les cotes', 'AST', 'LCWS', P.MARKS_VIEW),
            (P.MARKS_IMPORT, 'Reprendre les cotes des travaux', 'AST', 'LCW', P.MARKS_VIEW),
            (P.MARKS_EXAMS, 'Programmer et suivre les examens', 'AST', 'LCW', P.MARKS_VIEW),
            (P.MARKS_LOCK, 'Verrouiller le cahier de cotes', 'AST', 'LCWS', P.MARKS_VIEW),
            (P.MARKS_PUBLISH, 'Publier les résultats d’un cours', 'AST', 'LCWS', P.MARKS_VIEW),
            (P.MARKS_UNLOCK, 'Déverrouiller exceptionnellement', 'AS', 'LWS', P.MARKS_VIEW),
            (P.MARKS_RETRACT, 'Retirer des résultats publiés', 'AS', 'LWS', P.MARKS_VIEW)),
    *_group('Évaluations', 'Jury et délibération',
            (P.JURY_VIEW, 'Voir les sessions de jury', 'SF', 'L'),
            (P.JURY_CREATE, 'Créer une session et ses règles', 'S', 'LWS', P.JURY_VIEW),
            (P.JURY_MEMBERS, 'Choisir les membres du jury', 'S', 'LWS', P.JURY_VIEW),
            (P.JURY_EVALUATE, 'Calculer les résultats des étudiants', 'S', 'LW', P.JURY_VIEW),
            (P.JURY_VOTE, 'Siéger, voter et adopter les décisions', 'SF', 'LWS', P.JURY_VIEW),
            (P.JURY_MINUTES, 'Rédiger le procès-verbal', 'SF', 'LW', P.JURY_VIEW),
            (P.JURY_LOCK, 'Verrouiller la délibération', 'S', 'LWS', P.JURY_VIEW),
            (P.JURY_PUBLISH, 'Publier les décisions du jury', 'S', 'LWS', P.JURY_VIEW),
            (P.JURY_DOCUMENTS, 'Télécharger la grille et le palmarès', 'SF', 'L', P.JURY_VIEW)),
    *_group('Évaluations', 'Fin de cycle et grades',
            (P.GRADUATION_VIEW, 'Contrôler la fin du cycle et voir le registre des diplômés', 'ASFG', 'L'),
            (P.GRADUATION_CREDITS, 'Reconnaître des crédits acquis avant EduNova ou ailleurs', 'S', 'LWS', P.GRADUATION_VIEW),
            (P.GRADUATION_CONFER, 'Conférer le grade et l’inscrire au registre', 'S', 'LWS', P.GRADUATION_VIEW),
            (P.GRADUATION_WITHDRAW, 'Retirer un grade et annuler son diplôme', 'S', 'LWS', P.GRADUATION_VIEW)),
    *_group('Évaluations', 'Stages',
            (P.PLACEMENTS_VIEW, 'Voir les stages et les carnets', 'S', 'L'),
            (P.PLACEMENTS_CREATE, 'Créer un stage', 'S', 'LW', P.PLACEMENTS_VIEW),
            (P.PLACEMENTS_TRANSITION, 'Valider, arrêter ou terminer un stage', 'S', 'LW', P.PLACEMENTS_VIEW)),
    *_group('Évaluations', 'Mémoires et recherche',
            (P.RESEARCH_VIEW, 'Voir les projets de recherche', 'S', 'L'),
            (P.RESEARCH_CREATE, 'Ouvrir un projet et choisir le directeur', 'S', 'LW', P.RESEARCH_VIEW),
            (P.RESEARCH_TRANSITION, 'Faire avancer un projet', 'S', 'LW', P.RESEARCH_VIEW),
            (P.RESEARCH_REVIEW, 'Relire une version sans être directeur', 'S', 'LW', P.RESEARCH_VIEW),
            (P.RESEARCH_DEFENCE, 'Programmer une soutenance', 'S', 'LW', P.RESEARCH_VIEW),
            (P.RESEARCH_DEFENCE_RESULT, 'Enregistrer le résultat d’une soutenance', 'S', 'LWS', P.RESEARCH_VIEW)),
    *_group('Secrétariat', 'Demandes des étudiants',
            (P.REQUESTS_VIEW, 'Voir les demandes et leur historique', 'ASFG', ''),
            (P.REQUESTS_DASHBOARD, 'Voir le tableau de bord des demandes', 'ASFG', ''),
            (P.REQUESTS_ASSIGN, 'Confier une demande à un collègue', 'ASFG', 'W', P.REQUESTS_VIEW),
            (P.REQUESTS_DECIDE, 'Accepter, refuser ou demander un complément', 'ASFG', 'W', P.REQUESTS_VIEW),
            (P.REQUESTS_FULFIL, 'Marquer une demande comme satisfaite', 'ASFG', 'W', P.REQUESTS_VIEW)),
    *_group('Secrétariat', 'Documents officiels',
            (P.DOCUMENTS_VIEW, 'Voir les documents délivrés et leur historique', 'ASFG', ''),
            (P.DOCUMENTS_ISSUE, 'Délivrer un document officiel', 'ASFG', 'WS', P.DOCUMENTS_VIEW, P.REQUESTS_VIEW),
            (P.DOCUMENTS_TEMPLATES_CREATE, 'Préparer un modèle de document', 'ASF', 'W', P.DOCUMENTS_VIEW),
            (P.DOCUMENTS_TEMPLATES_PUBLISH, 'Publier un modèle de document', 'ASF', 'WS', P.DOCUMENTS_VIEW),
            (P.DOCUMENTS_REVOKE, 'Annuler un document délivré', 'ASF', 'WS', P.DOCUMENTS_VIEW)),
    *_group('Secrétariat', 'Communication et calendrier',
            (P.COMMUNICATION_ANNOUNCE, 'Publier une annonce', 'AST', 'CW'),
            (P.COMMUNICATION_RETRACT, 'Retirer une annonce', 'AST', 'CW'),
            (P.CALENDAR_CREATE, 'Ajouter un événement au calendrier', 'AST', 'CW'),
            (P.CALENDAR_MANAGE, 'Confirmer, reporter ou annuler un événement', 'AST', 'CW'),
            (P.OPERATIONS_DASHBOARD, 'Voir le tableau de bord des opérations', 'ASFT', '')),
    *_group('Finances', 'Consultation',
            (P.FINANCE_VIEW, 'Voir le tableau de bord et les soldes', 'ASOKU', ''),
            (P.FINANCE_STUDENT_VIEW, 'Voir le dossier financier d’un étudiant', 'ASOKU', '', P.FINANCE_VIEW),
            (P.FINANCE_RECEIPTS, 'Ouvrir et réimprimer un reçu', 'ASOKU', '', P.FINANCE_VIEW),
            (P.FINANCE_DRAWERS, 'Voir toutes les caisses', 'ASOU', '', P.FINANCE_VIEW)),
    *_group('Finances', 'Caisse',
            (P.FINANCE_CASH_OPEN, 'Ouvrir sa caisse', 'AOK', 'W', P.FINANCE_VIEW),
            (P.FINANCE_COLLECT, 'Encaisser un paiement', 'AOK', 'WS', P.FINANCE_VIEW, P.FINANCE_STUDENT_VIEW, P.FINANCE_RECEIPTS, P.FINANCE_CASH_OPEN),
            (P.FINANCE_CASH_CLOSE, 'Clôturer sa caisse', 'AOK', 'W', P.FINANCE_VIEW, P.FINANCE_CASH_OPEN),
            (P.FINANCE_REFUND, 'Rembourser ou annuler un reçu', 'AO', 'WS', P.FINANCE_VIEW, P.FINANCE_STUDENT_VIEW)),
    *_group('Finances', 'Frais et aides',
            (P.FINANCE_SCHEDULES, 'Préparer les barèmes de frais', 'AO', 'W', P.FINANCE_VIEW),
            (P.FINANCE_SCHEDULES_PUBLISH, 'Publier un barème', 'AO', 'WS', P.FINANCE_VIEW),
            (P.FINANCE_ASSESS, 'Affecter un barème à un étudiant', 'AO', 'W', P.FINANCE_VIEW, P.FINANCE_STUDENT_VIEW),
            (P.FINANCE_CREDITS, 'Accorder une réduction, une bourse ou un crédit', 'AO', 'WS', P.FINANCE_VIEW, P.FINANCE_STUDENT_VIEW),
            (P.FINANCE_SPONSORS, 'Créer un accord de prise en charge', 'AO', 'W', P.FINANCE_VIEW),
            (P.FINANCE_SPONSORS_APPLY, 'Appliquer une prise en charge', 'AO', 'WS', P.FINANCE_VIEW, P.FINANCE_STUDENT_VIEW),
            (P.FINANCE_PLANS, 'Accorder un échéancier', 'AO', 'WS', P.FINANCE_VIEW, P.FINANCE_STUDENT_VIEW)),
    *_group('Finances', 'Mobile Money',
            (P.FINANCE_ONLINE_VIEW, 'Suivre les paiements Mobile Money', 'ASOU', '', P.FINANCE_VIEW),
            (P.FINANCE_ONLINE_START, 'Lancer un paiement pour un étudiant', 'AO', 'W', P.FINANCE_ONLINE_VIEW),
            (P.FINANCE_ONLINE_CANCEL, 'Annuler un paiement en attente', 'AO', 'W', P.FINANCE_ONLINE_VIEW),
            (P.FINANCE_ONLINE_RECONCILE, 'Rapprocher un paiement', 'AO', 'WS', P.FINANCE_ONLINE_VIEW)),
    *_group('Services du campus', 'Salles et matériel',
            (P.ROOMS_MANAGE, 'Créer ou retirer une salle ou un équipement', 'AS', 'W'),
            (P.ROOMS_BOOKINGS_ALL, 'Voir toutes les réservations', 'ASU', ''),
            (P.ROOMS_BOOKINGS_CANCEL, 'Annuler la réservation d’un autre', 'AS', 'W', P.ROOMS_BOOKINGS_ALL),
            (P.ROOMS_ALLOCATE, 'Attribuer les salles aux cours et événements', 'AS', 'W'),
            (P.ROOMS_MAINTENANCE_ALL, 'Voir tous les signalements', 'ASU', ''),
            (P.ROOMS_MAINTENANCE, 'Traiter les pannes et réparations', 'AS', 'W', P.ROOMS_MAINTENANCE_ALL),
            (P.EVENTS_CAPACITY, 'Régler le nombre de places d’un événement', 'AS', 'W')),
    *_group('Services du campus', 'Bibliothèque',
            (P.LIBRARY_LOANS_ALL, 'Voir tous les emprunts', 'ASU', ''),
            (P.LIBRARY_BOOKS, 'Ajouter des livres et des exemplaires', 'AS', 'W'),
            (P.LIBRARY_RETURNS, 'Enregistrer un retour', 'AS', 'W', P.LIBRARY_LOANS_ALL),
            (P.LIBRARY_INCIDENTS, 'Signaler et réparer un exemplaire abîmé', 'AS', 'W', P.LIBRARY_LOANS_ALL),
            (P.LIBRARY_RULES, 'Régler la durée et le nombre d’emprunts', 'AS', 'WS')),
    *_group('Services du campus', 'Anciens étudiants',
            (P.ALUMNI_VERIFY, 'Vérifier les profils d’anciens', 'AS', 'WS'),
            (P.ALUMNI_OPPORTUNITIES, 'Publier et retirer des offres', 'AS', 'W')),
    *_group('Pilotage', 'Tableaux de bord et rapports',
            (P.ANALYTICS_VIEW, 'Voir les indicateurs', 'ASFTU', 'LC'),
            (P.ANALYTICS_REPORTS, 'Lire les rapports de direction', 'ASFU', 'L', P.ANALYTICS_VIEW),
            (P.ANALYTICS_EXPORT, 'Exporter les indicateurs', 'ASFTU', 'LCS', P.ANALYTICS_VIEW),
            (P.ANALYTICS_ARCHIVE, 'Archiver les indicateurs d’une période', 'ASFT', 'LCW', P.ANALYTICS_VIEW)),
    *_group('Pilotage', 'Qualité pédagogique',
            (P.QUALITY_VIEW, 'Voir l’analyse pédagogique d’un cours', 'ASFT', 'LC'),
            (P.QUALITY_OBJECTIVES, 'Relier objectifs, questions et examens', 'ASFT', 'LCW', P.QUALITY_VIEW)),
    *_group('Établissement', 'Organisation',
            (P.STRUCTURE_IDENTITY, 'Modifier le nom et l’identité de l’établissement', 'AS', 'WS'),
            (P.STRUCTURE_UNITS, 'Créer sections, facultés, départements et filières', 'ASF', 'LW'),
            (P.STRUCTURE_UNITS_RENAME, 'Renommer une section ou une faculté', 'ASF', 'LW'),
            (P.STRUCTURE_YEARS, 'Créer les années et semestres', 'AS', 'W'),
            (P.STRUCTURE_YEARS_RENAME, 'Renommer une année ou un semestre', 'AS', 'W'),
            (P.STRUCTURE_COHORTS, 'Créer les promotions', 'ASF', 'LW'),
            (P.STRUCTURE_COHORTS_RENAME, 'Renommer une promotion', 'ASF', 'LW'),
            (P.STRUCTURE_COHORTS_PLACE, 'Placer un étudiant dans une promotion', 'ASF', 'LW')),
    *_group('Établissement', 'Personnel et accès',
            (P.MEMBERS_VIEW, 'Voir la liste des membres', 'ASFU', 'L'),
            (P.MEMBERS_INVITE, 'Inviter un membre', 'ASF', 'LWS', P.MEMBERS_VIEW),
            (P.MEMBERS_STATE, 'Suspendre ou réactiver un membre', 'AS', 'WS', P.MEMBERS_VIEW),
            (P.MEMBERS_ROLE, 'Changer le rôle d’un membre', 'AS', 'WS', P.MEMBERS_VIEW)),
    *_group('Établissement', 'Réglages',
            (P.SETTINGS_ACCESS_VIEW, 'Voir les fonctions et permissions', 'A', ''),
            (P.SETTINGS_ACCESS, 'Créer et modifier les fonctions', 'A', 'WS', P.SETTINGS_ACCESS_VIEW),
            (P.SETTINGS_ASSIGN, 'Donner ou retirer une fonction à une personne', 'A', 'WS', P.SETTINGS_ACCESS_VIEW, P.MEMBERS_VIEW),
            (P.SETTINGS_HOLDS, 'Régler ce que chaque situation bloque', 'A', 'WS'),
            (P.SETTINGS_LICENSE, 'Gérer l’abonnement EduNova', 'A', 'WS'),
            (P.SETTINGS_RETENTION, 'Régler la durée de conservation des données', 'A', 'WS')),
)
ALL = frozenset(Permission)
LIMITABLE = frozenset(info.code for info in CATALOG if info.limitable)
OWN_COURSES = frozenset(info.code for info in CATALOG if info.own_courses)
_NEEDS = {info.code: info.needs for info in CATALOG}


def complete(permissions):
    """Ticking one box never leaves a screen half working: what it needs comes with it."""
    chosen = frozenset(permissions)
    while (grown := chosen.union(*(_NEEDS[code] for code in chosen))) != chosen:
        chosen = grown
    return chosen


def parse_permissions(codes):
    try:
        return complete(Permission(code) for code in codes)
    except ValueError as error:
        raise ValueError('access_unknown_permission') from error


# Where an institution starts. Everything but the owner and the student can be changed.
FIXED_ROLES = frozenset({'owner', 'student'})
DEFAULTS = {role: frozenset(info.code for info in CATALOG if role in info.roles) for role in ('rector', *_ROLES.values())}
DEFAULTS |= {'owner': ALL, 'student': frozenset()}

# Combinations worth a second look: the same person does a thing and undoes or approves it.
WATCHED_PAIRS = (
    (P.FINANCE_COLLECT, P.FINANCE_REFUND, 'La même personne encaisse et rembourse.'),
    (P.FINANCE_COLLECT, P.FINANCE_CREDITS, 'La même personne encaisse et accorde des réductions.'),
    (P.FINANCE_COLLECT, P.FINANCE_ONLINE_RECONCILE, 'La même personne encaisse et rapproche les paiements.'),
    (P.MARKS_ENTER, P.MARKS_UNLOCK, 'La même personne saisit les cotes et peut les déverrouiller.'),
    (P.MARKS_ENTER, P.JURY_PUBLISH, 'La même personne saisit les cotes et publie les décisions du jury.'),
    (P.GRADUATION_CREDITS, P.GRADUATION_CONFER, 'La même personne reconnaît des crédits et confère le grade.'),
    (P.ADMISSIONS_DOCUMENTS_REVIEW, P.ADMISSIONS_DECIDE, 'La même personne vérifie les pièces et décide de l’admission.'),
    (P.SETTINGS_ACCESS, P.FINANCE_COLLECT, 'La même personne règle les droits et tient une caisse.'),
)


_UNIVERSITY = {
    'owner': 'Responsable de l’établissement', 'rector': 'Recteur', 'admin': 'Secrétaire général administratif',
    'academic_admin': 'Secrétaire général académique', 'faculty_admin': 'Doyen de faculté', 'registrar': 'Apparitorat',
    'finance_officer': 'Administrateur du budget', 'cashier': 'Caissier', 'auditor': 'Auditeur',
    'teacher': 'Enseignant', 'student': 'Étudiant',
}
DEFAULT_TITLES = {**_UNIVERSITY, 'admin': 'Administrateur', 'academic_admin': 'Secrétaire académique',
                  'finance_officer': 'Responsable financier'}
# Titles only: applying a model never changes who may do what.
MODELS = {
    'university': ('Université, dirigée par un recteur', _UNIVERSITY),
    'institute': ('Institut supérieur, dirigé par un directeur général',
                  {**_UNIVERSITY, 'rector': 'Directeur général', 'faculty_admin': 'Chef de section'}),
}


def model_titles(code):
    if code not in MODELS:
        raise ValueError('access_unknown_model')
    return {role: title for role, title in MODELS[code][1].items() if role not in FIXED_ROLES}
