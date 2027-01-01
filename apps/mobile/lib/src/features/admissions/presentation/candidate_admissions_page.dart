import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:file_picker/file_picker.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/admission_ports.dart';
import '../application/resume_candidate_upload.dart';
import '../domain/admission_models.dart';
import 'admission_providers.dart';

String admissionError(Object error) => error is AdmissionFailure
    ? error.message
    : const AdmissionFailure('network').message;

class AdmissionHeader extends StatelessWidget {
  const AdmissionHeader(
      {super.key,
      required this.icon,
      required this.title,
      required this.subtitle});
  final IconData icon;
  final String title, subtitle;
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
        color: theme.colorScheme.primaryContainer,
        child: Padding(
            padding: const EdgeInsets.all(20),
            child: Row(children: [
              Icon(icon, size: 38, color: theme.colorScheme.onPrimaryContainer),
              const SizedBox(width: 16),
              Expanded(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                    Text(title,
                        style: theme.textTheme.titleLarge
                            ?.copyWith(fontWeight: FontWeight.w800)),
                    const SizedBox(height: 6),
                    Text(subtitle),
                  ]))
            ])));
  }
}

class OnlineNotice extends StatelessWidget {
  const OnlineNotice({super.key, required this.message, required this.onRetry});
  final String message;
  final VoidCallback? onRetry;
  @override
  Widget build(BuildContext context) => Card(
      child: Padding(
          padding: const EdgeInsets.all(16),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            const Icon(Icons.cloud_off_outlined),
            const SizedBox(height: 8),
            Text(message),
            if (onRetry != null)
              TextButton.icon(
                  onPressed: onRetry,
                  icon: const Icon(Icons.refresh),
                  label: const Text('Actualiser'))
          ])));
}

/// Accessible, responsive content column; forms and result cards keep
/// the same readable layout on small phones and desktop.
class AdmissionScaffold extends StatelessWidget {
  const AdmissionScaffold(
      {super.key, required this.title, required this.children, this.actions});
  final String title;
  final List<Widget> children;
  final List<Widget>? actions;
  @override
  Widget build(BuildContext context) {
    final items = <Widget>[
      ...children,
      Padding(
          padding: const EdgeInsets.symmetric(vertical: 14),
          child: Center(
              child: Text('From Volcano Tech',
                  style: Theme.of(context).textTheme.labelMedium?.copyWith(
                      color: Theme.of(context).colorScheme.onSurfaceVariant)))),
    ];
    return Scaffold(
        appBar: AppBar(title: Text(title), actions: actions),
        body: SafeArea(
            child: Center(
                child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 960),
                    child: ListView.separated(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
                        itemCount: items.length,
                        separatorBuilder: (_, __) => const SizedBox(height: 10),
                        itemBuilder: (_, index) => items[index])))));
  }
}

class CandidateAdmissionsPage extends ConsumerStatefulWidget {
  const CandidateAdmissionsPage({super.key});
  @override
  ConsumerState<CandidateAdmissionsPage> createState() =>
      _CandidateAdmissionsPageState();
}

