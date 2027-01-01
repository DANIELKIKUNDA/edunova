import '../../content/domain/personal_document.dart';

/// What a student may offer to the promotion. Courses, notes and receipts stay private.
enum PaperKind {
  interrogation('interrogation', 'Interrogation', PersonalDocumentType.interrogation),
  exam('examen', 'Examen', PersonalDocumentType.exam),
  practical('tp', 'TP', PersonalDocumentType.exercise),
  tutorial('td', 'TD', PersonalDocumentType.exercise);

  const PaperKind(this.code, this.label, this.documentType);
  final String code;
  final String label;
  final PersonalDocumentType documentType;

  static PaperKind fromCode(String code) =>
      values.firstWhere((kind) => kind.code == code, orElse: () => interrogation);

  /// Null when this type of document cannot be shared.
  static PaperKind? suggestedFor(PersonalDocumentType type) => switch (type) {
        PersonalDocumentType.interrogation => interrogation,
        PersonalDocumentType.exam => exam,
        PersonalDocumentType.exercise => tutorial,
        _ => null,
      };
}

class SharedPaper {
  const SharedPaper({
    required this.id,
    required this.kind,
    required this.title,
    required this.courseName,
    required this.academicYear,
    required this.mimeType,
    required this.sizeBytes,
    required this.state,
    required this.reviewNote,
  });

  final String id;
  final PaperKind kind;
  final String title;
  final String courseName;
  final String academicYear;
  final String mimeType;
  final int sizeBytes;
  final String state;
  final String reviewNote;

  String get stateLabel => switch (state) {
        'approved' => 'Visible par ta promotion',
        'rejected' => 'Non retenue',
        _ => 'En cours de vérification par l’équipe',
      };

  String get fileName {
    final extension = switch (mimeType) {
      'application/pdf' => 'pdf',
      'image/png' => 'png',
      'image/webp' => 'webp',
      _ => 'jpg',
    };
    return 'epreuve-$id.$extension';
  }
}
