import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../content/application/import_personal_document.dart';
import '../../content/application/local_document_store.dart';
import '../../content/domain/personal_document.dart';
import '../infrastructure/campus_tp_gateway.dart';
import 'campus_tp_shared.dart';

/// Loads the person's role in one campus.
Future<CampusCourseRole> loadCampusRole(CampusTpGateway gateway, String institutionId) async {
  for (final row in await gateway.institutions()) {
    final institution = asMap(row['institution']);
    if (institution['id']?.toString() == institutionId) {
      return campusRole(asMap(row['membership'])['role']);
    }
  }
  return CampusCourseRole.other;
}

/// "Cours et TP": the courses a teacher teaches or a student follows in a campus.
class CampusCoursesPage extends ConsumerStatefulWidget {
  const CampusCoursesPage({super.key, required this.institutionId});
  final String institutionId;

  @override
  ConsumerState<CampusCoursesPage> createState() => _CampusCoursesPageState();
}

class _CampusCoursesPageState extends ConsumerState<CampusCoursesPage> {
  late Future<(CampusCourseRole, List<Map<String, dynamic>>)> _load = _fetch();

  Future<(CampusCourseRole, List<Map<String, dynamic>>)> _fetch() async {
    final gateway = ref.read(campusTpGatewayProvider);
    final role = await loadCampusRole(gateway, widget.institutionId);
    final courses = await gateway.myCourses(widget.institutionId);
    return (role, courses);
  }

  Future<void> _refresh() async {
    setState(() => _load = _fetch());
    await _load.then((_) {}, onError: (_) {});
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Cours et TP')),
      body: FutureBuilder<(CampusCourseRole, List<Map<String, dynamic>>)>(
        future: _load,
        builder: (context, snap) => CampusAsyncBody<(CampusCourseRole, List<Map<String, dynamic>>)>(
          value: snap,
          onRefresh: _refresh,
          builder: (data) {
            final (role, courses) = data;
            if (courses.isEmpty) {
              return ListView(padding: const EdgeInsets.all(24), children: [
                Text(role == CampusCourseRole.teacher
                    ? 'Aucun cours ne vous est encore attribué dans cette université.'
                    : 'Aucun cours publié pour votre promotion pour l’instant.'),
              ]);
            }
            return ListView.separated(
              padding: const EdgeInsets.all(12),
              itemCount: courses.length,
              separatorBuilder: (_, __) => const SizedBox(height: 8),
              itemBuilder: (context, index) {
                final course = courses[index];
                final id = course['id']?.toString() ?? '';
                return Card(child: ListTile(
                  leading: const Icon(Icons.menu_book_rounded),
                  title: Text((course['label'] ?? 'Cours').toString()),
                  subtitle: Text(role == CampusCourseRole.teacher ? 'Vous enseignez ce cours' : 'Documents et TP'),
                  trailing: const Icon(Icons.chevron_right_rounded),
                  onTap: id.isEmpty ? null : () => context.push(
                    '/campus/courses/${Uri.encodeComponent(widget.institutionId)}/${Uri.encodeComponent(id)}'),
                ));
              },
            );
          },
        ),
      ),
    );
  }
}

/// One course: documents, TP and, for the teacher, the students of the promotion.
class CampusCoursePage extends ConsumerStatefulWidget {
  const CampusCoursePage({super.key, required this.institutionId, required this.offeringId});
  final String institutionId;
  final String offeringId;

  @override
  ConsumerState<CampusCoursePage> createState() => _CampusCoursePageState();
}

class _CampusCoursePageState extends ConsumerState<CampusCoursePage> {
  late Future<CampusCourseRole> _role =
      loadCampusRole(ref.read(campusTpGatewayProvider), widget.institutionId);

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<CampusCourseRole>(
      future: _role,
      builder: (context, snap) {
        if (!snap.hasData) {
          return Scaffold(
            appBar: AppBar(title: const Text('Cours')),
            body: CampusAsyncBody<CampusCourseRole>(
              value: snap,
              onRefresh: () async => setState(() => _role =
                  loadCampusRole(ref.read(campusTpGatewayProvider), widget.institutionId)),
              builder: (_) => const SizedBox.shrink(),
            ),
          );
        }
        final teacher = snap.data == CampusCourseRole.teacher;
        final tabs = <Tab>[
          const Tab(text: 'Documents'),
          const Tab(text: 'TP'),
          if (teacher) const Tab(text: 'Étudiants'),
        ];
        return DefaultTabController(
          length: tabs.length,
          child: Scaffold(
            appBar: AppBar(title: const Text('Cours'), bottom: TabBar(tabs: tabs)),
            body: TabBarView(children: [
              _CourseDocumentsTab(institutionId: widget.institutionId, offeringId: widget.offeringId, teacher: teacher),
              _CourseTpTab(institutionId: widget.institutionId, offeringId: widget.offeringId, teacher: teacher),
              if (teacher) _CourseStudentsTab(institutionId: widget.institutionId, offeringId: widget.offeringId),
            ]),
          ),
        );
      },
    );
  }
}

