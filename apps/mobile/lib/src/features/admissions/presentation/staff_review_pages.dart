import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:pdfrx/pdfrx.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/staff_admission_ports.dart';
import '../domain/admission_models.dart';
import '../domain/staff_admission_models.dart';
import 'staff_admission_common.dart';

class StaffAdmissionQueuePage extends ConsumerStatefulWidget {
  const StaffAdmissionQueuePage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<StaffAdmissionQueuePage> createState() => _QueueState();
}

class _QueueState extends StaffRemoteState<StaffAdmissionQueuePage,
    List<AdmissionQueueItem>> {
  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.admissionQueue;
  @override
  Future<List<AdmissionQueueItem>> fetch(StaffAdmissionQueries queries) =>
      queries.queue(institution);
  String _filter = '';
  Future<void> _open(AdmissionQueueItem item) async {
    final review = item.review ??
        await perform((c) => c.intake(institution, item.applicationId));
    if (review == null || !mounted) return;
    await context.push('/campus/admissions/$institution/review/${review.id}');
    if (mounted) await reload();
  }

  @override
  Widget build(BuildContext context) {
    final rows = (data ?? [])
        .where((x) =>
            _filter.isEmpty ||
            '${x.name} ${x.title} ${admissionStatus(x.review?.state ?? 'submitted')}'
                .toLowerCase()
                .contains(_filter.toLowerCase()))
        .toList();
    return screen(
        'Candidatures',
        Icons.inbox_outlined,
        'Candidatures soumises uniquement. Sélectionnez un dossier pour le prendre en charge.',
        [
          TextField(
              decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  labelText: 'Rechercher un candidat ou une campagne'),
              onChanged: (v) => setState(() => _filter = v)),
          const SizedBox(height: 12),
          if (rows.isEmpty)
            admissionEmpty(
                'Aucun dossier soumis',
                'Les brouillons privés ne figurent pas dans cette file.',
                Icons.folder_open_outlined),
          for (final item in rows)
            Card(
                child: ListTile(
                    leading: const CircleAvatar(
                        child: Icon(Icons.assignment_ind_outlined)),
                    title: Text(item.name),
                    subtitle: Text(
                        '${item.title} · ${admissionStatus(item.review?.state ?? 'submitted')}'),
                    trailing: IconButton(
                        tooltip: 'Ouvrir le dossier ${item.name}',
                        icon: const Icon(Icons.chevron_right),
                        onPressed: () => _open(item)),
                    onTap: () => _open(item))),
        ]);
  }
}

class StaffAdmissionReviewPage extends ConsumerStatefulWidget {
  const StaffAdmissionReviewPage(
      {super.key, required this.id, required this.reviewId});
  final String id, reviewId;
  @override
  ConsumerState<StaffAdmissionReviewPage> createState() => _ReviewState();
}

