import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../content/domain/personal_document.dart';
import '../application/shared_paper_gateway.dart';
import '../domain/shared_paper.dart';

Future<void> showSharePaperSheet(BuildContext context, PersonalDocument document) => showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (_) => SharePaperSheet(document: document),
    );

class SharePaperSheet extends ConsumerStatefulWidget {
  const SharePaperSheet({super.key, required this.document});
  final PersonalDocument document;

  @override
  ConsumerState<SharePaperSheet> createState() => _SharePaperSheetState();
}

class _SharePaperSheetState extends ConsumerState<SharePaperSheet> {
  late final _title = TextEditingController(text: widget.document.title);
  late final _course = TextEditingController(text: widget.document.courseName ?? '');
  late PaperKind _kind = PaperKind.suggestedFor(widget.document.type) ?? PaperKind.interrogation;
  bool _agreed = false;
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _title.dispose();
    _course.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final profile = ref.watch(activeAcademicProfileProvider).valueOrNull;
    final ready = profile != null && _agreed && !_sending;
    return Padding(
      padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Partager avec ma promotion', style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w900)),
            const SizedBox(height: 6),
            Text(profile == null
                ? 'Complète d’abord ton parcours pour savoir avec qui partager.'
                : '${profile.program} · ${profile.level}. L’équipe EduNova vérifie avant que les autres puissent le voir.'),
            const SizedBox(height: 14),
            TextField(controller: _title, decoration: const InputDecoration(labelText: 'Titre')),
            const SizedBox(height: 12),
            TextField(controller: _course, decoration: const InputDecoration(labelText: 'Matière')),
            const SizedBox(height: 12),
            DropdownButtonFormField<PaperKind>(
              initialValue: _kind,
              decoration: const InputDecoration(labelText: 'Type d’épreuve'),
              items: PaperKind.values.map((kind) => DropdownMenuItem(value: kind, child: Text(kind.label))).toList(),
              onChanged: (value) => setState(() => _kind = value ?? _kind),
            ),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              value: _agreed,
              onChanged: (value) => setState(() => _agreed = value ?? false),
              title: const Text('Ce document n’est ni un bordereau ni un papier personnel. J’accepte que ma promotion le voie.'),
            ),
            if (_error != null)
              Semantics(
                container: true,
                liveRegion: true,
                child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
              ),
            const SizedBox(height: 8),
            if (profile == null)
              FilledButton(onPressed: () => context.push('/onboarding'), child: const Text('Compléter mon parcours'))
            else
              FilledButton.icon(
                onPressed: ready ? () => _send(profile.program, profile.level) : null,
                icon: _sending
                    ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.send_rounded),
                label: const Text('Envoyer à l’équipe'),
              ),
          ],
        ),
      ),
    );
  }

  Future<void> _send(String program, String level) async {
    if (_title.text.trim().isEmpty || _course.text.trim().isEmpty) {
      setState(() => _error = 'Indique un titre et la matière.');
      return;
    }
    setState(() {
      _sending = true;
      _error = null;
    });
    final document = widget.document;
    try {
      final bytes = await ref.read(localDocumentStoreProvider).read(document.localUri);
      await ref.read(sharedPaperGatewayProvider).share(PaperOffer(
            kind: _kind,
            title: _title.text.trim(),
            courseName: _course.text.trim(),
            program: program,
            level: level,
            academicYear: document.academicYear ?? '',
            fileName: document.originalFileName,
            mimeType: document.mimeType,
            bytes: bytes,
          ));
      if (!mounted) return;
      final messenger = ScaffoldMessenger.of(context);
      Navigator.of(context).pop();
      messenger.showSnackBar(const SnackBar(content: Text('Merci ! L’équipe va vérifier ton envoi.')));
    } on SharedPaperFailure catch (failure) {
      if (mounted) setState(() => _error = failure.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Impossible de lire ou d’envoyer ce document.');
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }
}
