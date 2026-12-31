import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/staff_admission_ports.dart';
import '../domain/admission_models.dart';
import '../domain/staff_admission_models.dart';
import 'staff_admission_common.dart';

class StaffCampaignsPage extends ConsumerStatefulWidget {
  const StaffCampaignsPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<StaffCampaignsPage> createState() => _StaffCampaignsState();
}

class _StaffCampaignsState
    extends StaffRemoteState<StaffCampaignsPage, List<AdmissionCampaign>> {
  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.admissions;
  @override
  Future<List<AdmissionCampaign>> fetch(StaffAdmissionQueries queries) =>
      queries.campaigns(institution);
  Future<void> _create() async {
    final choices = await perform((_) => queries.curricula(institution));
    if (!mounted || choices == null) return;
    final draft = await campaignForm(context, choices);
    if (draft == null || !mounted) return;
    final campaign = await perform((c) => c.createCampaign(institution, draft));
    if (campaign != null && mounted) {
      await context
          .push('/campus/admissions/$institution/campaign/${campaign.id}');
      if (mounted) await reload();
    }
  }

  @override
  Widget build(BuildContext context) => screen(
          'Admissions',
          Icons.how_to_reg_outlined,
          'Préparez les campagnes de recrutement et instruisez les candidatures selon vos droits.',
          [
            if (data != null) ...[
              Card(
                  child: ListTile(
                      leading: const Icon(Icons.inbox_outlined),
                      title: const Text('File des candidatures'),
                      subtitle: const Text(
                          'Dossiers soumis, vérification et décisions'),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () async {
                        await context
                            .push('/campus/admissions/$institution/queue');
                        if (mounted) await reload();
                      })),
              if (can('campaigns.create'))
                FilledButton.icon(
                  onPressed: _create,
                  icon: const Icon(Icons.add_circle_outline),
                  label: const Text('Nouvelle campagne')),
              admissionSection(context, 'Campagnes'),
              if (data!.isEmpty)
                admissionEmpty(
                    'Aucune campagne',
                    'Créez une campagne à partir d’une maquette publiée.',
                    Icons.event_note_outlined),
              for (final c in data!)
                Card(
                    child: ListTile(
                        leading: const Icon(Icons.event_available_outlined),
                        title: Text(c.title),
                        subtitle: Text(
                            '${admissionStatus(c.state)} · ${c.opensAt.split('T').first} au ${c.closesAt.split('T').first}'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () async {
                          await context.push(
                              '/campus/admissions/$institution/campaign/${c.id}');
                          if (mounted) await reload();
                        })),
            ],
          ]);
}

class StaffCampaignPage extends ConsumerStatefulWidget {
  const StaffCampaignPage(
      {super.key, required this.id, required this.campaignId});
  final String id, campaignId;
  @override
  ConsumerState<StaffCampaignPage> createState() => _StaffCampaignState();
}

class _StaffCampaignState
    extends StaffRemoteState<StaffCampaignPage, CampaignDetail> {
  CampaignValidation? _validation;
  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.admissions;
  @override
  Future<CampaignDetail> fetch(StaffAdmissionQueries queries) =>
      queries.campaign(institution, widget.campaignId);
  Future<void> _transition(
      AdmissionCampaign c, String action, String label) async {
    if (!await confirmAdmission(context, label,
            'Cette opération modifie l’état officiel de la campagne.') ||
        !mounted) {
      return;
    }
    _validation = null;
    await perform((api) => api.transitionCampaign(institution, c, action));
  }

  Future<void> _edit(AdmissionCampaign c) async {
    final draft = await campaignForm(
        context,
        [
          CurriculumChoice(
              c.curriculumId, c.programId, c.yearId, 'Maquette de la campagne')
        ],
        initial: c);
    if (draft != null && mounted) {
      _validation = null;
      await perform((api) => api.editCampaign(institution, c, draft));
    }
  }

  Future<void> _add() async {
    final r = await requirementForm(context);
    if (r != null && mounted) {
      _validation = null;
      await perform(
          (api) => api.addRequirement(institution, widget.campaignId, r));
    }
  }

  @override
  Widget build(BuildContext context) {
    final detail = data, c = detail?.campaign;
    return screen('Campagne', Icons.event_available_outlined,
        'Informations, pièces requises et publication officielle.', [
      if (c != null && detail != null) ...[
        Card(
            child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(children: [
                        const CircleAvatar(
                            radius: 24, child: Icon(Icons.campaign_outlined)),
                        const SizedBox(width: 12),
                        Expanded(
                            child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                              Text(c.title,
                                  style: Theme.of(context)
                                      .textTheme
                                      .titleLarge
                                      ?.copyWith(fontWeight: FontWeight.w800)),
                              Text('Code public : ${c.slug}',
                                  style:
                                      Theme.of(context).textTheme.bodyMedium),
                            ])),
                      ]),
                      const SizedBox(height: 12),
                      Wrap(spacing: 8, runSpacing: 8, children: [
                        Chip(
                            avatar: const Icon(Icons.flag_outlined),
                            label: Text(admissionStatus(c.state))),
                        Chip(
                            avatar: const Icon(Icons.groups_outlined),
                            label: Text(c.capacity == null
                                ? 'Capacité non limitée'
                                : '${c.capacity} places')),
                      ]),
                      const SizedBox(height: 8),
                      Text(
                          'Ouverture : ${c.opensAt.split('T').first} · Clôture : ${c.closesAt.split('T').first}'),
                      Text(c.feeLabel),
                      if (c.contactEmail != null)
                        Text('Contact : ${c.contactEmail}'),
                      if (c.summary.isNotEmpty) ...[
                        const Divider(),
                        Text(c.summary)
                      ],
                      if (c.instructions.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        Text(c.instructions)
                      ],
                    ]))),
        if (c.state == 'draft' && can('campaigns.edit'))
          OutlinedButton.icon(
              onPressed: () => _edit(c),
              icon: const Icon(Icons.edit_outlined),
              label: const Text('Modifier la campagne')),
        admissionSection(context, 'Pièces et conditions'),
        for (final r in detail.requirements)
          Card(
              child: ListTile(
                  leading: Icon(r.documentRequired
                      ? Icons.description_outlined
                      : Icons.fact_check_outlined),
                  title: Text(r.label),
                  subtitle: Text(
                      '${r.code} · ${r.required ? 'Obligatoire' : 'Facultatif'}'),
                  trailing: c.state == 'draft' &&
                          r.id != null &&
                          can('campaigns.requirements')
                      ? IconButton(
                          tooltip: 'Supprimer la condition',
                          icon: const Icon(Icons.delete_outline),
                          onPressed: () async {
                            if (await confirmAdmission(context,
                                    'Supprimer la condition', r.label) &&
                                mounted) {
                              _validation = null;
                              await perform((api) => api.removeRequirement(
                                  institution, c.id, r.id!));
                            }
                          })
                      : null)),
        if (c.state == 'draft') ...[
          if (can('campaigns.requirements'))
            OutlinedButton.icon(
              onPressed: _add,
              icon: const Icon(Icons.add),
              label: const Text('Ajouter une condition')),
          OutlinedButton.icon(
              onPressed: () async {
                final v =
                    await perform((_) => queries.validate(institution, c.id));
                if (v != null && mounted) setState(() => _validation = v);
              },
              icon: const Icon(Icons.fact_check_outlined),
              label: const Text('Vérifier avant publication')),
          if (_validation != null)
            Card(
                child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                              _validation!.publishable
                                  ? 'Publication autorisée par le serveur'
                                  : 'Publication non autorisée',
                              style: Theme.of(context).textTheme.titleMedium),
                          for (final issue in _validation!.issues) Text(issue),
                        ]))),
          if (can('campaigns.publish'))
            FilledButton.icon(
              onPressed: () => _transition(c, 'publish', 'Publier la campagne'),
              icon: const Icon(Icons.publish_outlined),
              label: const Text('Publier la campagne')),
        ],
        if (c.state == 'published' && can('campaigns.close'))
          FilledButton.icon(
              onPressed: () => _transition(c, 'close', 'Clôturer la campagne'),
              icon: const Icon(Icons.event_busy_outlined),
              label: const Text('Clôturer la campagne')),
        if ((c.state == 'closed' || c.state == 'draft') &&
            can('campaigns.archive'))
          OutlinedButton.icon(
              onPressed: () =>
                  _transition(c, 'archive', 'Archiver la campagne'),
              icon: const Icon(Icons.archive_outlined),
              label: const Text('Archiver la campagne')),
      ]
    ]);
  }
}

