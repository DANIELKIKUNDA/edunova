/// Read-model vocabulary for the institutional workspace.
///
/// These capabilities determine *which existing entry points to present*.
/// They are not permission tokens: the server remains the authority for
/// every institutional read and write, including deep-linked requests.
enum CampusWorkspaceRole {
  owner,
  rector,
  admin,
  academicAdmin,
  facultyAdmin,
  teacher,
  student,
  auditor,
  cashier,
  financeOfficer,
  registrar;

  static CampusWorkspaceRole? fromWire(Object? value) => switch (value) {
        'owner' => owner,
        'rector' => rector,
        'admin' => admin,
        'academic_admin' => academicAdmin,
        'faculty_admin' => facultyAdmin,
        'teacher' => teacher,
        'student' => student,
        'auditor' => auditor,
        'cashier' => cashier,
        'finance_officer' => financeOfficer,
        'registrar' => registrar,
        _ => null,
      };

  String get wireValue => switch (this) {
        academicAdmin => 'academic_admin',
        financeOfficer => 'finance_officer',
        facultyAdmin => 'faculty_admin',
        _ => name,
      };
}

enum CampusWorkspaceAction {
  organization,
  admissions,
  admissionQueue,
  admissionCommittees,
  studentSearch,
  studentRecords,
  myStudentRecord,
  inviteMember,
  memberDirectory,
  academicRooms,
  courses,
  teachingManagement,
  jury,
  resits,
  graduation,
  pedagogicalDashboard,
  institutionalDashboard,
  campusServices,
  physicalLibrary,
  events,
  alumni,
  renewLicense,
  finance,
  accessSettings,
  helpDesk,
}

enum CampusWorkspaceGroup { organization, pedagogy, finance, services, license }

/// Fresh, transient, account-bound server projection. There is intentionally
/// no local storage representation for this model.
class CampusWorkspace {
  const CampusWorkspace({
    required this.institutionId,
    required this.institutionName,
    required this.accountId,
    required this.role,
    required this.unitId,
    required this.verifiedAt,
    this.sessionRevision = 0,
    this.titles = const [],
    this.permissions,
  });

  final String institutionId, institutionName, accountId;
  final CampusWorkspaceRole role;
  final String? unitId;
  final DateTime verifiedAt;
  final int sessionRevision;

  /// The names this institution gives to the member's functions.
  final List<String> titles;

  /// What the institution ticked for this member. Null with an older server.
  final Set<String>? permissions;

  bool may(String permission) => permissions?.contains(permission) ?? false;

  /// For a control on a page already open: with an older server, the page's own rule stands.
  bool can(String permission) => permissions?.contains(permission) ?? true;

  bool get hasValidScope =>
      role != CampusWorkspaceRole.facultyAdmin ||
      (unitId != null && unitId!.isNotEmpty);

  /// A role or scope change requires the member to review the new workspace
  /// before opening a previously offered destination.
  bool sameAuthorization(CampusWorkspace other) =>
      institutionId == other.institutionId &&
      accountId == other.accountId &&
      sessionRevision == other.sessionRevision &&
      role == other.role &&
      unitId == other.unitId &&
      (permissions == null) == (other.permissions == null) &&
      (permissions ?? const {}).length == (other.permissions ?? const {}).length &&
      (permissions ?? const {}).containsAll(other.permissions ?? const {});
}

/// Pure navigation projection, kept out of Flutter widgets. Matches the
/// existing institutional routes and their backend role gates.
class CampusWorkspacePolicy {
  const CampusWorkspacePolicy._();

  static const _administration = {
    CampusWorkspaceRole.owner,
    CampusWorkspaceRole.rector,
    CampusWorkspaceRole.admin,
    CampusWorkspaceRole.academicAdmin,
  };
  static const _license = {
    CampusWorkspaceRole.owner,
    CampusWorkspaceRole.rector,
    CampusWorkspaceRole.admin,
  };

  static List<CampusWorkspaceAction> actions(CampusWorkspace workspace) {
    if (!workspace.hasValidScope) return const [];
    final byRole = _forRole(workspace.role);
    final ticked = workspace.permissions;
    if (ticked == null) return byRole;
    final student = workspace.role == CampusWorkspaceRole.student;
    return List.unmodifiable([
      for (final action in byRole)
        if (student || !_byPermission.containsKey(action)) action,
      for (final entry in _byPermission.entries)
        if (!student && entry.value.any(ticked.contains)) entry.key,
    ]);
  }

