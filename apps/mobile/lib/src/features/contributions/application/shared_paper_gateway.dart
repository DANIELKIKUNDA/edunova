import 'dart:typed_data';

import '../domain/shared_paper.dart';

/// Something the student can act on, worded for the screen.
class SharedPaperFailure implements Exception {
  const SharedPaperFailure(this.message);
  final String message;
  @override
  String toString() => message;
}

class PaperOffer {
  const PaperOffer({
    required this.kind,
    required this.title,
    required this.courseName,
    required this.program,
    required this.level,
    required this.fileName,
    required this.mimeType,
    required this.bytes,
    this.academicYear = '',
  });

  final PaperKind kind;
  final String title;
  final String courseName;
  final String program;
  final String level;
  final String academicYear;
  final String fileName;
  final String mimeType;
  final Uint8List bytes;
}

abstract interface class SharedPaperGateway {
  Future<SharedPaper> share(PaperOffer offer);
  Future<List<SharedPaper>> forPromotion({required String program, required String level});
  Future<List<SharedPaper>> mine();
  Future<Uint8List> download(String paperId);
}
