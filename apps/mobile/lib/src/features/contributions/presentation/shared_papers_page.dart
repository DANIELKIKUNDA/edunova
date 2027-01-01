import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../content/application/import_personal_document.dart';
import '../../content/application/local_document_store.dart';
import '../application/shared_paper_gateway.dart';
import '../domain/shared_paper.dart';

class SharedPapersPage extends ConsumerStatefulWidget {
  const SharedPapersPage({super.key});

  @override
  ConsumerState<SharedPapersPage> createState() => _SharedPapersPageState();
}

class _SharedPapersPageState extends ConsumerState<SharedPapersPage> {
  late Future<List<SharedPaper>> _promotion = _loadPromotion()..ignore();
  late Future<List<SharedPaper>> _mine = ref.read(sharedPaperGatewayProvider).mine()..ignore();
  String? _opening;

  Future<List<SharedPaper>> _loadPromotion() async {
    final profile = await ref.read(academicProfileRepositoryProvider).getActive();
    if (profile == null) throw const SharedPaperFailure('Complète ton parcours pour voir les épreuves de ta promotion.');
    return ref.read(sharedPaperGatewayProvider).forPromotion(program: profile.program, level: profile.level);
  }

  Future<void> _reload() async {
    setState(() {
      _promotion = _loadPromotion()..ignore();
      _mine = ref.read(sharedPaperGatewayProvider).mine()..ignore();
    });
  }

  @override
  Widget build(BuildContext context) => DefaultTabController(
        length: 2,
        child: Scaffold(
          appBar: AppBar(
            title: const Text('Anciennes épreuves'),
            actions: [IconButton(tooltip: 'Actualiser', onPressed: _reload, icon: const Icon(Icons.refresh_rounded))],
            bottom: const TabBar(tabs: [Tab(text: 'Ma promotion'), Tab(text: 'Mes envois')]),
          ),
          body: TabBarView(children: [
            _list(_promotion, mine: false),
            _list(_mine, mine: true),
          ]),
        ),
      );

  Widget _list(Future<List<SharedPaper>> papers, {required bool mine}) => FutureBuilder<List<SharedPaper>>(
        future: papers,
        builder: (context, snapshot) {
          if (snapshot.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
          if (snapshot.hasError) {
            final error = snapshot.error;
            return _message(error is SharedPaperFailure ? error.message : 'Chargement impossible. Réessaie.');
          }
          final items = snapshot.data!;
          if (items.isEmpty) {
            return _message(mine
                ? 'Partage une interrogation ou un examen depuis « Mes documents ».'
                : 'Aucune épreuve partagée pour le moment. Sois le premier !');
          }
          return ListView.builder(
            padding: const EdgeInsets.all(16),
            itemCount: items.length,
            itemBuilder: (context, index) => _card(items[index], mine: mine),
          );
        },
      );

  Widget _message(String text) =>
      Center(child: Padding(padding: const EdgeInsets.all(32), child: Text(text, textAlign: TextAlign.center)));

  Widget _card(SharedPaper paper, {required bool mine}) {
    final details = [
      paper.kind.label,
      paper.courseName,
      if (paper.academicYear.isNotEmpty) paper.academicYear,
      if (mine) paper.stateLabel,
      if (mine && paper.state == 'rejected' && paper.reviewNote.isNotEmpty) paper.reviewNote,
    ];
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.all(16),
        title: Text(paper.title, style: const TextStyle(fontWeight: FontWeight.w800)),
        subtitle: Text(details.join(' · ')),
        trailing: _opening == paper.id
            ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
            : const Icon(Icons.download_rounded),
        onTap: _opening == null ? () => _keep(paper) : null,
      ),
    );
  }

  /// A downloaded paper joins the private library, where it opens offline.
  Future<void> _keep(SharedPaper paper) async {
    setState(() => _opening = paper.id);
    try {
      final bytes = await ref.read(sharedPaperGatewayProvider).download(paper.id);
      final document = await ref.read(importPersonalDocumentProvider)(ImportPersonalDocumentCommand(
        candidate: LocalDocumentCandidate(
          fileName: paper.fileName,
          mimeType: paper.mimeType,
          sizeBytes: bytes.length,
          bytes: bytes,
        ),
        title: paper.title,
        type: paper.kind.documentType,
        courseName: paper.courseName,
        academicYear: paper.academicYear,
      ));
      if (mounted) context.push('/documents/${document.id}');
    } on SharedPaperFailure catch (failure) {
      _say(failure.message);
    } catch (_) {
      _say('Impossible d’enregistrer ce document sur cet appareil.');
    } finally {
      if (mounted) setState(() => _opening = null);
    }
  }

  void _say(String text) {
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }
}
