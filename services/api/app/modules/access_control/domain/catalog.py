"""Every permission an institution can tick. A box exists here only if the server obeys it."""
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
    RECORDS_ENROL = 'records.enrol'
    RECORDS_CORRECT = 'records.correct'
    RECORDS_STATE = 'records.state'
    REQUESTS_HANDLE = 'requests.handle'
    DOCUMENTS_ISSUE = 'documents.issue'
    DOCUMENTS_TEMPLATES = 'documents.templates'
    DOCUMENTS_REVOKE = 'documents.revoke'
    FINANCE_VIEW = 'finance.view'
    FINANCE_CASH = 'finance.cash'
    FINANCE_MANAGE = 'finance.manage'
    FINANCE_ONLINE = 'finance.online'
    SETTINGS_ACCESS = 'settings.access'
    SETTINGS_HOLDS = 'settings.holds'


@dataclass(frozen=True)
class PermissionInfo:
    code: Permission
    module: str
    label: str
    limitable: bool = False  # may be given for one section, faculty or programme only
    sensitive: bool = False


P = Permission
_FILE, _RECORDS, _REQUESTS = 'Dossier étudiant', 'Inscriptions', 'Demandes et documents'
_FINANCE, _SETTINGS = 'Finances', 'Réglages de l’établissement'
CATALOG = (
    PermissionInfo(P.STUDENT_OPEN, _FILE, 'Trouver un étudiant et ouvrir son dossier', True),
    PermissionInfo(P.STUDENT_CONTACTS, _FILE, 'Voir le téléphone et l’e-mail', True),
    PermissionInfo(P.STUDENT_ACADEMICS, _FILE, 'Voir les cours et les cotes publiées', True),
    PermissionInfo(P.STUDENT_ATTENDANCE, _FILE, 'Voir les présences', True),
    PermissionInfo(P.STUDENT_FINANCE_STATUS, _FILE, 'Voir si les frais sont en ordre', True),
    PermissionInfo(P.STUDENT_FINANCE, _FILE, 'Voir les montants des frais', True, True),
    PermissionInfo(P.STUDENT_REQUESTS, _FILE, 'Voir ses demandes', True),
    PermissionInfo(P.STUDENT_DOCUMENTS, _FILE, 'Voir ses documents délivrés', True),
    PermissionInfo(P.STUDENT_HISTORY, _FILE, 'Voir l’historique du dossier', True),
    PermissionInfo(P.RECORDS_VIEW, _RECORDS, 'Voir les inscriptions et la liste des étudiants', True),
    PermissionInfo(P.RECORDS_ENROL, _RECORDS, 'Matriculer et réinscrire', True),
    PermissionInfo(P.RECORDS_CORRECT, _RECORDS, 'Corriger une identité', True, True),
    PermissionInfo(P.RECORDS_STATE, _RECORDS, 'Suspendre, réactiver ou clôturer', True, True),
    PermissionInfo(P.REQUESTS_HANDLE, _REQUESTS, 'Traiter les demandes des étudiants'),
    PermissionInfo(P.DOCUMENTS_ISSUE, _REQUESTS, 'Délivrer un document officiel', sensitive=True),
    PermissionInfo(P.DOCUMENTS_TEMPLATES, _REQUESTS, 'Publier les modèles de documents', sensitive=True),
    PermissionInfo(P.DOCUMENTS_REVOKE, _REQUESTS, 'Annuler un document délivré', sensitive=True),
    PermissionInfo(P.FINANCE_VIEW, _FINANCE, 'Consulter les finances'),
    PermissionInfo(P.FINANCE_ONLINE, _FINANCE, 'Suivre les paiements Mobile Money'),
    PermissionInfo(P.FINANCE_CASH, _FINANCE, 'Tenir une caisse et encaisser', sensitive=True),
    PermissionInfo(P.FINANCE_MANAGE, _FINANCE, 'Gérer les frais, rabais, échéanciers et remboursements', sensitive=True),
    PermissionInfo(P.SETTINGS_ACCESS, _SETTINGS, 'Régler les rôles et permissions', sensitive=True),
    PermissionInfo(P.SETTINGS_HOLDS, _SETTINGS, 'Régler ce qu’une dette bloque', sensitive=True),
)
ALL = frozenset(Permission)
LIMITABLE = frozenset(info.code for info in CATALOG if info.limitable)

