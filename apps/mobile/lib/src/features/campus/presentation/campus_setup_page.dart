import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';
import '../../../core/security/local_account_access.dart';
import '../infrastructure/campus_setup_gateway.dart';

final campusSetupAccountAccessProvider = Provider<LocalAccountAccess>((ref) => LocalAccountAccess());

final campusSetupGatewayProvider = Provider<CampusSetupGateway>((ref) =>
    CampusSetupGateway(api: ref.watch(apiClientProvider), identity: ref.watch(identityRepositoryProvider)));

/// Direct links never bypass the authenticated membership check. The server
/// enforces scope again on every request; this screen never writes to SQLite.
class CampusSetupPage extends ConsumerStatefulWidget {
  const CampusSetupPage({super.key, this.institutionId});
  final String? institutionId;

  @override
  ConsumerState<CampusSetupPage> createState() => _CampusSetupPageState();
}

typedef _Field = ({String key, String label, List<CampusRow>? options, bool optional});

_Field _field(String key, String label, {List<CampusRow>? options, bool optional = false}) =>
    (key: key, label: label, options: options, optional: optional);

class _CampusSetupPageState extends ConsumerState<CampusSetupPage> {
  late final LocalAccountAccess _access;
  late final int _revision;
  String? _iid;
  String? _error;
  bool _busy = true;
  bool _authorized = false;
  CampusRow _membership = {};
  CampusRow _institution = {};
  List<CampusRow> _units = [], _periods = [], _cohorts = [], _curricula = [];
  CampusSetupGateway get _gateway => ref.read(campusSetupGatewayProvider);
  bool get _canCurriculum => campusCurriculumRoles.contains(_membership['role']);
  bool get _facultyOnly => _membership['role'] == 'faculty_admin';

  @override
  void initState() {
    super.initState();
    _iid = widget.institutionId;
    _access = ref.read(campusSetupAccountAccessProvider);
    _revision = _access.captureRevision();
    Future.microtask(_refresh);
  }

  Future<void> _guard() => _access.assertUnchanged(_revision, owned: true);

  String _safeError(Object error) {
    final status = error is DioException ? error.response?.statusCode : null;
    if (status == 401 || status == 403 || error is StateError) {
      return 'Accès refusé ou session modifiée. Retournez à votre espace Campus.';
    }
    if (status == 409 || status == 422 || error is FormatException || error is ArgumentError) {
      return 'Données non acceptées. Vérifiez les champs, les doublons et les dates.';
    }
    return 'Opération non confirmée. Vérifiez votre connexion puis actualisez avant de réessayer.';
  }

  Future<void> _refresh() async {
    if (!mounted) return;
    setState(() { _busy = true; _error = null; _authorized = false; });
    try {
      await _guard();
      final memberships = await _gateway.memberships();
      await _guard();
      if (_iid == null) {
        if (mounted) setState(() { _authorized = true; _busy = false; });
        return;
      }
      final row = memberships.where((r) => r['institution'] is Map &&
          (r['institution'] as Map)['id'] == _iid).firstOrNull;
      if (row == null) throw StateError('membership_required');
      final institution = CampusRow.from(row['institution'] as Map);
      final membership = CampusRow.from(row['membership'] as Map);
      if (institution['state'] != 'active' || membership['state'] != 'active' ||
          !campusStructureRoles.contains(membership['role'])) {
        throw StateError('structure_role_required');
      }
      final iid = _iid!;
      final all = await Future.wait([
        _gateway.units(iid), _gateway.periods(iid), _gateway.cohorts(iid),
        if (campusCurriculumRoles.contains(membership['role'])) _gateway.curricula(iid),
      ]);
      await _guard();
      if (!mounted) return;
      setState(() {
        _membership = membership;
        _institution = institution;
        _units = campusSetupScopedUnits(all[0], membership);
        _periods = all[1].where((r) => r['active'] == true).toList();
        final scopedIds = _units.map((r) => r['id']).toSet();
        _cohorts = all[2].where((r) => r['active'] == true &&
          scopedIds.contains(r['program_unit_id'])).toList();
        _curricula = all.length > 3 ? all[3] : [];
        _authorized = true;
        _busy = false;
      });
    } catch (e) {
      if (mounted) setState(() { _busy = false; _error = _safeError(e); });
    }
  }

