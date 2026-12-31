/// What an institution can tick, as the server describes it.
class AccessPermission {
  const AccessPermission(this.code, this.module, this.label,
      {this.sensitive = false});
  final String code, module, label;
  final bool sensitive;
}

class AccessProfile {
  const AccessProfile(
      {required this.key,
      required this.title,
      required this.permissions,
      required this.version,
      this.custom = false,
      this.fixed = false});
  final String key, title;
  final Set<String> permissions;
  final int version;
  final bool custom, fixed;
}

class AccessMember {
  const AccessMember(this.accountId, this.name, this.role);
  final String accountId, name, role;
}

class AccessAssignment {
  const AccessAssignment(this.id, this.accountId, this.profileKey, this.unit);
  final String id, accountId, profileKey;
  final String? unit;
}

typedef AccessChoice = ({String code, String label});

class HoldProcess {
  const HoldProcess(this.code, this.label, {required this.blocked});
  final String code, label;
  final bool blocked;
}

class HoldRules {
  const HoldRules(this.version, this.processes);
  final int version;
  final List<HoldProcess> processes;
}

class AccessSettings {
  const AccessSettings(
      {required this.permissions,
      required this.profiles,
      required this.models,
      required this.members,
      required this.assignments,
      required this.units});
  final List<AccessPermission> permissions;
  final List<AccessProfile> profiles;
  final List<AccessChoice> models, units;
  final List<AccessMember> members;
  final List<AccessAssignment> assignments;

  List<String> get modules => {for (final p in permissions) p.module}.toList();
  List<AccessProfile> get functions =>
      profiles.where((p) => p.custom).toList();
  String titleOf(String key) =>
      profiles.where((p) => p.key == key).firstOrNull?.title ?? 'Fonction';
}
