import '../domain/member_permissions.dart';

/// Pure presentation projection of the server-authoritative Campus policies.
/// These helpers choose available controls, never grant permission.
typedef CampusRow = Map<String, dynamic>;

/// Faculty administrators may only manage descendants of their assigned unit.
List<CampusRow> campusSetupScopedUnits(
  List<CampusRow> units,
  CampusRow membership,
) {
  if (membership['role'] != 'faculty_admin') {
    return units.where((unit) => unit['active'] == true).toList();
  }
  final root = membership['unit_id'];
  if (root is! String ||
      !units.any((u) => u['id'] == root && u['active'] == true)) {
    return const [];
  }
  final allowed = <String>{root};
  var changed = true;
  while (changed) {
    changed = false;
    for (final unit in units) {
      if (unit['active'] == true &&
          allowed.contains(unit['parent_id']) &&
          unit['id'] is String) {
        changed = allowed.add(unit['id'] as String) || changed;
      }
    }
  }
  return units
      .where((u) => allowed.contains(u['id']) && u['active'] == true)
      .toList();
}

const campusStructureRoles = {
  'owner',
  'rector',
  'admin',
  'academic_admin',
  'faculty_admin',
};
/// The organisation page opens for whoever may change at least one thing on it.
bool campusMayOrganize(CampusRow membership) =>
    const [
      'structure.identity', 'structure.units', 'structure.units_rename',
      'structure.years', 'structure.years_rename', 'structure.cohorts',
      'structure.cohorts_rename', 'structure.cohorts_place', 'curricula.create',
      'members.invite', 'members.state', 'members.role',
    ].any((permission) => memberMay(membership, permission,
        byRole: campusStructureRoles.contains(membership['role'])));
const campusCurriculumRoles = {'owner', 'rector', 'admin', 'academic_admin'};

/// Mirrors the server's effective-year rule. A cohort may belong to an
/// academic year itself or one of its semesters/terms, including later years.
List<CampusRow> campusSetupCompatibleCohorts(
  CampusRow curriculum,
  List<CampusRow> cohorts,
  List<CampusRow> periods,
) {
  final byId = {for (final p in periods) p['id']: p};
  final effective = byId[curriculum['effective_academic_year_id']];
  if (effective == null || effective['kind'] != 'academic_year') return [];
  final start = DateTime.tryParse((effective['starts_on'] ?? '').toString());
  if (start == null) return [];
  bool eligible(CampusRow cohort) {
    if (cohort['active'] != true ||
        cohort['program_unit_id'] != curriculum['program_unit_id']) {
      return false;
    }
    final seen = <Object?>{};
    Object? periodId = cohort['academic_period_id'];
    while (periodId != null && seen.add(periodId)) {
      final period = byId[periodId];
      if (period == null || period['active'] != true) return false;
      if (period['kind'] == 'academic_year') {
        final date = DateTime.tryParse((period['starts_on'] ?? '').toString());
        return date != null && !date.isBefore(start);
      }
      periodId = period['parent_id'];
    }
    return false;
  }

  return cohorts.where(eligible).toList();
}

List<String> campusAssignableRoles(Object? actorRole) => switch (actorRole) {
      'owner' => const [
          'rector',
          'admin',
          'academic_admin',
          'faculty_admin',
          'teacher',
          'student',
          'auditor', 'cashier', 'finance_officer', 'registrar',
        ],
      'rector' => const [
          'admin',
          'academic_admin',
          'faculty_admin',
          'teacher',
          'student',
          'auditor', 'cashier', 'finance_officer', 'registrar',
        ],
      'admin' => const ['faculty_admin','teacher','student','auditor','cashier','finance_officer','registrar'],
      'academic_admin' => const [
          'faculty_admin',
          'teacher',
          'student',
          'auditor',
          'registrar'
        ],
      'faculty_admin' => const ['teacher', 'student'],
      _ => const [],
    };

bool campusMayManageMember(CampusRow actor, CampusRow member) {
  if (!campusCurriculumRoles.contains(actor['role']) ||
      actor['account_id'] == null ||
      member['account_id'] == null ||
      actor['account_id'] == member['account_id']) {
    return false;
  }
  return campusAssignableRoles(actor['role']).contains(member['role']);
}

/// Presentation-only hierarchy: show each authorized parent before its children.
/// A scoped root whose parent was withheld by the server is still a root here.
/// Unknown, duplicate or cyclic rows cannot trap navigation in recursion.
List<({CampusRow row, int depth})> campusSetupHierarchy(List<CampusRow> rows) {
  final byId = <String, CampusRow>{};
  for (final row in rows) {
    final id = row['id'];
    if (id is String && id.isNotEmpty) byId.putIfAbsent(id, () => row);
  }
  final children = <String?, List<CampusRow>>{};
  for (final row in byId.values) {
    final parent = row['parent_id'];
    final root =
        parent is String && byId.containsKey(parent) && parent != row['id']
            ? parent
            : null;
    children.putIfAbsent(root, () => []).add(row);
  }
  for (final siblings in children.values) {
    siblings.sort((a, b) {
      final byName = (a['name'] ?? '')
          .toString()
          .toLowerCase()
          .compareTo((b['name'] ?? '').toString().toLowerCase());
      return byName != 0
          ? byName
          : (a['id'] as String).compareTo(b['id'] as String);
    });
  }
  final result = <({CampusRow row, int depth})>[];
  final seen = <String>{};
  void visit(CampusRow row, int depth) {
    final id = row['id'] as String;
    if (!seen.add(id)) return;
    result.add((row: row, depth: depth));
    for (final child in children[id] ?? <CampusRow>[]) {
      visit(child, depth + 1);
    }
  }

  for (final row in children[null] ?? <CampusRow>[]) {
    visit(row, 0);
  }
  for (final row in byId.values) {
    visit(row, 0);
  }
  return result;
}

/// A function created by the institution may invite too: the server then checks
/// that nobody gives more than they hold.
List<String> campusOfferedRoles(CampusRow actor) {
  final byRole = campusAssignableRoles(actor['role']);
  return byRole.isEmpty && memberMay(actor, 'members.invite', byRole: false)
      ? const [
          'teacher',
          'student',
          'registrar',
          'cashier',
          'finance_officer',
          'auditor'
        ]
      : byRole;
}
