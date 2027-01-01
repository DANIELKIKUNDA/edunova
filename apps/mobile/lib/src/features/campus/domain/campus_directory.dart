import 'campus_workspace.dart';

enum CampusDirectoryMemberState {
  invited,
  active,
  suspended,
  revoked;

  static CampusDirectoryMemberState? fromWire(Object? value) => switch (value) {
        'invited' => invited,
        'active' => active,
        'suspended' => suspended,
        'revoked' => revoked,
        _ => null,
      };
}

class CampusDirectoryMember {
  const CampusDirectoryMember({
    required this.accountId,
    required this.role,
    required this.state,
    required this.unitId,
    this.name,
  });

  final String accountId;
  final CampusWorkspaceRole role;
  final CampusDirectoryMemberState state;
  final String? unitId, name;
}

/// Transient institutional query projection; never an offline directory.
class CampusDirectory {
  CampusDirectory({
    required this.workspace,
    required List<CampusDirectoryMember> members,
  }) : members = List.unmodifiable(members);

  final CampusWorkspace workspace;
  final List<CampusDirectoryMember> members;
}
