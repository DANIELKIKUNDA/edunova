import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../shared/presentation/widgets/premium_surface.dart';
import '../../campus/domain/campus_workspace.dart';
import '../../student_overview/presentation/student_overview_labels.dart';
import '../../university_pedagogy/presentation/secure_board.dart';
import '../domain/daily_work.dart';
import 'daily_work_labels.dart';
import 'today_panel.dart';

/// Students' requests, oldest first, each with the next possible gestures.
class HelpDeskPage extends ConsumerStatefulWidget {
  const HelpDeskPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<HelpDeskPage> createState() => _HelpDeskState();
}

class _HelpDeskState extends SecureBoardState<HelpDeskPage, RequestQueue> {
  RequestStep? _step;
  @override
  String get institution => widget.id;
  @override
  String get title => 'Guichet';
  @override
  bool allowedIn(CampusWorkspace workspace) => workspace.may('requests.view');
  @override
  Future<RequestQueue> readBoard(CampusWorkspace workspace) =>
      ref.read(dailyWorkReadProvider).requests(institution);

  @override
  List<Widget> content(RequestQueue board, CampusWorkspace workspace) {
    final shown =
        board.items.where((r) => _step == null || r.step == _step).toList();
    return [
      const SizedBox(height: 12),
      Wrap(spacing: 8, runSpacing: 8, children: [
        ChoiceChip(
            label: const Text('Toutes'),
            selected: _step == null,
            onSelected: (_) => setState(() => _step = null)),
        for (final step in RequestStep.values)
          ChoiceChip(
              label: Text('${requestStepLabel(step)} (${board.counts.of(step)})'),
              selected: _step == step,
              onSelected: (_) => setState(() => _step = step)),
      ]),
      const SizedBox(height: 12),
      if (shown.isEmpty)
        const EmptyStateCard(
            icon: Icons.inbox_outlined,
            title: 'Aucune demande ici',
            message: 'Les nouvelles demandes des étudiants apparaîtront ici.'),
      for (final request in shown) _request(request, workspace),
    ];
  }

  Widget _request(DeskRequest request, CampusWorkspace workspace) {
    final student = request.student;
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                            child: Text(student?.name ?? 'Étudiant',
                                style:
                                    Theme.of(context).textTheme.titleMedium)),
                        Flexible(
                            child: StatusPill(
                                icon: Icons.flag_outlined,
                                label: requestStepLabel(request.step))),
                      ]),
                  Text([
                    if (student?.matricule != null) student!.matricule!,
                    if (student?.cohort != null) student!.cohort!,
                  ].join(' · ')),
                  const SizedBox(height: 8),
                  Text('${requestKindLabel(request.kind)} : ${request.subject}'),
                  if (request.details.isNotEmpty) Text(request.details),
                  Text('Reçue le ${shortDate(request.createdAt)}',
                      style: Theme.of(context).textTheme.bodySmall),
                  if (request.note != null)
                    Text('Dernière réponse : ${request.note}'),
                  const SizedBox(height: 10),
                  Wrap(spacing: 8, runSpacing: 8, children: [
                    ..._gestures(request),
                    if (student != null && workspace.may('student.open'))
                      TextButton(
                          onPressed: () async {
                            await context.push<void>(
                                '/campus/student-search/$institution/student/${student.id}');
                            if (mounted) await reload();
                          },
                          child: const Text('Voir le dossier')),
                  ]),
                ])));
  }

  List<Widget> _gestures(DeskRequest request) => switch (request.step) {
        RequestStep.fresh => [
            action('Prendre en charge', Icons.play_arrow_rounded,
                () => _move(request, 'in_review'), needs: 'requests.decide'),
          ],
        RequestStep.waitingStudent => [
            action('Reprendre', Icons.play_arrow_rounded,
                () => _move(request, 'in_review'), needs: 'requests.decide'),
          ],
        RequestStep.inReview => [
            action('Accepter', Icons.check_rounded,
                () => _move(request, 'approved'), needs: 'requests.decide'),
            action('Demander un complément', Icons.reply_outlined,
                () => _explain(request, 'action_required', 'Que doit fournir l’étudiant ?'),
                needs: 'requests.decide'),
            action('Refuser', Icons.close_rounded,
                () => _explain(request, 'rejected', 'Motif du refus'),
                needs: 'requests.decide'),
          ],
        RequestStep.toPrepare => [
            if (request.endsWithDocument)
              action('Délivrer le document', Icons.verified_outlined,
                  () => _issue(request), needs: 'documents.issue')
            else if (request.endsWithAnswer)
              action('Répondre et terminer', Icons.done_all_rounded,
                  () => _answer(request), needs: 'requests.fulfil')
            else
              const Text('Un duplicata n’est pas encore délivré depuis cet écran.'),
          ],
      };

  Future<void> _move(DeskRequest request, String state, [String note = '']) =>
      perform(() => ref
          .read(helpDeskCommandProvider)
          .move(institution, request, state, note));

  Future<String?> _ask(String heading, String label, {String? initial}) async {
    final text = (await fields(heading, [label],
            initial: initial == null ? null : [initial]))
        ?.first;
    if (text != null && text.length < 3) {
      invalid('Écrivez quelques mots.');
      return null;
    }
    return text;
  }

  Future<void> _explain(DeskRequest request, String state, String label) async {
    final note = await _ask(requestKindLabel(request.kind), label);
    if (note != null) await _move(request, state, note);
  }

  Future<void> _answer(DeskRequest request) async {
    final note = await _ask('Terminer la demande', 'Réponse à l’étudiant');
    if (note == null) return;
    await perform(() => ref
        .read(helpDeskCommandProvider)
        .answer(institution, request, note));
  }

  Future<void> _issue(DeskRequest request) async {
    final heading = await _ask('Délivrer le document', 'Titre du document',
        initial: requestKindLabel(request.kind));
    if (heading == null) return;
    await perform(() => ref
        .read(helpDeskCommandProvider)
        .issueDocument(institution, request, heading));
  }
}