class _ReviewState
    extends StaffRemoteState<StaffAdmissionReviewPage, ReviewWork> {
  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.admissionQueue;
  @override
  Future<ReviewWork> fetch(StaffAdmissionQueries queries) =>
      queries.review(institution, widget.reviewId);
  bool get _registrar =>
      workspace?.permissions?.contains('records.matriculate') ??
      workspace != null &&
      CampusWorkspacePolicy.actions(workspace!)
          .contains(CampusWorkspaceAction.studentRecords);

  /// The registrar prepares a file; the decision stays with those who run campaigns.
  bool get _decider =>
      workspace?.permissions?.contains('admissions.decide') ??
      _registrar &&
      CampusWorkspacePolicy.actions(workspace!)
          .contains(CampusWorkspaceAction.admissions);
  Future<void> _assign(ReviewWork work) async {
    final member = await chooseAdmission(context, 'Attribuer le dossier',
        work.assignees, (m) => '${m.label} · ${m.role}');
    if (member != null && mounted) {
      await perform(
          (c) => c.assign(institution, work.detail.review, member.id));
    }
  }

  Future<void> _preview(CandidateDocument doc) async {
    final private = await perform(
        (_) => queries.document(institution, widget.reviewId, doc));
    if (private != null && mounted) {
      await Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => _PrivatePreview(private)));
    }
  }

  Future<void> _reviewPiece(
      ReviewSummary review, CandidateDocument doc, String state) async {
    final note = await askAdmissionReason(
        context, '${admissionStatus(state)} : ${doc.name}',
        label:
            state == 'accepted' ? 'Note facultative' : 'Motif de vérification',
        optional: state == 'accepted');
    if (note != null && mounted) {
      await perform((c) => c.reviewDocument(
          institution, review, doc.id, state, note.isEmpty ? null : note));
    }
  }

  Future<void> _matriculate(AdmissionReviewDetail detail) async {
    final cohorts = await perform((_) => queries.cohorts(institution));
    if (cohorts == null || !mounted) return;
    final selected = await chooseAdmission(
        context,
        'Promotion de première inscription',
        cohorts
            .where((c) =>
                c.programId == detail.programId && c.yearId == detail.yearId)
            .toList(),
        (c) => c.label);
    if (selected == null || !mounted) return;
    if (!await confirmAdmission(context, 'Attribuer le matricule',
            'Admission : ${detail.name ?? 'Candidat'}\nPromotion : ${selected.label}\nLe serveur vérifie la maquette et attribue le matricule unique.') ||
        !mounted) {
      return;
    }
    final student = await perform(
        (c) => c.matriculate(institution, detail.review.id, selected.id));
    if (student != null && mounted) {
      await context
          .push('/campus/student-records/$institution/dossier/${student.id}');
    }
  }

  @override
  Widget build(BuildContext context) {
    final work = data, detail = work?.detail, review = detail?.review;
    final closed = review == null ||
        const {'admitted', 'refused', 'withdrawn'}.contains(review.state);
    return screen(
        'Instruction du dossier',
        Icons.assignment_outlined,
        'Vérifiez les pièces sans les enregistrer sur cet appareil. Toute décision est confirmée par le serveur.',
        [
          if (work != null && detail != null && review != null) ...[
            Card(
                child: ListTile(
                    leading: const Icon(Icons.badge_outlined),
                    title: Text(detail.name ?? 'En attente de resoumission'),
                    subtitle: Text(
                        '${detail.title} · ${admissionStatus(review.state)}'))),
            if (review.reason != null) Text(review.reason!),
            if (detail.name != null) ...[
              if (detail.birthDate != null)
                Text('Date de naissance : ${detail.birthDate}'),
              if (detail.nationality != null)
                Text('Nationalité : ${detail.nationality}'),
              if (detail.email != null) Text('E-mail : ${detail.email}'),
              if (detail.phone != null) Text('Téléphone : ${detail.phone}'),
              if (detail.city != null) Text('Ville : ${detail.city}'),
              if (!closed && can('admissions.assign'))
                OutlinedButton.icon(
                    onPressed: () => _assign(work),
                    icon: const Icon(Icons.person_add_alt_outlined),
                    label: Text(review.assignedTo == null
                        ? 'Attribuer le dossier'
                        : 'Réattribuer le dossier')),
              admissionSection(context, 'Pièces justificatives'),
              if (detail.documents.isEmpty)
                admissionEmpty(
                    'Aucune pièce',
                    'Vérifiez les conditions de cette campagne.',
                    Icons.description_outlined),
              for (final doc in detail.documents)
                Card(
                    child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              ListTile(
                                  contentPadding: EdgeInsets.zero,
                                  leading:
                                      const Icon(Icons.description_outlined),
                                  title: Text(doc.name),
                                  subtitle: Text(
                                      '${doc.requirementCode} · ${admissionStatus(doc.reviewState ?? 'pending')}')),
                              if (doc.reviewNote != null) Text(doc.reviewNote!),
                              if (can('admissions.documents_open'))
                              OutlinedButton.icon(
                                  onPressed: () => _preview(doc),
                                  icon: const Icon(Icons.visibility_outlined),
                                  label: const Text('Consulter la pièce')),
                              if (!closed && can('admissions.documents_review'))
                                Wrap(spacing: 8, runSpacing: 8, children: [
                                  OutlinedButton.icon(
                                      onPressed: () =>
                                          _reviewPiece(review, doc, 'accepted'),
                                      icon: const Icon(
                                          Icons.check_circle_outline),
                                      label: const Text('Accepter')),
                                  OutlinedButton.icon(
                                      onPressed: () => _reviewPiece(
                                          review, doc, 'correction_required'),
                                      icon: const Icon(Icons.edit_note),
                                      label: const Text('À corriger')),
                                  TextButton.icon(
                                      onPressed: () =>
                                          _reviewPiece(review, doc, 'rejected'),
                                      icon: const Icon(Icons.cancel_outlined),
                                      label: const Text('Refuser la pièce')),
                                ])
                            ]))),
              if (!closed) ...[
                if (can('admissions.correction')) OutlinedButton.icon(
                    onPressed: () async {
                      final reason = await askAdmissionReason(
                          context, 'Demander une correction');
                      if (reason != null && mounted) {
                        await perform((c) =>
                            c.requestCorrection(institution, review, reason));
                      }
                    },
                    icon: const Icon(Icons.reply_outlined),
                    label: const Text('Demander une correction')),
                if (can('admissions.complete')) FilledButton.icon(
                    onPressed: () async {
                      if (await confirmAdmission(context, 'Dossier complet',
                              'Confirmer que les pièces requises ont été vérifiées ?') &&
                          mounted) {
                        await perform((c) => c.complete(institution, review));
                      }
                    },
                    icon: const Icon(Icons.fact_check_outlined),
                    label: const Text('Marquer le dossier complet')),
              ],
              if (_decider &&
                  const {'complete', 'eligible', 'waitlisted'}
                      .contains(review.state)) ...[
                admissionSection(context, 'Décision de la scolarité'),
                for (final decision in const [
                  'eligible',
                  'waitlisted',
                  'admitted',
                  'refused'
                ])
                  OutlinedButton.icon(
                      icon: Icon(decision == 'refused'
                          ? Icons.cancel_outlined
                          : Icons.gavel_outlined),
                      label: Text('Décision : ${admissionStatus(decision)}'),
                      onPressed: () async {
                        final reason = await askAdmissionReason(
                            context, 'Décision : ${admissionStatus(decision)}',
                            label: decision == 'refused'
                                ? 'Motif obligatoire'
                                : 'Motif facultatif',
                            optional: decision != 'refused');
                        if (reason != null && mounted) {
                          await perform((c) => c.decide(institution, review,
                              decision, reason.isEmpty ? null : reason));
                        }
                      }),
              ],
              if (_registrar && review.state == 'admitted')
                FilledButton.icon(
                    onPressed: () => _matriculate(detail),
                    icon: const Icon(Icons.badge_outlined),
                    label: const Text('Matriculer et inscrire')),
            ],
            admissionSection(context, 'Journal du dossier'),
            for (final event in work.timeline)
              Card(
                  child: ListTile(
                      leading: const Icon(Icons.history),
                      title: Text(_eventLabel(event.kind)),
                      subtitle: Text(
                          '${event.at.split('T').first}${event.state == null ? '' : ' · ${admissionStatus(event.state!)}'}${event.note == null ? '' : '\n${event.note}'}'))),
          ],
        ]);
  }
}

