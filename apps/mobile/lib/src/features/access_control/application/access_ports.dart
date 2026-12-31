import '../domain/access_settings.dart';
import '../domain/student_holds.dart';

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
      String institution, HoldRules current, Map<String, Set<String>> blocked);
}

abstract interface class StudentHoldsReadPort {
  Future<StudentHolds> studentHolds(String institution, String student);
}

abstract interface class StudentHoldsCommandPort {
  Future<void> placeHold(String institution, String student, String reason,
      Set<String> processes, DateTime? expiresOn);
  Future<void> releaseHold(
      String institution, String student, String hold, String note);
  Future<void> grantWaiver(String institution, String student, String reason,
      Set<String> processes, DateTime until);
}
