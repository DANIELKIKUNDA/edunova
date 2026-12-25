import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:pdfrx/pdfrx.dart';

import '../infrastructure/campus_tp_gateway.dart';

/// Role of the signed-in person in a campus, as the server reports it.
enum CampusCourseRole { teacher, student, other }

CampusCourseRole campusRole(Object? role) => switch (role?.toString()) {
      'teacher' => CampusCourseRole.teacher,
      'student' => CampusCourseRole.student,
      _ => CampusCourseRole.other,
    };

Map<String, dynamic> asMap(Object? value) =>
    value is Map ? Map<String, dynamic>.from(value) : <String, dynamic>{};

List<Map<String, dynamic>> asMaps(Object? value) =>
    value is List ? value.map(asMap).toList(growable: false) : const [];

/// A date from the API (ISO 8601, UTC) shown in the device's local time.
String campusDate(Object? iso) {
  final parsed = iso == null ? null : DateTime.tryParse(iso.toString());
  if (parsed == null) return '—';
  final d = parsed.toLocal();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(d.day)}/${two(d.month)}/${d.year} à ${two(d.hour)}h${two(d.minute)}';
}

String campusScore(Object? value) {
  if (value is! num) return '—';
  return value == value.roundToDouble() ? value.toInt().toString() : value.toStringAsFixed(1);
}

String tpStateLabel(Object? state) => switch (state?.toString()) {
      'draft' => 'Brouillon',
      'scheduled' => 'Programmé',
      'published' => 'Ouvert',
      'closed' => 'Dépôts fermés',
      'grading' => 'En correction',
      'results_published' => 'Résultats publiés',
      'archived' => 'Archivé',
      _ => 'Inconnu',
    };

String submissionStatusLabel(Object? status) => switch (status?.toString()) {
      'submitted' => 'Déposé',
      'late' => 'Déposé en retard',
      'graded' => 'Noté',
      'not_submitted' => 'Pas encore déposé',
      _ => '—',
    };

Color submissionStatusColor(BuildContext context, Object? status) {
  final scheme = Theme.of(context).colorScheme;
  return switch (status?.toString()) {
    'submitted' => scheme.primary,
    'late' => scheme.tertiary,
    'graded' => scheme.secondary,
    _ => scheme.outline,
  };
}

/// Lets the person pick one PDF or photo, read into memory for upload.
Future<({String name, List<int> bytes})?> pickCampusFile() async {
  final result = await FilePicker.platform.pickFiles(
    allowMultiple: false,
    withData: true,
    type: FileType.custom,
    allowedExtensions: const ['pdf', 'jpg', 'jpeg', 'png', 'webp'],
  );
  if (result == null || result.files.isEmpty) return null;
  final picked = result.files.single;
  final bytes = picked.bytes;
  if (bytes == null || bytes.isEmpty) return null;
  return (name: picked.name, bytes: bytes);
}

void showCampusMessage(BuildContext context, String message) {
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
}

/// Shows a downloaded PDF or picture inside the app.
class CampusFileViewerPage extends StatelessWidget {
  const CampusFileViewerPage({super.key, required this.file});
  final CampusFile file;

  @override
  Widget build(BuildContext context) {
    final Widget body;
    if (file.isPdf) {
      body = PdfViewer.data(file.bytes, sourceName: file.name);
    } else if (file.isImage) {
      body = InteractiveViewer(maxScale: 5, child: Center(child: Image.memory(file.bytes)));
    } else {
      body = const Center(child: Text('Ce type de fichier ne peut pas être affiché.'));
    }
    return Scaffold(appBar: AppBar(title: Text(file.name)), body: body);
  }
}

Future<void> openCampusFile(BuildContext context, Future<CampusFile> Function() load) async {
  try {
    final file = await load();
    if (!context.mounted) return;
    await Navigator.of(context).push(MaterialPageRoute<void>(
      builder: (_) => CampusFileViewerPage(file: file),
    ));
  } on Object catch (error) {
    if (context.mounted) showCampusMessage(context, campusTpError(error));
  }
}

/// Common shell for a loading/error/data async view with pull to refresh.
class CampusAsyncBody<T> extends StatelessWidget {
  const CampusAsyncBody({super.key, required this.value, required this.onRefresh, required this.builder});
  final AsyncSnapshot<T> value;
  final Future<void> Function() onRefresh;
  final Widget Function(T data) builder;

  @override
  Widget build(BuildContext context) {
    if (value.hasError) {
      return Center(child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(campusTpError(value.error!), textAlign: TextAlign.center),
          const SizedBox(height: 12),
          OutlinedButton(onPressed: onRefresh, child: const Text('Réessayer')),
        ]),
      ));
    }
    if (!value.hasData) return const Center(child: CircularProgressIndicator());
    return RefreshIndicator(onRefresh: onRefresh, child: builder(value.data as T));
  }
}