class _CourseDocumentsTab extends ConsumerStatefulWidget {
  const _CourseDocumentsTab({required this.institutionId, required this.offeringId, required this.teacher});
  final String institutionId;
  final String offeringId;
  final bool teacher;

  @override
  ConsumerState<_CourseDocumentsTab> createState() => _CourseDocumentsTabState();
}

class _CourseDocumentsTabState extends ConsumerState<_CourseDocumentsTab> {
  late Future<Map<String, dynamic>> _detail = _fetch();
  bool _busy = false;

  Future<Map<String, dynamic>> _fetch() =>
      ref.read(campusTpGatewayProvider).courseDetail(widget.institutionId, widget.offeringId);

  Future<void> _refresh() async {
    setState(() => _detail = _fetch());
    await _detail.then((_) {}, onError: (_) {});
  }

  Future<void> _send() async {
    final picked = await pickCampusFile();
    if (picked == null || !mounted) return;
    final title = await _askTitle(picked.name.replaceFirst(RegExp(r'\.[^.]+$'), ''));
    if (title == null || !mounted) return;
    setState(() => _busy = true);
    try {
      await ref.read(campusTpGatewayProvider).sendCourseFile(widget.institutionId, widget.offeringId,
          fileName: picked.name, bytes: Uint8List.fromList(picked.bytes), title: title);
      if (!mounted) return;
      showCampusMessage(context, 'Document envoyé. Les étudiants de la promotion sont prévenus.');
      await _refresh();
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<String?> _askTitle(String initial) {
    final controller = TextEditingController(text: initial);
    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Titre du document'),
        content: TextField(controller: controller, autofocus: true, maxLength: 200),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(), child: const Text('Annuler')),
          FilledButton(
            onPressed: () {
              final value = controller.text.trim();
              if (value.isNotEmpty) Navigator.of(context).pop(value);
            },
            child: const Text('Envoyer aux étudiants'),
          ),
        ],
      ),
    );
  }

  /// Downloads a course file and adds it to the student's private documents,
  /// where EduNova's own study tools take over.
  Future<void> _addToMyDocuments(Map<String, dynamic> resource) async {
    setState(() => _busy = true);
    try {
      final file = await ref.read(campusTpGatewayProvider)
          .courseFile(widget.institutionId, resource['id'].toString());
      final document = await ref.read(importPersonalDocumentProvider)(ImportPersonalDocumentCommand(
        candidate: LocalDocumentCandidate(
          fileName: file.name, mimeType: file.contentType, sizeBytes: file.bytes.length, bytes: file.bytes),
        title: (resource['title'] ?? file.name).toString(),
        type: PersonalDocumentType.course,
      ));
      if (!mounted) return;
      context.push('/documents/${Uri.encodeComponent(document.id)}');
    } on UnsupportedError catch (error) {
      if (mounted) showCampusMessage(context, error.message ?? 'Ce fichier ne peut pas être importé.');
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Stack(children: [
      FutureBuilder<Map<String, dynamic>>(
        future: _detail,
        builder: (context, snap) => CampusAsyncBody<Map<String, dynamic>>(
          value: snap,
          onRefresh: _refresh,
          builder: (detail) {
            final resources = asMaps(detail['resources']);
            return ListView(padding: const EdgeInsets.fromLTRB(12, 12, 12, 96), children: [
              if (resources.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(12),
                  child: Text(widget.teacher
                      ? 'Aucun document pour l’instant. Envoyez un PDF ou une photo de votre cours.'
                      : 'Votre enseignant n’a pas encore envoyé de document.'),
                ),
              for (final resource in resources) Card(child: ListTile(
                leading: Icon(resource['resource_type'] == 'file'
                    ? Icons.picture_as_pdf_outlined : Icons.link_rounded),
                title: Text((resource['title'] ?? 'Document').toString()),
                subtitle: Text(widget.teacher
                    ? '${resource['state'] == 'published' ? 'Envoyé' : 'Brouillon'} · ${campusDate(resource['created_at'])}'
                    : campusDate(resource['created_at'])),
                trailing: resource['resource_type'] != 'file' ? null : Wrap(spacing: 4, children: [
                  IconButton(
                    tooltip: 'Ouvrir',
                    icon: const Icon(Icons.visibility_outlined),
                    onPressed: _busy ? null : () => openCampusFile(context, () => ref.read(campusTpGatewayProvider)
                        .courseFile(widget.institutionId, resource['id'].toString())),
                  ),
                  if (!widget.teacher) IconButton(
                    tooltip: 'Ajouter à mes documents',
                    icon: const Icon(Icons.auto_awesome_outlined),
                    onPressed: _busy ? null : () => _addToMyDocuments(resource),
                  ),
                ]),
              )),
            ]);
          },
        ),
      ),
      if (_busy) const LinearProgressIndicator(),
      if (widget.teacher) Positioned(
        right: 16, bottom: 16,
        child: FloatingActionButton.extended(
          heroTag: 'send-course-file',
          onPressed: _busy ? null : _send,
          icon: const Icon(Icons.upload_file_rounded),
          label: const Text('Envoyer un document'),
        ),
      ),
    ]);
  }
}