String _eventLabel(String value) => switch (value) {
      'intake' => 'Prise en charge',
      'assigned' => 'Attribution',
      'completed' => 'Dossier complet',
      'correction_requested' => 'Correction demandée',
      'decision' => 'Décision enregistrée',
      _ => 'Événement du dossier',
    };

class _PrivatePreview extends StatefulWidget {
  const _PrivatePreview(this.doc);
  final PrivateDocument doc;
  @override
  State<_PrivatePreview> createState() => _PrivatePreviewState();
}

class _PrivatePreviewState extends State<_PrivatePreview>
    with WidgetsBindingObserver {
  bool _clear = false, _pdfReady = false;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      if (mounted) setState(() => _clear = true);
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    widget.doc.bytes.fillRange(0, widget.doc.bytes.length, 0);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      appBar: AppBar(title: const Text('Pièce confidentielle')),
      body: SafeArea(
          child: _clear
              ? const Center(
                  child:
                      Text('Aperçu fermé. Revenez au dossier et actualisez.'))
              : widget.doc.mime == 'application/pdf'
                  ? Column(children: [
                      Padding(
                          padding: const EdgeInsets.all(8),
                          child: Text(
                              _pdfReady ? 'PDF chargé' : 'Chargement du PDF…')),
                      Expanded(
                          child: PdfViewer.data(widget.doc.bytes,
                              sourceName: widget.doc.name,
                              params: PdfViewerParams(
                                  onViewerReady: (_, __) {
                                    if (mounted && !_pdfReady && !_clear) {
                                      WidgetsBinding.instance
                                          .addPostFrameCallback((_) {
                                        if (mounted && !_clear) {
                                          setState(() => _pdfReady = true);
                                        }
                                      });
                                    }
                                  },
                                  errorBannerBuilder: (_, __, ___, ____) =>
                                      const Center(
                                          child: Text(
                                              'Impossible d’afficher cette pièce PDF.')))))
                    ])
                  : InteractiveViewer(
                      child: Center(
                          child: Image.memory(widget.doc.bytes,
                              errorBuilder: (_, __, ___) =>
                                  const Text('Aperçu indisponible'))))));
}
