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
  financeOfficer;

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
  admissionCommittees,
  studentRecords,
  myStudentRecord,
  inviteMember,
  memberDirectory,
  academicRooms,
  courses,
  teachingManagement,
  jury,
  pedagogicalDashboard,
  institutionalDashboard,
  campusServices,
  physicalLibrary,
  events,
  alumni,
  renewLicense,
  finance,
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
  });

  final String institutionId, institutionName, accountId;
  final CampusWorkspaceRole role;
  final String? unitId;
  final DateTime verifiedAt;
  final int sessionRevision;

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
      unitId == other.unitId;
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
    final role = workspace.role;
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
        CampusWorkspaceAction.studentRecords,
      ],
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
