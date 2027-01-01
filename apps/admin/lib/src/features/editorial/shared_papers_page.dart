import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import 'editorial_api.dart';
import 'save_file.dart';

/// Past papers sent by students, waiting for the platform team.
class SharedPapersReviewPage extends StatefulWidget {
  const SharedPapersReviewPage({super.key, required this.api});
  final EditorialApi api;

  @override
  State<SharedPapersReviewPage> createState() => _SharedPapersReviewPageState();
}

class _SharedPapersReviewPageState extends State<SharedPapersReviewPage> {
  List<Map<String, dynamic>>? _papers;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final papers = await widget.api.papersToReview();
      if (!mounted) return;
      setState(() {
        _papers = papers.cast<Map<String, dynamic>>();
        _error = null;
      });
    } catch (error) {
      if (mounted) setState(() => _error = _message(error));
    }
  }

  String _message(Object error) {
    if (error is! StudioApiException) return 'Connexion impossible. Réessayez.';
    return switch (error.code) {
      'paper_reviewer_is_contributor' => 'Vous avez envoyé ce document : un autre membre de l’équipe doit le vérifier.',
      _ when error.isConflict => 'Ce document vient d’être traité par quelqu’un d’autre.',
      _ when error.statusCode == 403 => 'Réservé aux éditeurs et relecteurs.',
      _ => 'Action impossible (${error.code}).',
    };
  }

  /// Runs one action at a time and reloads, so the list never shows stale work.
  Future<void> _run(Future<void> Function() action, {String? done}) async {
    setState(() => _busy = true);
    try {
      await action();
      if (mounted && done != null) _say(done);
    } catch (error) {
      if (mounted) _say(_message(error));
    }
    await _load();
    if (mounted) setState(() => _busy = false);
  }

  void _say(String text) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

  String _fileName(Map<String, dynamic> paper) {
    final extension = switch (paper['mime_type']) {
      'application/pdf' => 'pdf',
      'image/png' => 'png',
      'image/webp' => 'webp',
      _ => 'jpg',
    };
    return 'epreuve-${paper['id']}.$extension';
  }

  Future<void> _open(Map<String, dynamic> paper) => _run(() async {
        final bytes = await widget.api.paperFile(paper['id'] as String);
        if (!mounted) return;
        if (!(paper['mime_type'] as String).startsWith('image/')) {
          await saveFile(_fileName(paper), bytes);
          return;
        }
        await showDialog<void>(
          context: context,
          builder: (dialog) => Dialog(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Flexible(child: InteractiveViewer(maxScale: 6, child: Image.memory(bytes))),
              Row(mainAxisAlignment: MainAxisAlignment.end, children: [
                TextButton(onPressed: () => saveFile(_fileName(paper), bytes), child: const Text('Enregistrer')),
                TextButton(onPressed: () => Navigator.pop(dialog), child: const Text('Fermer')),
              ]),
            ]),
          ),
        );
      });

  Future<void> _replace(Map<String, dynamic> paper) async {
    final selection = await FilePicker.platform.pickFiles(
      withData: true,
      type: FileType.custom,
      allowedExtensions: const ['pdf', 'png', 'jpg', 'jpeg', 'webp'],
    );
    if (selection == null || selection.files.isEmpty) return;
    final file = selection.files.first;
    final bytes = file.bytes;
    if (bytes == null || !mounted) return;
    await _run(
      () => widget.api.replacePaperFile(paper['id'] as String, file.name, bytes),
      done: 'Fichier remplacé. Ouvrez-le pour le vérifier.',
    );
  }

  Future<void> _approve(Map<String, dynamic> paper) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Publier pour la promotion ?'),
        content: const Text('Confirmez que vous avez ouvert le fichier et qu’aucun nom, matricule ni note personnelle n’y apparaît.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialog, false), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(dialog, true), child: const Text('Je confirme')),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    await _run(
      () => widget.api.approvePaper(paper['id'] as String, paper['row_version'] as int),
      done: 'Visible par la promotion.',
    );
  }

  Future<void> _reject(Map<String, dynamic> paper) async {
    var reason = '';
    final note = await showDialog<String>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Refuser l’envoi'),
        content: TextField(
          autofocus: true,
          maxLength: 300,
          decoration: const InputDecoration(labelText: 'Motif, lu par l’étudiant'),
          onChanged: (value) => reason = value,
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialog), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(dialog, reason.trim()), child: const Text('Refuser')),
        ],
      ),
    );
    if (note == null || !mounted) return;
    if (note.isEmpty) {
      _say('Indiquez le motif du refus.');
      return;
    }
    await _run(
      () => widget.api.rejectPaper(paper['id'] as String, note, paper['row_version'] as int),
      done: 'Envoi refusé.',
    );
  }

  @override
  Widget build(BuildContext context) {
    final papers = _papers;
    if (papers == null) {
      return Center(
        child: _error == null
            ? const CircularProgressIndicator()
            : Column(mainAxisSize: MainAxisSize.min, children: [
                Text(_error!),
                const SizedBox(height: 12),
                FilledButton(onPressed: _load, child: const Text('Réessayer')),
              ]),
      );
    }
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(children: [
          Expanded(child: Text('${papers.length} en attente', style: Theme.of(context).textTheme.titleMedium)),
          IconButton(tooltip: 'Actualiser', onPressed: _busy ? null : _load, icon: const Icon(Icons.refresh_rounded)),
        ]),
        if (_busy) const LinearProgressIndicator(),
        if (_error != null) Text(_error!),
        if (papers.isEmpty) const Padding(padding: EdgeInsets.all(32), child: Center(child: Text('Rien à vérifier.'))),
        for (final paper in papers)
          Card(
            key: ValueKey(paper['id']),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(paper['title'] as String, style: const TextStyle(fontWeight: FontWeight.w800)),
                Text('${(paper['kind'] as String).toUpperCase()} · ${paper['course_label']} · ${paper['program']} ${paper['level']}'),
                const SizedBox(height: 10),
                Wrap(spacing: 8, runSpacing: 8, children: [
                  OutlinedButton(onPressed: _busy ? null : () => _open(paper), child: const Text('Ouvrir')),
                  OutlinedButton(onPressed: _busy ? null : () => _replace(paper), child: const Text('Remplacer par une copie masquée')),
                  FilledButton(onPressed: _busy ? null : () => _approve(paper), child: const Text('Approuver')),
                  TextButton(onPressed: _busy ? null : () => _reject(paper), child: const Text('Refuser')),
                ]),
              ]),
            ),
          ),
      ],
    );
  }
}