class _CandidateAdmissionsPageState
    extends ConsumerState<CandidateAdmissionsPage> with WidgetsBindingObserver {
  final _slug = TextEditingController();
  List<CandidateApplication> _mine = [];
  List<AdmissionCampaign> _campaigns = [];
  String? _error;
  bool _loading = false;
  int _revision = 0;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
  }

  @override
  void dispose() {
    ++_revision;
    WidgetsBinding.instance.removeObserver(this);
    _slug.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _load();
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      ++_revision;
      if (mounted) {
        setState(() {
          _mine = [];
          _campaigns = [];
          _loading = false;
        });
      }
    }
  }

  Future<void> _load({bool search = false}) async {
    final revision = ++_revision;
    final accountRevision = SecureSessionStore.sessionRevision;
    setState(() {
      _loading = true;
      _error = null;
      _mine = [];
      if (search) _campaigns = [];
    });
    try {
      final query = ref.read(candidateAdmissionQueriesProvider);
      final mine = await query.mine();
      final campaigns = search
          ? await query.publicCampaigns(_slug.text.trim().toLowerCase())
          : _campaigns;
      if (!mounted ||
          revision != _revision ||
          accountRevision != SecureSessionStore.sessionRevision) {
        return;
      }
      setState(() {
        _mine = mine;
        _campaigns = campaigns;
        _loading = false;
      });
    } catch (error) {
      if (!mounted || revision != _revision) return;
      setState(() {
        _error = admissionError(error);
        _loading = false;
        _mine = [];
        _campaigns = [];
      });
    }
  }

  Future<void> _openApplication(String id) async {
    await context.push('/admissions/application/${Uri.encodeComponent(id)}');
    if (mounted) await _load();
  }

  Future<void> _start(AdmissionCampaign campaign) async {
    final revision = _revision;
    try {
      final detail = await ref
          .read(candidateAdmissionQueriesProvider)
          .publicCampaign(_slug.text.trim().toLowerCase(), campaign.slug);
      if (!mounted || revision != _revision) return;
      if (detail.campaign.availability != 'open') {
        throw const AdmissionFailure('application_campaign_not_open');
      }
      final fields = await showCandidateForm(context,
          title: 'Nouvelle candidature', intro: detail.campaign.title);
      if (fields == null || !mounted || revision != _revision) return;
      final application = await ref
          .read(candidateAdmissionCommandsProvider)
          .createApplication(campaign.id, fields);
      if (mounted && revision == _revision) {
        await _openApplication(application.id);
      }
    } catch (error) {
      if (mounted) setState(() => _error = admissionError(error));
    }
  }

  @override
  Widget build(BuildContext context) =>
      AdmissionScaffold(title: 'Admissions', actions: [
        IconButton(
            tooltip: 'Actualiser',
            onPressed: _loading ? null : _load,
            icon: const Icon(Icons.refresh))
      ], children: [
        const AdmissionHeader(
            icon: Icons.school_outlined,
            title: 'Préparer mon entrée à l’université',
            subtitle:
                'Rechercher une campagne, préparer mon dossier et suivre la réponse de l’établissement.'),
        if (_error != null)
          OnlineNotice(message: _error!, onRetry: _loading ? null : _load),
        if (_loading) const LinearProgressIndicator(),
        const SizedBox(height: 16),
        Text('Mes candidatures', style: Theme.of(context).textTheme.titleLarge),
        if (!_loading && _mine.isEmpty)
          const Card(
              child: ListTile(
                  leading: Icon(Icons.folder_open_outlined),
                  title: Text('Aucune candidature'),
                  subtitle: Text('Commencez par une campagne ouverte.'))),
        for (final application in _mine)
          Card(
              child: ListTile(
                  leading: const Icon(Icons.assignment_ind_outlined),
                  title: Text(application.fullName),
                  subtitle: Text(admissionStatus(application.state)),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => _openApplication(application.id))),
        const SizedBox(height: 20),
        Text('Trouver une campagne',
            style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 10),
        TextField(
            controller: _slug,
            decoration: const InputDecoration(
                labelText: 'Code public de l’établissement',
                prefixIcon: Icon(Icons.domain_outlined),
                helperText: 'Demandez ce code à votre établissement.'),
            textInputAction: TextInputAction.search,
            onSubmitted: (_) {
              if (_slug.text.trim().isNotEmpty && !_loading) {
                _load(search: true);
              }
            }),
        const SizedBox(height: 12),
        FilledButton.icon(
            onPressed: _loading
                ? null
                : () {
                    if (_slug.text.trim().isNotEmpty) _load(search: true);
                  },
            icon: const Icon(Icons.search),
            label: const Text('Rechercher les admissions')),
        for (final campaign in _campaigns)
          Card(
              child: Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.event_available_outlined),
                            title: Text(campaign.title),
                            subtitle: Text(admissionStatus(
                                campaign.availability ?? campaign.state))),
                        Text(campaign.feeLabel),
                        if (campaign.eligibilitySummary != null)
                          Text(campaign.eligibilitySummary!),
                        if (campaign.contactEmail != null)
                          Text('Contact : ${campaign.contactEmail}'),
                        if (campaign.summary.isNotEmpty) Text(campaign.summary),
                        if (campaign.instructions.isNotEmpty)
                          Text(campaign.instructions),
                        const SizedBox(height: 10),
                        FilledButton.icon(
                            onPressed:
                                campaign.availability == 'open' && !_loading
                                    ? () => _start(campaign)
                                    : null,
                            icon: const Icon(Icons.edit_document),
                            label: const Text('Commencer la candidature'))
                      ]))),
      ]);
}