  Future<void> _mutate(Future<void> Function() operation) async {
    if (_busy || !_authorized) return;
    setState(() { _busy = true; _error = null; });
    try {
      await _guard();
      await operation();
      await _guard();
      if (!mounted) return;
      await _refresh();
      if (mounted && _error == null) {
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Configuration enregistrée.')));
      }
    } catch (e) {
      // A timeout can hide a committed write: force fresh state before retry.
      if (mounted) setState(() { _busy = false; _authorized = false; _error = _safeError(e); });
    }
  }

  Future<void> _form(String title, List<_Field> fields,
      Future<void> Function(CampusRow) submit) async {
    if (_busy || !_authorized) return;
    final data = await showDialog<CampusRow>(context: context,
      builder: (_) => _SetupForm(title: title, fields: fields));
    if (data == null || !mounted) return;
    await _mutate(() => submit(data));
  }

  List<CampusRow> get _programs => _units.where((r) => r['kind'] == 'program').toList();
  List<CampusRow> get _years => _periods.where((r) => r['kind'] == 'academic_year').toList();
  List<CampusRow> get _programParents => _units.where((r) => r['kind'] == 'department' || r['kind'] == 'faculty').toList();
  List<CampusRow> get _campuses => _units.where((r) => r['kind'] == 'campus').toList();
  List<CampusRow> get _faculties => _units.where((r) => r['kind'] == 'faculty').toList();

  Future<void> _createInstitution() => _form('Créer un établissement', [
    _field('name', 'Nom officiel'), _field('slug', 'Identifiant court (ex. institut-demo)'),
    _field('city', 'Ville', optional: true),
  ], (data) async {
    final result = await _gateway.createInstitution({...data, 'country_code': 'CD'});
    _iid = result['id'] as String;
  });

  Future<void> _createUnit(String kind, String label, List<CampusRow> parents,
      {bool rootAllowed = false}) => _form('Ajouter $label', [
    _field('name', 'Nom'), _field('code', 'Code court'),
    if (parents.isNotEmpty || !rootAllowed)
      _field('parent_id', 'Rattaché à', options: parents, optional: rootAllowed),
  ], (data) async {
    await _gateway.createUnit(_iid!, {...data, 'kind': kind});
  });

  Future<void> _createYear() => _form('Ajouter une année académique', [
    _field('name', 'Année (ex. 2026-2027)'),
    _field('starts_on', 'Début (AAAA-MM-JJ)'), _field('ends_on', 'Fin (AAAA-MM-JJ)'),
  ], (data) async {
    final start = DateTime.tryParse(data['starts_on'] as String);
    final end = DateTime.tryParse(data['ends_on'] as String);
    if (start == null || end == null || !end.isAfter(start)) throw const FormatException('dates');
    await _gateway.createPeriod(_iid!, {...data, 'kind': 'academic_year'});
  });

  Future<void> _createCohort() => _form('Ajouter une promotion', [
    _field('program_unit_id', 'Programme', options: _programs),
    _field('academic_period_id', 'Année académique', options: _years),
    _field('name', 'Nom de la promotion'), _field('level', 'Niveau (ex. BAC1)'),
  ], (data) async { await _gateway.createCohort(_iid!, data); });

  Future<void> _createCurriculum() => _form('Créer un programme de cours', [
    _field('program_unit_id', 'Programme', options: _programs),
    _field('effective_academic_year_id', 'Année académique', options: _years),
    _field('code', 'Code du programme de cours'), _field('title', 'Intitulé'),
    _field('version', 'Numéro de version (ex. 1)'),
  ], (data) async {
    data['version'] = int.parse(data['version'] as String);
    await _gateway.createCurriculum(_iid!, data);
  });