Future<CampaignDraft?> campaignForm(
    BuildContext context, List<CurriculumChoice> choices,
    {AdmissionCampaign? initial}) async {
  if (choices.isEmpty) {
    await showDialog<void>(
        context: context,
        builder: (c) => AlertDialog(
                title: const Text('Maquette publiée requise'),
                content: const Text(
                    'Publiez d’abord une maquette pour une filière et une année académique.'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(c),
                      child: const Text('Fermer'))
                ]));
    return null;
  }
  CurriculumChoice? selected = initial == null ? null : choices.first;
  final now = DateTime.now();
  String date(DateTime d) => d.toIso8601String().split('T').first;
  final fields = [
    TextEditingController(text: initial?.title),
    TextEditingController(text: initial?.slug),
    TextEditingController(text: initial?.opensAt.split('T').first ?? date(now)),
    TextEditingController(
        text: initial?.closesAt.split('T').first ??
            date(now.add(const Duration(days: 30)))),
    TextEditingController(text: initial?.capacity?.toString()),
    TextEditingController(text: initial?.summary),
    TextEditingController(text: initial?.instructions),
    TextEditingController(text: initial?.contactEmail),
    TextEditingController(text: initial?.campusLabel),
    TextEditingController(text: initial?.intakeLabel),
    TextEditingController(text: initial?.eligibilitySummary),
    TextEditingController(text: (initial?.feeMinor ?? 0).toString()),
    TextEditingController(text: initial?.currency ?? 'USD'),
    TextEditingController(text: initial?.studyMode ?? 'on_campus')
  ];
  final key = GlobalKey<FormState>();
  try {
    return await showDialog<CampaignDraft>(
        context: context,
        builder: (c) => StatefulBuilder(
            builder: (c, setLocal) => AlertDialog(
                    title: Text(initial == null
                        ? 'Nouvelle campagne'
                        : 'Modifier la campagne'),
                    content: SizedBox(
                        width: 500,
                        child: SingleChildScrollView(
                            child: Form(
                                key: key,
                                child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      DropdownButtonFormField<CurriculumChoice>(
                                          initialValue: selected,
                                          isExpanded: true,
                                          decoration: const InputDecoration(
                                              labelText:
                                                  'Maquette publiée · filière et année'),
                                          items: [
                                            for (final choice in choices)
                                              DropdownMenuItem(
                                                  value: choice,
                                                  child: Text(choice.label,
                                                      overflow: TextOverflow
                                                          .ellipsis))
                                          ],
                                          onChanged: initial == null
                                              ? (v) =>
                                                  setLocal(() => selected = v)
                                              : null,
                                          validator: (v) => v == null
                                              ? 'Choisissez une maquette'
                                              : null),
                                      for (var i = 0;
                                          i < fields.length - 1;
                                          i++)
                                        Padding(
                                            padding:
                                                const EdgeInsets.only(top: 10),
                                            child: TextFormField(
                                                controller: fields[i],
                                                decoration: InputDecoration(
                                                    labelText: const [
                                                  'Titre',
                                                  'Code public (sans espace)',
                                                  'Ouverture (AAAA-MM-JJ)',
                                                  'Clôture (AAAA-MM-JJ)',
                                                  'Capacité (facultatif)',
                                                  'Présentation',
                                                  'Instructions',
                                                  'E-mail de contact',
                                                  'Campus (facultatif)',
                                                  'Session (facultatif)',
                                                  'Critères d’admissibilité',
                                                  'Frais en centimes (0 si gratuit)',
                                                  'Devise (USD/CDF)'
                                                ][i]),
                                                maxLines:
                                                    const [5, 6, 10].contains(i)
                                                        ? 3
                                                        : 1,
                                                keyboardType:
                                                    (i == 4 || i == 11)
                                                        ? TextInputType.number
                                                        : TextInputType.text,
                                                validator: (v) {
                                                  final value = v?.trim() ?? '';
                                                  if (i < 4 && value.isEmpty) {
                                                    return 'Champ obligatoire';
                                                  }
                                                  if (i == 1 &&
                                                      !RegExp(r'^[a-z0-9-]+$')
                                                          .hasMatch(value)) {
                                                    return 'Lettres minuscules, chiffres et tirets';
                                                  }
                                                  if ((i == 2 || i == 3) &&
                                                      DateTime.tryParse(
                                                              value) ==
                                                          null) {
                                                    return 'Date invalide';
                                                  }
                                                  if (i == 4 &&
                                                      value.isNotEmpty &&
                                                      (int.tryParse(value) ==
                                                              null ||
                                                          int.parse(value) <=
                                                              0)) {
                                                    return 'Nombre positif attendu';
                                                  }
                                                  if (i == 11 &&
                                                      (int.tryParse(value) ==
                                                              null ||
                                                          int.parse(value) <
                                                              0)) {
                                                    return 'Montant non négatif';
                                                  }
                                                  if (i == 12 &&
                                                      !RegExp(r'^[A-Z]{3}$')
                                                          .hasMatch(value)) {
                                                    return 'Code devise à trois lettres';
                                                  }
                                                  return null;
                                                })),
                                      const SizedBox(height: 10),
                                      DropdownButtonFormField<String>(
                                        initialValue: fields[13].text,
                                        isExpanded: true,
                                        decoration: const InputDecoration(
                                            labelText: 'Modalité des études'),
                                        items: const [
                                          DropdownMenuItem(
                                              value: 'on_campus',
                                              child: Text('En présentiel')),
                                          DropdownMenuItem(
                                              value: 'online',
                                              child: Text('À distance')),
                                          DropdownMenuItem(
                                              value: 'hybrid',
                                              child: Text('Hybride')),
                                        ],
                                        onChanged: (value) {
                                          if (value != null) {
                                            fields[13].text = value;
                                          }
                                        },
                                      ),
                                    ])))),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(c),
                          child: const Text('Annuler')),
                      FilledButton(
                          onPressed: () {
                            if (key.currentState?.validate() != true ||
                                selected == null) {
                              return;
                            }
                            final start = DateTime.parse(fields[2].text.trim())
                                    .toUtc(),
                                end = DateTime.parse(fields[3].text.trim())
                                    .add(const Duration(hours: 23, minutes: 59))
                                    .toUtc();
                            if (!end.isAfter(start)) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                  const SnackBar(
                                      content: Text(
                                          'La clôture doit suivre l’ouverture.')));
                              return;
                            }
                            Navigator.pop(
                                c,
                                CampaignDraft(
                                    curriculum: selected!,
                                    title: fields[0].text.trim(),
                                    slug: fields[1].text.trim(),
                                    opensAt: start.toIso8601String(),
                                    closesAt: end.toIso8601String(),
                                    capacity:
                                        int.tryParse(fields[4].text.trim()),
                                    summary: fields[5].text.trim(),
                                    instructions: fields[6].text.trim(),
                                    contactEmail: fields[7].text.trim().isEmpty
                                        ? null
                                        : fields[7].text.trim(),
                                    campusLabel: fields[8].text.trim().isEmpty
                                        ? null
                                        : fields[8].text.trim(),
                                    intakeLabel: fields[9].text.trim().isEmpty
                                        ? null
                                        : fields[9].text.trim(),
                                    eligibilitySummary:
                                        fields[10].text.trim().isEmpty
                                            ? null
                                            : fields[10].text.trim(),
                                    feeMinor: int.parse(fields[11].text.trim()),
                                    currency: fields[12].text.trim(),
                                    studyMode: fields[13].text.trim()));
                          },
                          child: const Text('Enregistrer'))
                    ])));
  } finally {
    for (final f in fields) {
      f.dispose();
    }
  }
}