Future<CandidateFields?> showCandidateForm(BuildContext context,
    {required String title,
    String? intro,
    CandidateApplication? initial}) async {
  final controllers = [
    TextEditingController(text: initial?.familyName),
    TextEditingController(text: initial?.givenNames),
    TextEditingController(text: initial?.birthDate),
    TextEditingController(text: initial?.nationality),
    TextEditingController(text: initial?.email),
    TextEditingController(text: initial?.phone),
    TextEditingController(text: initial?.city),
    TextEditingController(text: initial?.address),
    TextEditingController(text: initial?.countryCode),
    TextEditingController(text: initial?.gender)
  ];
  final key = GlobalKey<FormState>();
  try {
    return await showDialog<CandidateFields>(
        context: context,
        builder: (context) => AlertDialog(
                title: Text(title),
                content: SizedBox(
                    width: 480,
                    child: SingleChildScrollView(
                        child: Form(
                            key: key,
                            child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  if (intro != null) Text(intro),
                                  for (var i = 0; i < controllers.length; i++)
                                    Padding(
                                        padding:
                                            const EdgeInsets.only(bottom: 9),
                                        child: TextFormField(
                                            controller: controllers[i],
                                            decoration: InputDecoration(
                                                labelText: const [
                                              'Nom *',
                                              'Prénom(s) et postnom *',
                                              'Date de naissance (AAAA-MM-JJ)',
                                              'Nationalité (code pays)',
                                              'Adresse e-mail',
                                              'Téléphone',
                                              'Ville',
                                              'Adresse',
                                              'Pays (code)',
                                              'Genre'
                                            ][i]),
                                            validator: (value) => i < 2 &&
                                                    (value?.trim().isEmpty ??
                                                        true)
                                                ? 'Champ obligatoire'
                                                : null))
                                ])))),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context),
                      child: const Text('Annuler')),
                  FilledButton(
                      onPressed: () {
                        if (key.currentState?.validate() != true) return;
                        String? opt(int i) => controllers[i].text.trim().isEmpty
                            ? null
                            : controllers[i].text.trim();
                        Navigator.pop(
                            context,
                            CandidateFields(
                                familyName: controllers[0].text.trim(),
                                givenNames: controllers[1].text.trim(),
                                birthDate: opt(2),
                                nationality: opt(3),
                                email: opt(4),
                                phone: opt(5),
                                city: opt(6),
                                address: opt(7),
                                countryCode: opt(8),
                                gender: opt(9)));
                      },
                      child: const Text('Enregistrer'))
                ]));
  } finally {
    for (final controller in controllers) {
      controller.dispose();
    }
  }
}

class CandidateApplicationPage extends ConsumerStatefulWidget {
  const CandidateApplicationPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<CandidateApplicationPage> createState() =>
      _CandidateApplicationPageState();
}

