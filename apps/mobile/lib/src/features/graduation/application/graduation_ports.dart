import 'dart:typed_data';

import '../domain/graduation.dart';

abstract interface class GraduationQueries {
  Future<GraduationBoard> board(String institution);

  /// Writes nothing.
  Future<CheckedGraduates> check(String institution, DegreeTerms terms);
  Future<List<Degree>> mine(String institution);
  Future<Uint8List> diploma(String institution, String document);

  /// One file for the printer.
  Future<Uint8List> diplomas(String institution, List<String> degrees);
}

abstract interface class GraduationCommands {
  Future<int> confer(String institution, DegreeTerms terms, String agreed);
  Future<void> recognise(String institution, String cohort,
      List<String> students, double credits, String reason);

  /// How many were prepared, and how many a hold stopped.
  Future<(int, int)> prepareDiplomas(String institution, List<String> degrees);
  Future<void> withdraw(String institution, String degree, String reason);
}
