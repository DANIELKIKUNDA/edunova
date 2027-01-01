import '../domain/daily_work.dart';

abstract interface class DailyWorkReadPort {
  Future<DayOfWork> today(String institution);
  Future<RequestQueue> requests(String institution);
}

abstract interface class HelpDeskCommandPort {
  Future<void> move(
      String institution, DeskRequest request, String state, String note);
  Future<void> answer(String institution, DeskRequest request, String note);
  Future<void> issueDocument(
      String institution, DeskRequest request, String title);
}