  Future<void> _createSubject(CampusRow curriculum) => _form('Ajouter une matière', [
    _field('title', 'Intitulé de la matière'), _field('code', 'Code matière'),
    _field('ue_code', 'Code unité d’enseignement'), _field('semester', 'Numéro du semestre'),
    _field('credits', 'Crédits', optional: true), _field('total_hours', 'Volume horaire', optional: true),
    _field('level', 'Niveau (ex. BAC1)', optional: true),
  ], (data) async {
    data['semester'] = int.parse(data['semester'] as String);
    if (data.containsKey('credits')) data['credits'] = double.parse(data['credits'] as String);
    if (data.containsKey('total_hours')) data['total_hours'] = int.parse(data['total_hours'] as String);
    await _gateway.createSubject(_iid!, curriculum['id'] as String, data);
  });

  Future<void> _showSubjects(CampusRow curriculum) async {
    if (_busy || !_authorized) return;
    setState(() { _busy = true; });
    try {
      await _guard();
      final detail = await _gateway.curriculum(_iid!, curriculum['id'] as String);
      await _guard();
      if (!mounted) return;
      final rows = detail['courses'] as List;
      await showDialog<void>(context: context, builder: (context) => AlertDialog(
        title: const Text('Matières du programme'),
        content: SizedBox(width: 400, child: rows.isEmpty
          ? const Text('Aucune matière pour le moment.')
          : ListView.builder(shrinkWrap: true, itemCount: rows.length, itemBuilder: (_, index) {
              final row = rows[index] as Map;
              return ListTile(title: Text('${row['title']}'), subtitle: Text('${row['code']} · Semestre ${row['semester']}'));
            })),
        actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer'))],
      ));
    } catch (e) {
      if (mounted) setState(() { _error = _safeError(e); });
    } finally {
      if (mounted) setState(() { _busy = false; });
    }
  }