# Ticking one box never leaves a screen half working: what it needs comes with it.
_NEEDS = {
    **{code: {P.STUDENT_OPEN} for code in LIMITABLE - {P.STUDENT_OPEN}},
    **{code: {P.STUDENT_OPEN, P.RECORDS_VIEW} for code in (P.RECORDS_ENROL, P.RECORDS_CORRECT, P.RECORDS_STATE)},
    P.STUDENT_FINANCE: {P.STUDENT_OPEN, P.STUDENT_FINANCE_STATUS},
    P.FINANCE_ONLINE: {P.FINANCE_VIEW},
    P.FINANCE_CASH: {P.FINANCE_VIEW},
    P.FINANCE_MANAGE: {P.FINANCE_VIEW, P.FINANCE_CASH},
}


def complete(permissions):
    chosen = frozenset(permissions)
    return chosen.union(*(_NEEDS.get(code, ()) for code in chosen))


def parse_permissions(codes):
    try:
        return complete(Permission(code) for code in codes)
    except ValueError as error:
        raise ValueError('access_unknown_permission') from error


_STUDENT_READ = frozenset(code for code in ALL if code.startswith('student.'))
_REGISTRAR = (_STUDENT_READ - {P.STUDENT_FINANCE}) | {
    P.RECORDS_VIEW, P.RECORDS_ENROL, P.RECORDS_CORRECT, P.RECORDS_STATE, P.REQUESTS_HANDLE, P.DOCUMENTS_ISSUE}
_DESK = {P.REQUESTS_HANDLE, P.DOCUMENTS_ISSUE, P.DOCUMENTS_TEMPLATES, P.DOCUMENTS_REVOKE}

# Where an institution starts. Everything but the owner and the student can be changed.
DEFAULTS = {
    'owner': ALL,
    'rector': ALL,
    'admin': ALL,
    'academic_admin': ALL - {P.FINANCE_CASH, P.FINANCE_MANAGE, P.SETTINGS_ACCESS, P.SETTINGS_HOLDS},
    'faculty_admin': frozenset((_STUDENT_READ - {P.STUDENT_FINANCE, P.STUDENT_FINANCE_STATUS, P.STUDENT_HISTORY}) | _DESK),
    'registrar': frozenset(_REGISTRAR),
    'finance_officer': frozenset({P.STUDENT_OPEN, P.STUDENT_CONTACTS, P.STUDENT_FINANCE_STATUS, P.STUDENT_FINANCE,
                                  P.FINANCE_VIEW, P.FINANCE_CASH, P.FINANCE_MANAGE, P.FINANCE_ONLINE}),
    'cashier': frozenset({P.STUDENT_OPEN, P.STUDENT_FINANCE_STATUS, P.STUDENT_FINANCE, P.FINANCE_VIEW, P.FINANCE_CASH}),
    'auditor': frozenset({P.FINANCE_VIEW, P.FINANCE_ONLINE}),
    'teacher': frozenset(),
    'student': frozenset(),
}
FIXED_ROLES = frozenset({'owner', 'student'})

_UNIVERSITY = {
    'owner': 'Responsable de l’établissement', 'rector': 'Recteur', 'admin': 'Secrétaire général administratif',
    'academic_admin': 'Secrétaire général académique', 'faculty_admin': 'Doyen de faculté', 'registrar': 'Apparitorat',
    'finance_officer': 'Administrateur du budget', 'cashier': 'Caissier', 'auditor': 'Auditeur',
    'teacher': 'Enseignant', 'student': 'Étudiant',
}
DEFAULT_TITLES = {**_UNIVERSITY, 'admin': 'Administrateur', 'academic_admin': 'Administrateur académique',
                  'faculty_admin': 'Administrateur de faculté', 'finance_officer': 'Responsable financier'}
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
