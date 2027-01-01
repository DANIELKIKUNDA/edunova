/// What the institution ticked for this member, read from the raw membership row.
/// With an older server the list is absent and the role still decides (`byRole`).
bool memberMay(Map<dynamic, dynamic>? membership, String permission,
    {required bool byRole}) {
  final ticked = membership?['permissions'];
  if (membership?['role'] == 'student' || ticked is! List) return byRole;
  return ticked.contains(permission);
}