  Future<void> _publish(CampusRow curriculum) async {
    if (_busy || !_authorized) return;
    setState(() { _busy = true; });
    try {
      await _guard();
      final cid = curriculum['id'] as String;
      final report = await _gateway.validateCurriculum(_iid!, cid);
      await _guard();
      if (!mounted) return;
      if (report['publishable'] != true) {
        setState(() { _error = 'Publication refusée : ${report['blocking_count']} problème(s) bloquant(s). Vérifiez les matières.'; });
        return;
      }
      final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
        title: const Text('Publier le programme de cours ?'),
        content: Text('${report['course_count']} matière(s). Vérifiez le programme officiel. Après publication, cette version ne peut plus être modifiée directement.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Publier')),
        ],
      ));
      if (confirmed != true || !mounted) return;
      setState(() { _busy = false; });
      await _mutate(() async {
        await _gateway.publishCurriculum(_iid!, cid, curriculum['row_version'] as int);
      });
    } catch (e) {
      if (mounted) setState(() { _authorized = false; _error = _safeError(e); });
    } finally {
      if (mounted) setState(() { _busy = false; });
    }
  }

  List<CampusRow> _compatible(CampusRow curriculum) =>
      campusSetupCompatibleCohorts(curriculum, _cohorts, _periods);

  Future<void> _bind(CampusRow curriculum) => _form('Associer une promotion', [
    _field('cohort_id', 'Promotion compatible', options: _compatible(curriculum)),
  ], (data) async {
    await _gateway.bindCohort(_iid!, curriculum['id'] as String, data['cohort_id'] as String);
  });

  Widget _section(String title, String description, List<Widget> actions, List<CampusRow> rows) =>
      Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
        crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: Theme.of(context).textTheme.titleLarge),
          Text(description),
          const SizedBox(height: 8),
          if (actions.isNotEmpty) Wrap(spacing: 8, runSpacing: 8, children: actions),
          if (rows.isEmpty) const Text('Aucun élément configuré.'),
          for (final row in rows) ListTile(dense: true, contentPadding: EdgeInsets.zero,
            title: Text((row['name'] ?? row['title'] ?? '').toString()),
            subtitle: Text((row['code'] ?? row['level'] ?? row['starts_on'] ?? '').toString())),
        ],
      )));

  Widget _action(String text, VoidCallback? action) => OutlinedButton.icon(
    onPressed: _busy ? null : action, icon: const Icon(Icons.add), label: Text(text));

  @override
  Widget build(BuildContext context) {
    return Scaffold(appBar: AppBar(title: const Text('Configuration Campus'), actions: [
      IconButton(tooltip: 'Actualiser', onPressed: _busy ? null : _refresh, icon: const Icon(Icons.refresh)),
    ]), body: ListView(padding: const EdgeInsets.all(16), children: [
      if (_busy) const LinearProgressIndicator(),
      if (_error != null) Card(child: ListTile(title: Text(_error!), trailing: IconButton(
        tooltip: 'Actualiser', onPressed: _busy ? null : _refresh, icon: const Icon(Icons.refresh)))),
      if (_authorized && _iid == null) ...[
        const Text('Nouveau Campus', style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold)),
        const Text('Créez un établissement distinct seulement si vous êtes chargé de sa configuration. Vous en deviendrez le propriétaire.'),
        const SizedBox(height: 12),
        FilledButton(onPressed: _busy ? null : _createInstitution, child: const Text('Créer un établissement')),
      ],
      if (_authorized && _iid != null) ...[
        Text((_institution['name'] ?? '').toString(), style: Theme.of(context).textTheme.headlineSmall),
        const Text('Configurez les éléments dans l’ordre. Les modifications nécessitent une connexion.'),
        _section('1. Structure académique', 'Facultés, départements et programmes.', [
          if (!_facultyOnly) _action('Campus', () => _createUnit('campus', 'un campus', [], rootAllowed: true)),
          _action('Faculté', !_facultyOnly || _campuses.isNotEmpty ?
            () => _createUnit('faculty', 'une faculté', _campuses, rootAllowed: !_facultyOnly) : null),
          _action('Département', _faculties.isEmpty ? null : () => _createUnit('department', 'un département', _faculties)),
          _action('Programme', _programParents.isNotEmpty || !_facultyOnly ?
            () => _createUnit('program', 'un programme', _programParents, rootAllowed: !_facultyOnly) : null),
        ], _units),
        _section('2. Années académiques', 'Définissez les dates officielles.', [
          if (!_facultyOnly) _action('Année académique', _createYear),
        ], _years),
        _section('3. Promotions', 'Associez un programme à une année.', [
          _action('Promotion', _programs.isEmpty || _years.isEmpty ? null : _createCohort),
        ], _cohorts),
        if (_canCurriculum) Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
          crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('4. Programmes de cours et matières', style: Theme.of(context).textTheme.titleLarge),
            const Text('Préparez les matières en brouillon, validez le programme, puis associez une promotion. Aucun support privé n’est importé ici.'),
            _action('Programme de cours', _programs.isEmpty || _years.isEmpty ? null : _createCurriculum),
            for (final curriculum in _curricula) Card(child: Padding(padding: const EdgeInsets.all(12), child: Column(
              crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text('${curriculum['title']} · v${curriculum['version']}', style: Theme.of(context).textTheme.titleMedium),
                Text(curriculum['state'] == 'published' ? 'Publié' : curriculum['state'] == 'draft' ? 'Brouillon' : 'Archivé'),
                Wrap(spacing: 8, children: [
                  TextButton(onPressed: _busy ? null : () => _showSubjects(curriculum), child: const Text('Voir matières')),
                  if (curriculum['state'] == 'draft') ...[
                    TextButton(onPressed: _busy ? null : () => _createSubject(curriculum), child: const Text('Ajouter une matière')),
                    TextButton(onPressed: _busy ? null : () => _publish(curriculum), child: const Text('Valider et publier')),
                  ],
                  if (curriculum['state'] == 'published') TextButton(
                    onPressed: _busy || _compatible(curriculum).isEmpty ? null : () => _bind(curriculum),
                    child: const Text('Associer une promotion')),
                ]),
              ],
            ))),
          ],
        ))),
      ],
    ]));
  }
}

