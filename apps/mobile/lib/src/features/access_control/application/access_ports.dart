import '../domain/access_settings.dart';

abstract interface class AccessReadPort {
  Future<AccessSettings> settings(String institution);
  Future<HoldRules> holdRules(String institution);
}

abstract interface class AccessCommandPort {
  Future<void> saveProfile(String institution, AccessProfile? current,
      String title, Set<String> permissions);
  Future<void> applyModel(String institution, String code);
  Future<void> assign(
      String institution, String account, String profile, String? unit);
  Future<void> unassign(String institution, String assignment);
  Future<void> saveHoldRules(
      String institution, HoldRules current, Set<String> blocked);
}