  /// Entries that follow the boxes ticked by the institution, not the role.
  static const _byPermission = {
    CampusWorkspaceAction.studentSearch: {'student.open'},
    CampusWorkspaceAction.studentRecords: {'records.view'},
    CampusWorkspaceAction.helpDesk: {'requests.view'},
    CampusWorkspaceAction.finance: {'finance.view'},
    CampusWorkspaceAction.accessSettings: {
      'settings.access_view',
      'settings.holds'
    },
    CampusWorkspaceAction.organization: {
      'structure.identity',
      'structure.units',
      'structure.units_rename',
      'structure.years',
      'structure.years_rename',
      'structure.cohorts',
      'structure.cohorts_rename',
      'structure.cohorts_place',
      'members.state',
      'members.role',
    },
    CampusWorkspaceAction.inviteMember: {'members.invite'},
    CampusWorkspaceAction.memberDirectory: {'members.view'},
    CampusWorkspaceAction.admissions: {'campaigns.view'},
    CampusWorkspaceAction.admissionQueue: {'admissions.view'},
    CampusWorkspaceAction.admissionCommittees: {
      'admissions.vote',
      'admissions.committee'
    },
    CampusWorkspaceAction.academicRooms: {'rooms.allocate'},
    CampusWorkspaceAction.teachingManagement: {
      'courses.view_all',
      'courses.sessions',
      'marks.view',
      'attendance.view'
    },
    CampusWorkspaceAction.jury: {'jury.view'},
    CampusWorkspaceAction.resits: {'jury.view', 'marks.enter'},
    CampusWorkspaceAction.graduation: {'graduation.view'},
    CampusWorkspaceAction.institutionalDashboard: {'analytics.reports'},
    CampusWorkspaceAction.renewLicense: {'settings.license'},
  };

  static List<CampusWorkspaceAction> _forRole(CampusWorkspaceRole role) {
    final registrar = role == CampusWorkspaceRole.registrar;
    final institutionalAdmin = _administration.contains(role);
    final structuralAdmin =
        institutionalAdmin || role == CampusWorkspaceRole.facultyAdmin;
    return List.unmodifiable([
      if (structuralAdmin) ...[
        CampusWorkspaceAction.organization,
        CampusWorkspaceAction.admissions,
        CampusWorkspaceAction.inviteMember,
      ],
      if (role == CampusWorkspaceRole.auditor)
        CampusWorkspaceAction.memberDirectory,
      if (institutionalAdmin) ...[
        CampusWorkspaceAction.academicRooms,
      ],
      if (structuralAdmin || registrar) CampusWorkspaceAction.admissionQueue,
      if (institutionalAdmin ||
          registrar ||
          role == CampusWorkspaceRole.cashier ||
          role == CampusWorkspaceRole.financeOfficer)
        CampusWorkspaceAction.studentSearch,
      if (institutionalAdmin || registrar) CampusWorkspaceAction.studentRecords,
      if (structuralAdmin || role == CampusWorkspaceRole.teacher)
        CampusWorkspaceAction.admissionCommittees,
      if (role == CampusWorkspaceRole.student)
        CampusWorkspaceAction.myStudentRecord,
      if (role == CampusWorkspaceRole.teacher ||
          role == CampusWorkspaceRole.student)
        CampusWorkspaceAction.courses,
      if (structuralAdmin ||
          role == CampusWorkspaceRole.teacher ||
          role == CampusWorkspaceRole.student)
        CampusWorkspaceAction.teachingManagement,
      if (const {
        CampusWorkspaceRole.owner,
        CampusWorkspaceRole.rector,
        CampusWorkspaceRole.academicAdmin,
        CampusWorkspaceRole.student,
      }.contains(role))
        CampusWorkspaceAction.jury,
      if (const {
        CampusWorkspaceRole.owner,
        CampusWorkspaceRole.rector,
        CampusWorkspaceRole.academicAdmin,
        CampusWorkspaceRole.teacher,
        CampusWorkspaceRole.student,
      }.contains(role))
        CampusWorkspaceAction.resits,
      if (role == CampusWorkspaceRole.teacher)
        CampusWorkspaceAction.pedagogicalDashboard,
      if (structuralAdmin || role == CampusWorkspaceRole.auditor)
        CampusWorkspaceAction.institutionalDashboard,
      CampusWorkspaceAction.campusServices,
      CampusWorkspaceAction.physicalLibrary,
      CampusWorkspaceAction.events,
      CampusWorkspaceAction.alumni,
      if (const {CampusWorkspaceRole.owner,CampusWorkspaceRole.rector,CampusWorkspaceRole.admin,
        CampusWorkspaceRole.academicAdmin,CampusWorkspaceRole.auditor,CampusWorkspaceRole.cashier,
        CampusWorkspaceRole.financeOfficer,CampusWorkspaceRole.student}.contains(role))
        CampusWorkspaceAction.finance,
      if (_license.contains(role)) CampusWorkspaceAction.renewLicense,
    ]);
  }
}