class _CourseTpTab extends ConsumerStatefulWidget {
  const _CourseTpTab({required this.institutionId, required this.offeringId, required this.teacher});
  final String institutionId;
  final String offeringId;
  final bool teacher;

  @override
  ConsumerState<_CourseTpTab> createState() => _CourseTpTabState();
}

class _CourseTpTabState extends ConsumerState<_CourseTpTab> {
  late Future<List<Map<String, dynamic>>> _tps = _fetch();

  Future<List<Map<String, dynamic>>> _fetch() {
    final gateway = ref.read(campusTpGatewayProvider);
    return widget.teacher
        ? gateway.teacherTps(widget.institutionId, widget.offeringId)
        : gateway.myTps(widget.institutionId, widget.offeringId);
  }

  Future<void> _refresh() async {
    setState(() => _tps = _fetch());
    await _tps.then((_) {}, onError: (_) {});
  }

  Future<void> _open(String assignmentId) async {
    await context.push('/campus/tp/${Uri.encodeComponent(widget.institutionId)}/'
        '${Uri.encodeComponent(assignmentId)}?offering=${Uri.encodeComponent(widget.offeringId)}');
    if (mounted) await _refresh();
  }

  Future<void> _create() async {
    final created = await Navigator.of(context).push<bool>(MaterialPageRoute(
      builder: (_) => CreateTpPage(institutionId: widget.institutionId, offeringId: widget.offeringId),
    ));
    if (created == true && mounted) await _refresh();
  }

  @override
  Widget build(BuildContext context) {
    return Stack(children: [
      FutureBuilder<List<Map<String, dynamic>>>(
        future: _tps,
        builder: (context, snap) => CampusAsyncBody<List<Map<String, dynamic>>>(
          value: snap,
          onRefresh: _refresh,
          builder: (rows) => ListView(padding: const EdgeInsets.fromLTRB(12, 12, 12, 96), children: [
            if (rows.isEmpty) Padding(
              padding: const EdgeInsets.all(12),
              child: Text(widget.teacher ? 'Aucun TP pour ce cours. Créez le premier.' : 'Aucun TP ouvert pour ce cours.'),
            ),
            for (final row in rows) _tpCard(row),
          ]),
        ),
      ),
      if (widget.teacher) Positioned(
        right: 16, bottom: 16,
        child: FloatingActionButton.extended(
          heroTag: 'create-tp',
          onPressed: _create,
          icon: const Icon(Icons.add_task_rounded),
          label: const Text('Nouveau TP'),
        ),
      ),
    ]);
  }

