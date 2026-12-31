/// What an institution can tick, as the server describes it.
class AccessPermission {
  const AccessPermission(this.code, this.module, this.label,
      {this.group = '',
      this.sensitive = false,
      this.writes = false,
      this.ownCourses = false,
      this.needs = const {}});
  final String code, module, group, label;
  final bool sensitive, writes, ownCourses;

  /// Boxes without which this one is useless.
  final Set<String> needs;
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

/// A situation that may weigh on a student, with what the institution lets it stop.
class HoldReason {
  const HoldReason(this.code, this.label, this.blocked);
  final String code, label;
  final Set<String> blocked;
}

class HoldRules {
  const HoldRules(this.version, this.reasons, this.processes);
  final int version;
  final List<HoldReason> reasons;
  final List<AccessChoice> processes;

  Map<String, Set<String>> withProcess(
          HoldReason reason, String process, bool blocked) =>
      {
        for (final r in reasons)
          r.code: {
            for (final code in r.blocked)
              if (r.code != reason.code || code != process) code,
            if (r.code == reason.code && blocked) process
          }
      };
}

/// Two powers one person should not hold together. A warning, never a refusal.
class WatchedPair {
  const WatchedPair(this.codes, this.message);
  final Set<String> codes;
  final String message;
}

class AccessSettings {
  const AccessSettings(
      {required this.permissions,
      required this.profiles,
      required this.models,
      required this.members,
      required this.assignments,
      required this.units,
      this.watched = const []});
  final List<AccessPermission> permissions;
  final List<AccessProfile> profiles;
  final List<AccessChoice> models, units;
  final List<AccessMember> members;
  final List<AccessAssignment> assignments;
  final List<WatchedPair> watched;

  List<String> get modules => {for (final p in permissions) p.module}.toList();
  List<AccessProfile> get functions =>
      profiles.where((p) => p.custom).toList();
  String titleOf(String key) =>
      profiles.where((p) => p.key == key).firstOrNull?.title ?? 'Fonction';

  List<AccessPermission> inModule(String module) =>
      permissions.where((p) => p.module == module).toList();

  /// Ticking a box also ticks what it needs.
  Set<String> tick(Set<String> chosen, Iterable<String> codes) {
    final result = {...chosen};
    void add(String code) {
      if (!result.add(code)) return;
      final needs = permissions.where((p) => p.code == code).firstOrNull?.needs;
      (needs ?? const <String>{}).forEach(add);
    }

    codes.forEach(add);
    return result;
  }

  /// Unticking a box also unticks what cannot work without it.
  Set<String> untick(Set<String> chosen, Iterable<String> codes) {
    final result = {...chosen};
    void remove(String code) {
      if (!result.remove(code)) return;
      permissions
          .where((p) => p.needs.contains(code))
          .forEach((p) => remove(p.code));
    }

    codes.forEach(remove);
    return result;
  }

  List<String> warnings(Set<String> chosen) => [
        for (final pair in watched)
          if (chosen.containsAll(pair.codes)) pair.message
      ];
}
