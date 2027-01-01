import 'dart:typed_data';

import '../domain/marks_list.dart';

abstract interface class MarksListQueries {
  /// The gradebook as it is, ready to fill and send back.
  Future<Uint8List> sheet(String institution, String book);

  /// Writes nothing. With an evaluation, only its marks are read.
  Future<CheckedMarks> check(
      String institution, String book, ListFile file, String? component);
}

abstract interface class MarksListCommands {
  Future<int> record(String institution, String book, ListFile file,
      String? component, String agreed, bool leaveOutWrong);
}