  Widget _tpCard(Map<String, dynamic> row) {
    final tp = asMap(row['assignment']);
    final id = tp['id']?.toString() ?? '';
    final String subtitle;
    if (widget.teacher) {
      final counts = asMap(row['counts']);
      subtitle = '${tpStateLabel(tp['state'])} · à rendre le ${campusDate(tp['due_at'])}\n'
          '${counts['handed_in'] ?? 0} déposé(s) sur ${counts['students'] ?? 0}'
          '${(counts['late'] ?? 0) == 0 ? '' : ', dont ${counts['late']} en retard'}';
    } else {
      final result = asMap(row['result']);
      final last = asMap(row['my_last_submission']);
      final mine = result.isNotEmpty
          ? 'Note : ${campusScore(result['final_score'])}/${campusScore(result['max_score'])}'
          : last.isEmpty ? (row['can_submit'] == true ? 'À rendre' : 'Pas déposé')
          : last['state'] == 'late' ? 'Déposé en retard' : 'Déposé';
      subtitle = 'À rendre le ${campusDate(tp['due_at'])}\n$mine';
    }
    return Card(child: ListTile(
      isThreeLine: true,
      leading: const Icon(Icons.assignment_outlined),
      title: Text((tp['title'] ?? 'TP').toString()),
      subtitle: Text(subtitle),
      trailing: const Icon(Icons.chevron_right_rounded),
      onTap: id.isEmpty ? null : () => _open(id),
    ));
  }
}

class _CourseStudentsTab extends ConsumerStatefulWidget {
  const _CourseStudentsTab({required this.institutionId, required this.offeringId});
  final String institutionId;
  final String offeringId;

  @override
  ConsumerState<_CourseStudentsTab> createState() => _CourseStudentsTabState();
}

class _CourseStudentsTabState extends ConsumerState<_CourseStudentsTab> {
  late Future<List<Map<String, dynamic>>> _students = _fetch();

  Future<List<Map<String, dynamic>>> _fetch() =>
      ref.read(campusTpGatewayProvider).students(widget.institutionId, widget.offeringId);

  Future<void> _refresh() async {
    setState(() => _students = _fetch());
    await _students.then((_) {}, onError: (_) {});
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<List<Map<String, dynamic>>>(
      future: _students,
      builder: (context, snap) => CampusAsyncBody<List<Map<String, dynamic>>>(
        value: snap,
        onRefresh: _refresh,
        builder: (rows) => ListView(padding: const EdgeInsets.all(12), children: [
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Text('${rows.length} étudiant(s) dans la promotion',
                style: Theme.of(context).textTheme.titleSmall),
          ),
          for (final s in rows) ListTile(
            leading: const Icon(Icons.person_outline_rounded),
            title: Text((s['display_name'] ?? '').toString()),
            subtitle: s['matricule'] == null ? null : Text('Matricule : ${s['matricule']}'),
          ),
        ]),
      ),
    );
  }
}

/// The teacher writes a TP, sets the due date and hour, and sends it to the promotion.
class CreateTpPage extends ConsumerStatefulWidget {
  const CreateTpPage({super.key, required this.institutionId, required this.offeringId});
  final String institutionId;
  final String offeringId;

  @override
  ConsumerState<CreateTpPage> createState() => _CreateTpPageState();
}

class _CriterionDraft {
  final label = TextEditingController();
  final points = TextEditingController();
  void dispose() {
    label.dispose();
    points.dispose();
  }
}

class _CreateTpPageState extends ConsumerState<CreateTpPage> {
  final _form = GlobalKey<FormState>();
  final _title = TextEditingController();
  final _instructions = TextEditingController();
  final _maxScore = TextEditingController(text: '20');
  final _criteria = <_CriterionDraft>[];
  DateTime _due = DateTime.now().add(const Duration(days: 7)).copyWith(hour: 23, minute: 59, second: 0, millisecond: 0, microsecond: 0);
  int _attempts = 1;
  bool _saving = false;

  @override
  void dispose() {
    _title.dispose();
    _instructions.dispose();
    _maxScore.dispose();
    for (final c in _criteria) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _pickDue() async {
    final day = await showDatePicker(
      context: context,
      initialDate: _due,
      firstDate: DateTime.now(),
      lastDate: DateTime.now().add(const Duration(days: 365)),
    );
    if (day == null || !mounted) return;
    final time = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(_due));
    if (time == null) return;
    setState(() => _due = DateTime(day.year, day.month, day.day, time.hour, time.minute));
  }

  double? _number(String text) => double.tryParse(text.trim().replaceAll(',', '.'));

