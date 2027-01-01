import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../campus/domain/campus_workspace.dart';
import '../application/staff_admission_ports.dart';
import '../application/admission_ports.dart';
import '../domain/admission_models.dart';
import '../domain/staff_admission_models.dart';
import '../../graduation/presentation/my_degrees.dart';
import '../../student_lists/presentation/student_access_card.dart';
import 'staff_admission_common.dart';

class StudentRecordsPage extends ConsumerStatefulWidget {
  const StudentRecordsPage({super.key, required this.id});
  final String id;
  @override
  ConsumerState<StudentRecordsPage> createState() => _StudentRecordsState();
}

class _StudentRecordsState
    extends StaffRemoteState<StudentRecordsPage, List<StudentSummary>> {
  @override
  String get institution => widget.id;
  @override
  CampusWorkspaceAction get capability => CampusWorkspaceAction.studentRecords;
  @override
  Future<List<StudentSummary>> fetch(StaffAdmissionQueries queries) =>
      queries.students(institution);
  String _filter = '';
  @override
  Widget build(BuildContext context) {
    final rows = (data ?? []).where((s) => '${s.fullName} ${s.matricule}'
        .toLowerCase()
        .contains(_filter.toLowerCase()));
    return screen(
        'Scolarité',
        Icons.badge_outlined,
        'Dossiers officiels et inscriptions annuelles. Un étudiant conserve son matricule.',
        [
          TextField(
              decoration: const InputDecoration(
                  labelText: 'Rechercher un nom ou un matricule',
                  prefixIcon: Icon(Icons.search)),
              onChanged: (v) => setState(() => _filter = v)),
          const SizedBox(height: 12),
          if (can('records.matriculate'))
            Align(
                alignment: AlignmentDirectional.centerStart,
                child: FilledButton.tonalIcon(
                    onPressed: () async {
                      await context
                          .push('/campus/student-records/$institution/list');
                      if (mounted) await reload();
                    },
                    icon: const Icon(Icons.upload_file_outlined),
                    label: const Text('Importer une liste'))),
          if (can('records.reenrol'))
            Align(
                alignment: AlignmentDirectional.centerStart,
                child: FilledButton.tonalIcon(
                    onPressed: () async {
                      await context.push(
                          '/campus/student-records/$institution/next-year');
                      if (mounted) await reload();
                    },
                    icon: const Icon(Icons.event_repeat_outlined),
                    label: const Text('Passer à l’année suivante'))),
          if (can('records.matriculate'))
            Align(
                alignment: AlignmentDirectional.centerStart,
                child: FilledButton.tonalIcon(
                    onPressed: () async {
                      await context.push(
                          '/campus/student-records/$institution/next-cycle');
                      if (mounted) await reload();
                    },
                    icon: const Icon(Icons.school_outlined),
                    label: const Text('Inscrire des diplômés en Master'))),
          if (rows.isEmpty)
            admissionEmpty(
                'Aucun dossier',
                'Importez votre liste, ou inscrivez un candidat admis.',
                Icons.folder_shared_outlined),
          for (final s in rows)
            Card(
                child: ListTile(
                    leading:
                        const CircleAvatar(child: Icon(Icons.person_outline)),
                    title: Text(s.fullName),
                    subtitle:
                        Text('${s.matricule} · ${admissionStatus(s.state)}'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () async {
                      await context.push(
                          '/campus/student-records/$institution/dossier/${s.id}');
                      if (mounted) await reload();
                    })),
        ]);
  }
}

class StudentDossierPage extends ConsumerStatefulWidget {
  const StudentDossierPage({super.key, required this.id, this.studentId});
  final String id;
  final String? studentId;
  @override
  ConsumerState<StudentDossierPage> createState() => _StudentDossierState();
}

class _StudentDossierState
    extends StaffRemoteState<StudentDossierPage, StudentDossier> {
  @override
  String get institution => widget.id;
  bool get _own => widget.studentId == null;
  bool _may(String permission) =>
      workspace?.permissions?.contains(permission) ?? true;
  @override
  CampusWorkspaceAction get capability => _own
      ? CampusWorkspaceAction.myStudentRecord
      : CampusWorkspaceAction.studentRecords;
  @override
  Future<StudentDossier> fetch(StaffAdmissionQueries queries) => _own
      ? queries.myDossier(institution)
      : queries.dossier(institution, widget.studentId!);
  Future<void> _register(StudentDossier d) async {
    final cohorts = await perform((_) => queries.cohorts(institution));
    if (cohorts == null || !mounted) return;
    final chosen = await chooseAdmission(
        context,
        'Promotion de réinscription',
        cohorts.where((c) => c.programId == d.student.programId).toList(),
        (c) => c.label);
    if (chosen == null || !mounted) return;
    if (await confirmAdmission(context, 'Réinscrire l’étudiant',
            '${d.student.fullName}\n${chosen.label}\nLe serveur contrôle l’année précédente, la promotion et la maquette.') &&
        mounted) {
      var departs = false;
      await perform((c) async {
        try {
          await c.registerYear(institution, d.student.id, chosen.id);
        } on AdmissionFailure catch (failure) {
          if (failure.kind != 'student_progression_reason_required') rethrow;
          departs = true;
        }
      });
      if (!departs || !mounted) return;
      final reason = await askAdmissionReason(
          context, 'Ce choix ne suit pas la décision du jury : motif');
      if (reason != null && mounted) {
        await perform((c) => c.registerYear(
            institution, d.student.id, chosen.id,
            reason: reason));
      }
    }
  }

  Future<void> _state(StudentDossier d) async {
    final state = await chooseAdmission(
        context, 'Nouvel état du dossier', d.allowed, admissionStatus);
    if (state == null || !mounted) return;
    final reason = await askAdmissionReason(context, 'Motif de changement');
    if (reason != null && mounted) {
      await perform((c) => c.studentState(institution, d, state, reason));
    }
  }

  Future<void> _registration(
      StudentDossier d, RegistrationSummary registration) async {
    final state = await chooseAdmission(context, 'Nouvel état de l’inscription',
        registration.allowed, admissionStatus);
    if (state == null || !mounted) return;
    final reason = await askAdmissionReason(context, 'Motif de changement');
    if (reason != null && mounted) {
      await perform((c) => c.registrationState(
          institution, d.student.id, registration, state, reason));
    }
  }

  Future<void> _edit(StudentDossier d) async {
    final x = d.student;
    final fields = [
      TextEditingController(text: x.familyName),
      TextEditingController(text: x.givenNames),
      TextEditingController(text: d.birthDate),
      TextEditingController(text: d.nationality),
      TextEditingController(text: d.email),
      TextEditingController(text: d.phone),
      TextEditingController()
    ];
    final key = GlobalKey<FormState>();
    try {
      final saved = await showDialog<bool>(
          context: context,
          builder: (c) => AlertDialog(
                  title: const Text('Correction d’identité'),
                  content: SizedBox(
                      width: 480,
                      child: SingleChildScrollView(
                          child: Form(
                              key: key,
                              child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    for (var i = 0; i < fields.length; i++)
                                      Padding(
                                          padding:
                                              const EdgeInsets.only(bottom: 8),
                                          child: TextFormField(
                                              controller: fields[i],
                                              decoration: InputDecoration(
                                                  labelText: const [
                                                'Nom',
                                                'Prénoms et postnom',
                                                'Date de naissance',
                                                'Nationalité',
                                                'E-mail',
                                                'Téléphone',
                                                'Motif obligatoire'
                                              ][i]),
                                              validator: (v) =>
                                                  (i < 2 || i == 6) &&
                                                          (v?.trim().isEmpty ??
                                                              true)
                                                      ? 'Champ obligatoire'
                                                      : null))
                                  ])))),
                  actions: [
                    TextButton(
                        onPressed: () => Navigator.pop(c, false),
                        child: const Text('Annuler')),
                    FilledButton(
                        onPressed: () {
                          if (key.currentState?.validate() == true) {
                            Navigator.pop(c, true);
                          }
                        },
                        child: const Text('Enregistrer la correction'))
                  ]));
      if (saved == true && mounted) {
        final profile = CandidateFields(
            familyName: fields[0].text.trim(),
            givenNames: fields[1].text.trim(),
            birthDate:
                fields[2].text.trim().isEmpty ? null : fields[2].text.trim(),
            nationality:
                fields[3].text.trim().isEmpty ? null : fields[3].text.trim(),
            email: fields[4].text.trim().isEmpty ? null : fields[4].text.trim(),
            phone:
                fields[5].text.trim().isEmpty ? null : fields[5].text.trim());
        await perform((c) =>
            c.correctIdentity(institution, d, profile, fields[6].text.trim()));
      }
    } finally {
      for (final field in fields) {
        field.dispose();
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final d = data, s = d?.student;
    final severalCycles = d?.registrations.any((r) => r.cycle > 1) ?? false;
    return screen(
        _own ? 'Mon dossier étudiant' : 'Dossier étudiant',
        Icons.badge_outlined,
        'Matricule, inscriptions et cours enregistrés par l’établissement. Aucun dossier privé n’est téléchargé automatiquement.',
        [
          if (d != null && s != null) ...[
            if (_own) MyDegrees(institution: institution),
            Card(
                child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(children: [
                      const CircleAvatar(
                          radius: 27,
                          child: Icon(Icons.person_outline, size: 30)),
                      const SizedBox(width: 14),
                      Expanded(
                          child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                            Text(s.fullName,
                                style: Theme.of(context).textTheme.titleLarge),
                            Text(s.matricule),
                            Text(admissionStatus(s.state)),
                          ]))
                    ]))),
            if (d.birthDate != null) Text('Date de naissance : ${d.birthDate}'),
            if (d.nationality != null) Text('Nationalité : ${d.nationality}'),
            if (d.email != null) Text('E-mail : ${d.email}'),
            if (d.phone != null) Text('Téléphone : ${d.phone}'),
            if (!_own) ...[
              if (d.awaitsOwner && _may('records.matriculate'))
                StudentAccessCard(institution: institution, dossier: d),
              if (_may('records.correct')) OutlinedButton.icon(
                  onPressed: () => _edit(d),
                  icon: const Icon(Icons.edit_outlined),
                  label: const Text('Corriger l’identité')),
              if (d.allowed.isNotEmpty && _may('records.state'))
                OutlinedButton.icon(
                    onPressed: () => _state(d),
                    icon: const Icon(Icons.rule_outlined),
                    label: const Text('Modifier l’état du dossier')),
              if (_may('records.reenrol')) FilledButton.icon(
                  onPressed: () => _register(d),
                  icon: const Icon(Icons.event_repeat_outlined),
                  label: const Text('Réinscrire à une année')),
            ],
            admissionSection(context, 'Inscriptions'),
            for (final reg in d.registrations)
              Card(
                  child: Padding(
                      padding: const EdgeInsets.all(10),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            ListTile(
                                contentPadding: EdgeInsets.zero,
                                leading: const Icon(Icons.event_note_outlined),
                                title: Text(reg.yearName ??
                                    'Année académique non renseignée'),
                                subtitle: Text([
                                  if (severalCycles) 'Cycle ${reg.cycle}',
                                  if (reg.cohortName != null) reg.cohortName!,
                                  if (reg.cohortLevel != null) reg.cohortLevel!,
                                  admissionStatus(reg.state),
                                  'Inscrit le ${reg.at.split('T').first}',
                                ].join(' · '))),
                            if (!_own && reg.allowed.isNotEmpty && _may('records.registration_state'))
                              OutlinedButton.icon(
                                  onPressed: () => _registration(d, reg),
                                  icon:
                                      const Icon(Icons.edit_calendar_outlined),
                                  label: const Text(
                                      'Modifier l’état de l’inscription')),
                            ExpansionTile(
                                title: Text(
                                    'Cours inscrits (${d.courses.where((x) => x.registrationId == reg.id).length})'),
                                leading: const Icon(Icons.menu_book_outlined),
                                children: [
                                  for (final course in d.courses
                                      .where((x) => x.registrationId == reg.id))
                                    ListTile(
                                        title: Text(course.title),
                                        subtitle: Text(
                                            'Semestre ${course.semester} · ${admissionStatus(course.state)}'))
                                ]),
                          ]))),
            admissionSection(context, 'Historique'),
            for (final event in [...d.events, ...d.history])
              Card(
                  child: ListTile(
                      leading: const Icon(Icons.history),
                      title: Text(_studentEvent(event.kind)),
                      subtitle: Text(
                          '${event.at.split('T').first}${event.note == null ? '' : ' · ${event.note}'}'))),
          ]
        ]);
  }
}

String _studentEvent(String v) => switch (v) {
      'matriculated' => 'Première inscription',
      'listed' => 'Inscription depuis une liste',
      'academic_year_registered' => 'Réinscription',
      'year_advance' => 'Passage à l’année suivante',
      'year_advance_with_debts' => 'Passage avec dettes',
      'year_repeat' => 'Année reprise',
      'graduated' => 'Grade conféré',
      'cycle_started' => 'Nouveau cycle',
      'degree_withdrawn' => 'Grade retiré',
      'identity_corrected' || 'identity_correction' => 'Correction d’identité',
      'state_changed' => 'Changement d’état',
      'registration_state_changed' => 'État de l’inscription',
      _ => 'Événement administratif'
    };
