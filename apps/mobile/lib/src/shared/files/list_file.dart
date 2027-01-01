/// A spreadsheet the person chose. Read into memory, never kept.
class ListFile {
  const ListFile(this.name, this.bytes);
  final String name;
  final List<int> bytes;
}

/// Why a file could not be opened at all, whatever it holds.
String? spreadsheetRefusal(String code) => switch (code) {
      'spreadsheet_empty' => 'Cette liste est vide.',
      'spreadsheet_too_big' => 'Ce fichier est trop lourd (5 Mo au plus).',
      'spreadsheet_not_supported' =>
        'Ce fichier ne peut pas être lu. Dans Excel, enregistrez-le au format .xlsx, sans mot de passe.',
      _ => null,
    };