  Future<void> _save({required bool publish}) async {
    if (!_form.currentState!.validate()) return;
    if (!_due.isAfter(DateTime.now())) {
      showCampusMessage(context, 'Choisissez une date limite dans le futur.');
      return;
    }
    final maxScore = _number(_maxScore.text)!;
    if (_criteria.isNotEmpty) {
      final total = _criteria.fold<double>(0, (sum, c) => sum + (_number(c.points.text) ?? 0));
      if ((total - maxScore).abs() > 0.001) {
        showCampusMessage(context, 'Le total du barème (${campusScore(total)}) doit être égal à la note maximale.');
        return;
      }
    }
    setState(() => _saving = true);
    final gateway = ref.read(campusTpGatewayProvider);
    try {
      var tp = await gateway.createTp(widget.institutionId, widget.offeringId,
          title: _title.text.trim(), instructions: _instructions.text.trim(),
          dueAt: _due, maxScore: maxScore, maxAttempts: _attempts);
      for (final c in _criteria) {
        await gateway.addCriterion(widget.institutionId, tp['id'].toString(),
            label: c.label.text.trim(), maxPoints: _number(c.points.text)!);
      }
      if (publish) {
        tp = await gateway.publishTp(widget.institutionId, tp['id'].toString(), (tp['row_version'] as num).toInt());
      }
      if (!mounted) return;
      showCampusMessage(context, publish
          ? 'TP envoyé. Chaque étudiant de la promotion reçoit une notification.'
          : 'TP enregistré en brouillon.');
      Navigator.of(context).pop(true);
    } on Object catch (error) {
      if (mounted) showCampusMessage(context, campusTpError(error));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    String? requiredField(String? v) => (v == null || v.trim().isEmpty) ? 'Champ obligatoire' : null;
    String? positive(String? v) {
      final n = _number(v ?? '');
      return (n == null || n <= 0) ? 'Nombre positif' : null;
    }

    return Scaffold(
      appBar: AppBar(title: const Text('Nouveau TP')),
      body: Form(
        key: _form,
        child: ListView(padding: const EdgeInsets.all(16), children: [
          TextFormField(controller: _title, maxLength: 200, validator: requiredField,
              decoration: const InputDecoration(labelText: 'Titre du TP')),
          TextFormField(controller: _instructions, minLines: 4, maxLines: 12, maxLength: 20000,
              decoration: const InputDecoration(labelText: 'Consignes', alignLabelWithHint: true)),
          const SizedBox(height: 8),
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.event_available_rounded),
            title: const Text('Date et heure limites de dépôt'),
            subtitle: Text(campusDate(_due.toUtc().toIso8601String())),
            trailing: TextButton(onPressed: _pickDue, child: const Text('Changer')),
          ),
          Row(children: [
            Expanded(child: TextFormField(controller: _maxScore, validator: positive,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Note maximale'))),
            const SizedBox(width: 16),
            Expanded(child: DropdownButtonFormField<int>(
              initialValue: _attempts,
              decoration: const InputDecoration(labelText: 'Dépôts permis'),
              items: [for (var n = 1; n <= 5; n++) DropdownMenuItem(value: n, child: Text('$n'))],
              onChanged: (v) => setState(() => _attempts = v ?? 1),
            )),
          ]),
          const SizedBox(height: 16),
          Text('Barème (facultatif)', style: Theme.of(context).textTheme.titleSmall),
          const Text('Le barème aide la correction, y compris la proposition de note par l’IA.'),
          for (final c in _criteria) Row(children: [
            Expanded(flex: 3, child: TextFormField(controller: c.label, validator: requiredField,
                decoration: const InputDecoration(labelText: 'Critère'))),
            const SizedBox(width: 8),
            Expanded(child: TextFormField(controller: c.points, validator: positive,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Points'))),
            IconButton(
              tooltip: 'Retirer',
              icon: const Icon(Icons.remove_circle_outline),
              onPressed: () => setState(() {
                _criteria.remove(c);
                c.dispose();
              }),
            ),
          ]),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: () => setState(() => _criteria.add(_CriterionDraft())),
              icon: const Icon(Icons.add),
              label: const Text('Ajouter un critère'),
            ),
          ),
          const SizedBox(height: 24),
          FilledButton.icon(
            onPressed: _saving ? null : () => _save(publish: true),
            icon: const Icon(Icons.send_rounded),
            label: const Text('Envoyer le TP à la promotion'),
          ),
          const SizedBox(height: 8),
          OutlinedButton(
            onPressed: _saving ? null : () => _save(publish: false),
            child: const Text('Enregistrer en brouillon'),
          ),
        ]),
      ),
    );
  }
}