class _SetupForm extends StatefulWidget {
  const _SetupForm({required this.title, required this.fields});
  final String title;
  final List<_Field> fields;
  @override
  State<_SetupForm> createState() => _SetupFormState();
}

class _SetupFormState extends State<_SetupForm> {
  final _key = GlobalKey<FormState>();
  final CampusRow _data = {};
  String? _formError;

  DateTime? _date(String value) {
    if (!RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(value)) return null;
    final parsed = DateTime.tryParse(value);
    if (parsed == null || parsed.toIso8601String().substring(0, 10) != value) return null;
    return parsed;
  }

  String? _validateText(_Field field, String? raw) {
    final value = (raw ?? '').trim();
    if (value.isEmpty) return field.optional ? null : 'Champ obligatoire';
    if (field.key == 'starts_on' || field.key == 'ends_on') {
      return _date(value) == null ? 'Date valide au format AAAA-MM-JJ requise' : null;
    }
    if (const {'semester', 'version', 'total_hours'}.contains(field.key)) {
      final number = int.tryParse(value);
      if (number == null || number < (field.key == 'total_hours' ? 0 : 1) ||
          (field.key == 'semester' && number > 100) ||
          (field.key == 'total_hours' && number > 2147483647)) {
        return 'Nombre entier valide requis';
      }
    }
    if (field.key == 'credits') {
      final number = double.tryParse(value.replaceAll(',', '.'));
      if (number == null || !number.isFinite || number < 0) {
        return 'Crédits positifs ou nuls requis';
      }
    }
    return null;
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.title),
    content: SizedBox(width: 400, child: SingleChildScrollView(child: Form(key: _key,
      child: Column(mainAxisSize: MainAxisSize.min, children: [
        for (final field in widget.fields)
          Padding(padding: const EdgeInsets.only(bottom: 12), child: field.options == null
            ? TextFormField(decoration: InputDecoration(labelText: field.label),
              validator: (value) => _validateText(field, value),
              onSaved: (value) {
                if ((value ?? '').trim().isNotEmpty) {
                  _data[field.key] = field.key == 'credits'
                    ? value!.trim().replaceAll(',', '.') : value!.trim();
                }
              })
            : DropdownButtonFormField<String>(isExpanded: true,
              decoration: InputDecoration(labelText: field.label),
              items: [
                if (field.optional) const DropdownMenuItem(value: '', child: Text('Aucun')),
                for (final row in field.options!) DropdownMenuItem(value: row['id'] as String,
                  child: Text((row['name'] ?? row['title'] ?? '').toString(), overflow: TextOverflow.ellipsis)),
              ],
              onChanged: (_) {},
              validator: (value) => !field.optional && (value == null || value.isEmpty) ? 'Choix obligatoire' : null,
              onSaved: (value) { if (value != null && value.isNotEmpty) _data[field.key] = value; })),
        if (_formError != null) Text(_formError!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
      ]),
    ))),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
      FilledButton(onPressed: () {
        if (_key.currentState?.validate() != true) return;
        _data.clear();
        _key.currentState!.save();
        if (_data.containsKey('starts_on') && _data.containsKey('ends_on') &&
            !_date(_data['ends_on'] as String)!.isAfter(_date(_data['starts_on'] as String)!)) {
          setState(() { _formError = 'La fin doit suivre la date de début.'; });
          return;
        }
        Navigator.pop(context, _data);
      }, child: const Text('Enregistrer')),
    ],
  );
}