class _CandidateApplicationPageState
    extends ConsumerState<CandidateApplicationPage>
    with WidgetsBindingObserver {
  CandidateDetail? _detail;
  ResumeCandidateUpload? _upload;
  String? _error, _progress;
  bool _busy = false;
  int _revision = 0;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
  }

  @override
  void dispose() {
    ++_revision;
    _upload?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && !_busy) {
      _load();
    } else if (state == AppLifecycleState.paused) {
      ++_revision;
      _upload?.cancel();
      _upload = null;
      if (mounted) {
        setState(() {
          _detail = null;
          _busy = false;
          _progress = null;
        });
      }
    }
  }

  Future<void> _load() async {
    final revision = ++_revision;
    setState(() {
      _busy = true;
      _error = null;
      _detail = null;
    });
    try {
      final value = await ref
          .read(candidateAdmissionQueriesProvider)
          .candidateDetail(widget.id);
      if (!mounted || revision != _revision) return;
      setState(() {
        _detail = value;
        _busy = false;
      });
    } catch (error) {
      if (mounted && revision == _revision) {
        setState(() {
          _error = admissionError(error);
          _busy = false;
        });
      }
    }
  }

  Future<void> _action(
      Future<void> Function(CandidateAdmissionCommands commands) action) async {
    if (_busy) return;
    final revision = ++_revision;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await action(ref.read(candidateAdmissionCommandsProvider));
      if (mounted && revision == _revision) await _load();
    } catch (error) {
      if (mounted && revision == _revision) {
        setState(() {
          _busy = false;
          _detail = null;
          _error = admissionError(error);
          if (error is AdmissionFailure && error.kind == 'forbidden') {
            _upload?.cancel();
            _upload = null;
          }
        });
      }
    }
  }

  Future<void> _pickFile(AdmissionRequirement requirement) async {
    final revision = _revision;
    final accountRevision = SecureSessionStore.sessionRevision;
    final chosen = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['pdf', 'png', 'jpg', 'jpeg', 'webp'],
        withData: true);
    if (!mounted ||
        chosen == null ||
        chosen.files.single.bytes == null ||
        accountRevision != SecureSessionStore.sessionRevision) {
      return;
    }
    if (revision != _revision) {
      await _load();
      if (!mounted || _detail?.application.state != 'draft') return;
    }
    final file = chosen.files.single;
    final mime = switch (file.extension?.toLowerCase()) {
      'pdf' => 'application/pdf',
      'jpg' || 'jpeg' => 'image/jpeg',
      'png' => 'image/png',
      'webp' => 'image/webp',
      _ => 'application/octet-stream'
    };
    _upload?.cancel();
    _upload = ResumeCandidateUpload(
        applicationId: widget.id,
        requirement: requirement.code,
        name: file.name,
        mime: mime,
        bytes: file.bytes!);
    await _resumeUpload();
  }

  Future<void> _resumeUpload() async {
    final upload = _upload;
    if (upload == null) return;
    await _action((commands) async {
      await upload.run(commands, (done, total) {
        if (mounted) {
          setState(
              () => _progress = 'Pièce : $done/$total parties transférées');
        }
      });
      upload.cancel();
      _upload = null;
      if (mounted) setState(() => _progress = null);
    });
  }

  Future<void> _confirm(String title, String description,
      Future<void> Function(CandidateAdmissionCommands) action) async {
    final revision = _revision;
    final yes = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
                title: Text(title),
                content: Text(description),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context, false),
                      child: const Text('Annuler')),
                  FilledButton(
                      onPressed: () => Navigator.pop(context, true),
                      child: const Text('Confirmer'))
                ]));
    if (yes == true && mounted && revision == _revision) await _action(action);
  }

  @override
  Widget build(BuildContext context) {
    final detail = _detail;
    final application = detail?.application;
    final editable = application?.state == 'draft';
    final finalStatus =
        const {'admitted', 'refused', 'withdrawn'}.contains(detail?.status);
    return AdmissionScaffold(title: 'Mon dossier', actions: [
      IconButton(
          tooltip: 'Actualiser',
          onPressed: _busy ? null : _load,
          icon: const Icon(Icons.refresh))
    ], children: [
      const AdmissionHeader(
          icon: Icons.folder_shared_outlined,
          title: 'Dossier de candidature',
          subtitle:
              'Les états et décisions sont confirmés par le serveur. Les pièces ne sont pas conservées hors connexion.'),
      if (_busy) const LinearProgressIndicator(),
      if (_error != null)
        OnlineNotice(message: _error!, onRetry: _busy ? null : _load),
      if (_progress != null) Text(_progress!),
      if (_upload != null && !_busy)
        OutlinedButton.icon(
            onPressed: _resumeUpload,
            icon: const Icon(Icons.cloud_upload_outlined),
            label: const Text('Reprendre le transfert')),
      if (detail != null && application != null) ...[
        Card(
            child: ListTile(
                leading: const Icon(Icons.badge_outlined),
                title: Text(application.fullName),
                subtitle: Text(admissionStatus(detail.status)),
                trailing: const Icon(Icons.verified_user_outlined))),
        if (detail.reason != null)
          Card(
              child: ListTile(
                  leading: const Icon(Icons.info_outline),
                  title: const Text('Message de la scolarité'),
                  subtitle: Text(detail.reason!))),
        if (editable)
          OutlinedButton.icon(
              onPressed: _busy
                  ? null
                  : () async {
                      final version = _revision;
                      final fields = await showCandidateForm(context,
                          title: 'Mes informations', initial: application);
                      if (fields != null && mounted && version == _revision) {
                        await _action((c) async {
                          await c.updateApplication(
                              widget.id, application.version, fields);
                        });
                      }
                    },
              icon: const Icon(Icons.edit_outlined),
              label: const Text('Modifier mes informations')),
        const SizedBox(height: 16),
        Text('Pièces demandées', style: Theme.of(context).textTheme.titleLarge),
        for (final requirement in detail.requirements)
          Card(
              child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(
                                detail.missing.contains(requirement.code)
                                    ? Icons.warning_amber_outlined
                                    : Icons.description_outlined),
                            title: Text(requirement.label),
                            subtitle: Text(requirement.required
                                ? 'Obligatoire'
                                : 'Facultative')),
                        if (requirement.description != null)
                          Text(requirement.description!),
                        for (final document in detail.documents.where((d) =>
                            d.requirementCode == requirement.code &&
                            d.state == 'uploaded'))
                          ListTile(
                              leading: const Icon(Icons.check_circle_outline),
                              title: Text(document.name),
                              subtitle: Text(admissionStatus(document.state)),
                              trailing: editable
                                  ? IconButton(
                                      tooltip: 'Supprimer la pièce',
                                      onPressed: _busy
                                          ? null
                                          : () => _confirm(
                                              'Supprimer la pièce',
                                              'Cette pièce sera retirée du dossier.',
                                              (c) => c.deleteDocument(
                                                  widget.id, document.id)),
                                      icon: const Icon(Icons.delete_outline))
                                  : null),
                        if (editable && requirement.documentRequired)
                          OutlinedButton.icon(
                              onPressed:
                                  _busy ? null : () => _pickFile(requirement),
                              icon: const Icon(Icons.attach_file),
                              label:
                                  const Text('Ajouter / remplacer la pièce')),
                      ]))),
        const SizedBox(height: 12),
        if (editable) ...[
          Text('Déclarations', style: Theme.of(context).textTheme.titleLarge),
          for (final entry in const {
            'privacy':
                'Je reconnais que les informations et pièces de ce dossier sont traitées par l’établissement pour instruire ma candidature. Elles ne doivent pas être partagées publiquement.',
            'application_declaration':
                'Je déclare que les informations et documents transmis pour cette candidature sont exacts et m’appartiennent ou que je suis autorisé à les transmettre.'
          }.entries)
            Card(
                child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(entry.value),
                          const SizedBox(height: 8),
                          if (detail.consents.contains(entry.key))
                            const ListTile(
                                contentPadding: EdgeInsets.zero,
                                leading: Icon(Icons.check_circle_outline),
                                title: Text('Déclaration enregistrée'))
                          else
                            OutlinedButton.icon(
                                onPressed: _busy
                                    ? null
                                    : () => _confirm(
                                        'Accepter la déclaration',
                                        entry.value,
                                        (c) => c.consent(widget.id, entry.key,
                                            'pilote-2026-12', entry.value)),
                                icon: const Icon(Icons.fact_check_outlined),
                                label: const Text('Lire et accepter')),
                        ]))),
          if (detail.missing.isNotEmpty)
            Text('${detail.missing.length} élément(s) à compléter.'),
          FilledButton.icon(
              onPressed: _busy
                  ? null
                  : () => _confirm(
                      'Soumettre le dossier',
                      'L’établissement recevra la version actuelle. Vous ne pourrez plus la modifier sans demande de correction.',
                      (c) => c.submit(widget.id, application.version)),
              icon: const Icon(Icons.send_outlined),
              label: const Text('Soumettre le dossier')),
        ],
        if (!finalStatus)
          TextButton.icon(
              onPressed: _busy
                  ? null
                  : () => _confirm(
                      'Retirer la candidature',
                      'Le retrait est définitif pour la candidature en cours.',
                      (c) => c.withdraw(widget.id, application.version)),
              icon: const Icon(Icons.cancel_outlined),
              label: const Text('Retirer ma candidature')),
      ],
    ]);
  }
}