Future<AdmissionRequirement?> requirementForm(BuildContext context) async {
  final code = TextEditingController(),
      label = TextEditingController(),
      description = TextEditingController();
  bool required = true, document = true;
  final form = GlobalKey<FormState>();
  try {
    return await showDialog<AdmissionRequirement>(
        context: context,
        builder: (c) => StatefulBuilder(
            builder: (c, update) => AlertDialog(
                    title: const Text('Nouvelle condition'),
                    content: Form(
                        key: form,
                        child: SingleChildScrollView(
                            child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                              TextFormField(
                                  controller: code,
                                  decoration:
                                      const InputDecoration(labelText: 'Code'),
                                  validator: (x) =>
                                      x == null || x.trim().isEmpty
                                          ? 'Code obligatoire'
                                          : null),
                              TextFormField(
                                  controller: label,
                                  decoration: const InputDecoration(
                                      labelText: 'Libellé'),
                                  validator: (x) =>
                                      x == null || x.trim().isEmpty
                                          ? 'Libellé obligatoire'
                                          : null),
                              TextFormField(
                                  controller: description,
                                  decoration: const InputDecoration(
                                      labelText: 'Description (facultatif)')),
                              SwitchListTile(
                                  title: const Text('Obligatoire'),
                                  value: required,
                                  onChanged: (v) => update(() => required = v)),
                              SwitchListTile(
                                  title: const Text('Document à fournir'),
                                  value: document,
                                  onChanged: (v) => update(() => document = v)),
                            ]))),
                    actions: [
                      TextButton(
                          onPressed: () => Navigator.pop(c),
                          child: const Text('Annuler')),
                      FilledButton(
                          onPressed: () {
                            if (form.currentState?.validate() != true) return;
                            Navigator.pop(
                                c,
                                AdmissionRequirement(
                                    code: code.text.trim(),
                                    label: label.text.trim(),
                                    description: description.text.trim(),
                                    required: required,
                                    documentRequired: document));
                          },
                          child: const Text('Ajouter'))
                    ])));
  } finally {
    code.dispose();
    label.dispose();
    description.dispose();
  }
}
