import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/format/readable_date.dart';
import '../../../core/di/providers.dart';
import '../../../core/security/local_account_access.dart';
import '../infrastructure/campus_setup_gateway.dart';
import 'campus_membership_actions.dart';
import '../domain/member_permissions.dart';

final campusSetupAccountAccessProvider = Provider<LocalAccountAccess>(
  (ref) => LocalAccountAccess(),
);

final campusSetupGatewayProvider = Provider<CampusSetupGateway>(
  (ref) => CampusSetupGateway(
    api: ref.watch(apiClientProvider),
    identity: ref.watch(identityRepositoryProvider),
  ),
);

/// Direct links never bypass the authenticated membership check. The server
/// enforces scope again on every request; this screen never writes to SQLite.
class CampusSetupPage extends ConsumerStatefulWidget {
  const CampusSetupPage({super.key, this.institutionId});
  final String? institutionId;

  @override
  ConsumerState<CampusSetupPage> createState() => _CampusSetupPageState();
}

typedef _Field = ({
  String key,
  String label,
  List<CampusRow>? options,
  bool optional,
  String? initial,
});

_Field _field(
  String key,
  String label, {
  List<CampusRow>? options,
  bool optional = false,
  String? initial,
}) =>
    (
      key: key,
      label: label,
      options: options,
      optional: optional,
      initial: initial,
    );

class _CampusSetupPageState extends ConsumerState<CampusSetupPage>
    with WidgetsBindingObserver {
  late final LocalAccountAccess _access;
  late final int _revision;
  int _scopeEpoch = 0;
  Route<dynamic>? _activeDialogRoute;
  String? _iid;
  String? _error;
  bool _busy = true;
  bool _authorized = false;
  CampusRow _membership = {};
  CampusRow _institution = {};
  List<CampusRow> _units = [],
      _periods = [],
      _cohorts = [],
      _curricula = [],
      _members = [];
  String _filter = '';
  CampusSetupGateway get _gateway => ref.read(campusSetupGatewayProvider);
  bool get _canCurriculum => _may('curricula.view',
      byRole: campusCurriculumRoles.contains(_membership['role']));
  bool _may(String permission, {bool byRole = true}) =>
      memberMay(_membership, permission, byRole: byRole);
  bool get _facultyOnly => _membership['role'] == 'faculty_admin';

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _iid = widget.institutionId;
    _access = ref.read(campusSetupAccountAccessProvider);
    _revision = _access.captureRevision();
    Future.microtask(_refresh);
  }

  @override
  void dispose() {
    _invalidateDialog();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didUpdateWidget(covariant CampusSetupPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.institutionId == oldWidget.institutionId) return;
    _scopeEpoch++;
    _invalidateDialog();
    _iid = widget.institutionId;
    _authorized = false;
    _busy = true;
    _filter = '';
    _members = [];
    _units = [];
    _periods = [];
    _cohorts = [];
    _curricula = [];
    _institution = {};
    _membership = {};
    Future.microtask(_refresh);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!mounted) return;
    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      // Ignore late replies after a background transition; the server may
      // already have committed a write, so reconcile rather than retry.
      _scopeEpoch++;
      _invalidateDialog();
      setState(() {
        _authorized = false;
        _busy = false;
        _members = [];
        _units = [];
        _periods = [];
        _cohorts = [];
        _curricula = [];
      });
    } else if (state == AppLifecycleState.resumed && !_busy) {
      _refresh();
    }
  }

  Future<T?> _showCampusDialog<T>({
    required WidgetBuilder builder,
    bool barrierDismissible = true,
  }) async {
    Route<dynamic>? route;
    final epoch = _scopeEpoch;
    try {
      return await showDialog<T>(
        context: context,
        barrierDismissible: barrierDismissible,
        builder: (context) {
          route = ModalRoute.of(context);
          _activeDialogRoute = route;
          if (!mounted || epoch != _scopeEpoch) {
            _invalidateDialog();
            return const SizedBox.shrink();
          }
          return builder(context);
        },
      );
    } finally {
      if (identical(_activeDialogRoute, route)) _activeDialogRoute = null;
    }
  }

  void _invalidateDialog() {
    final route = _activeDialogRoute;
    _activeDialogRoute = null;
    if (route == null) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final navigator = route.navigator;
      if (navigator != null && navigator.mounted && route.isActive) {
        navigator.removeRoute(route);
      }
    });
  }

  Future<void> _guard([int? epoch]) async {
    await _access.assertUnchanged(_revision, owned: true);
    if (!mounted || (epoch != null && epoch != _scopeEpoch)) {
      throw StateError('campus_scope_changed');
    }
  }

  String _safeError(Object error) {
    final status = error is DioException ? error.response?.statusCode : null;
    if (status == 401 || status == 403 || error is StateError) {
      return 'Accès refusé ou session modifiée. Retournez à votre espace Campus.';
    }
    if (status == 409) {
      return 'Ces données ont changé. Actualisez avant de recommencer.';
    }
    if (status == 422 || error is FormatException || error is ArgumentError) {
      return 'Données non acceptées. Vérifiez les champs, les doublons et les dates.';
    }
    return 'Opération non confirmée. Vérifiez votre connexion puis actualisez avant de réessayer.';
  }

  Future<void> _refresh() async {
    if (!mounted) return;
    final epoch = _scopeEpoch;
    setState(() {
      _busy = true;
      _error = null;
      _authorized = false;
      _members = [];
      _units = [];
      _periods = [];
      _cohorts = [];
      _curricula = [];
    });
    try {
      await _guard(epoch);
      final memberships = await _gateway.memberships();
      await _guard(epoch);
      if (_iid == null) {
        if (mounted && epoch == _scopeEpoch) {
          setState(() {
            _authorized = true;
            _busy = false;
          });
        }
        return;
      }
      final row = memberships
          .where(
            (r) =>
                r['institution'] is Map &&
                (r['institution'] as Map)['id'] == _iid,
          )
          .firstOrNull;
      if (row == null) throw StateError('membership_required');
      final institution = CampusRow.from(row['institution'] as Map);
      final membership = CampusRow.from(row['membership'] as Map);
      if (institution['state'] != 'active' ||
          membership['state'] != 'active' ||
          !campusMayOrganize(membership)) {
        throw StateError('structure_role_required');
      }
      final iid = _iid!;
      final directory = await _gateway.members(iid);
      await _guard(epoch);
      final all = await Future.wait([
        _gateway.units(iid),
        _gateway.periods(iid),
        _gateway.cohorts(iid),
        if (memberMay(membership, 'curricula.view',
            byRole: campusCurriculumRoles.contains(membership['role'])))
          _gateway.curricula(iid),
      ]);
      await _guard(epoch);
      if (!mounted || epoch != _scopeEpoch) return;
      setState(() {
        _membership = membership;
        _members = directory;
        _institution = institution;
        _units = campusSetupScopedUnits(all[0], membership);
        _periods = all[1].where((r) => r['active'] == true).toList();
        final scopedIds = _units.map((r) => r['id']).toSet();
        _cohorts = all[2]
            .where(
              (r) =>
                  r['active'] == true &&
                  scopedIds.contains(r['program_unit_id']),
            )
            .toList();
        _curricula = all.length > 3 ? all[3] : [];
        _authorized = true;
        _busy = false;
      });
    } catch (e) {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _busy = false;
          _error = _safeError(e);
        });
      }
    }
  }

  Future<bool> _mutate(Future<void> Function() operation) async {
    if (_busy || !_authorized) return false;
    final epoch = _scopeEpoch;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await _guard(epoch);
      await operation();
      await _guard(epoch);
      if (!mounted || epoch != _scopeEpoch) return false;
      await _refresh();
      if (mounted && epoch == _scopeEpoch && _error == null) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Configuration enregistrée.')),
        );
      }
      // The server confirmed the write. A failed refresh is not permission
      // to repeat the command: the screen still requires a fresh read.
      return true;
    } catch (e) {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _busy = false;
          _authorized = false;
          _error = _safeError(e);
          _members = [];
          _units = [];
          _periods = [];
          _cohorts = [];
          _curricula = [];
        });
      }
      return false;
    }
  }

  Future<void> _form(
    String title,
    List<_Field> fields,
    Future<void> Function(CampusRow) submit,
  ) async {
    if (_busy || !_authorized) return;
    final epoch = _scopeEpoch;
    await _showCampusDialog<void>(
      barrierDismissible: false,
      builder: (_) => _SetupForm(
        title: title,
        fields: fields,
        submit: (data) async {
          if (!mounted ||
              epoch != _scopeEpoch ||
              _access.captureRevision() != _revision) {
            return _FormResult.contextChanged;
          }
          final saved = await _mutate(() => submit(data));
          if (!mounted ||
              epoch != _scopeEpoch ||
              _access.captureRevision() != _revision ||
              (_error?.startsWith('Accès refusé') ?? false)) {
            return _FormResult.contextChanged;
          }
          return saved ? _FormResult.saved : _FormResult.unconfirmed;
        },
      ),
    );
  }

  List<CampusRow> get _programs =>
      _units.where((r) => r['kind'] == 'program').toList();
  List<CampusRow> get _years =>
      _periods.where((r) => r['kind'] == 'academic_year').toList();
  List<CampusRow> get _programParents => _units
      .where((r) => const {'department', 'faculty', 'section'}.contains(r['kind']))
      .toList();
  List<CampusRow> get _campuses =>
      _units.where((r) => r['kind'] == 'campus').toList();
  List<CampusRow> get _facultyParents => _units
      .where((r) => r['kind'] == 'campus' || r['kind'] == 'section')
      .toList();
  List<CampusRow> get _departmentParents => _units
      .where((r) => r['kind'] == 'faculty' || r['kind'] == 'section')
      .toList();

  Future<void> _createInstitution() => _form(
        'Créer un établissement',
        [
          _field('name', 'Nom officiel'),
          _field('slug', 'Identifiant court (ex. institut-demo)'),
          _field('city', 'Ville', optional: true),
        ],
        (data) async {
          final result = await _gateway.createInstitution({
            ...data,
            'country_code': 'CD',
          });
          _iid = result['id'] as String;
        },
      );

  Future<void> _createUnit(
    String kind,
    String label,
    List<CampusRow> parents, {
    bool rootAllowed = false,
  }) =>
      _form(
        'Ajouter $label',
        [
          _field('name', 'Nom'),
          _field('code', 'Code court'),
          if (parents.isNotEmpty || !rootAllowed)
            _field(
              'parent_id',
              'Rattaché à',
              options: parents,
              optional: rootAllowed,
            ),
        ],
        (data) async {
          await _gateway.createUnit(_iid!, {...data, 'kind': kind});
        },
      );

  Future<void> _createYear() =>
      _createPeriod('academic_year', 'une année académique', []);
  Future<void> _createPeriod(
    String kind,
    String label,
    List<CampusRow> parents,
  ) =>
      _form(
        'Ajouter $label',
        [
          if (kind != 'academic_year')
            _field('parent_id', 'Période parente', options: parents),
          _field(
            'name',
            kind == 'academic_year'
                ? 'Année (ex. 2026-2027)'
                : 'Nom de la période',
          ),
          _field('starts_on', 'Début (AAAA-MM-JJ)'),
          _field('ends_on', 'Fin (AAAA-MM-JJ)'),
        ],
        (data) async {
          final start = DateTime.tryParse(data['starts_on'] as String);
          final end = DateTime.tryParse(data['ends_on'] as String);
          if (start == null || end == null || !end.isAfter(start)) {
            throw const FormatException('dates');
          }
          await _gateway.createPeriod(_iid!, {...data, 'kind': kind});
        },
      );

  Future<void> _createCohort() => _form(
        'Ajouter une promotion',
        [
          _field('program_unit_id', 'Programme', options: _programs),
          _field('academic_period_id', 'Année académique', options: _periods),
          _field('name', 'Nom de la promotion'),
          _field('level', 'Niveau (ex. BAC1)'),
        ],
        (data) async {
          await _gateway.createCohort(_iid!, data);
        },
      );

  List<CampusRow> get _semesters =>
      _periods.where((r) => r['kind'] == 'semester').toList();

  Future<void> _rename(
    CampusRow row,
    Future<CampusRow> Function(String, CampusRow) submit,
  ) =>
      _form(
        'Modifier le nom',
        [_field('name', 'Nom', initial: row['name'] as String?)],
        (data) async {
          await submit(row['id'] as String, {
            ...data,
            'expected_version': row['row_version'],
          });
        },
      );

  Future<void> _editInstitution() {
    final institution = CampusRow.from(_institution);
    return _form(
      'Modifier l’établissement',
      [
        _field('name', 'Nom officiel', initial: institution['name'] as String?),
        _field(
          'legal_name',
          'Raison sociale',
          optional: true,
          initial: institution['legal_name'] as String?,
        ),
        _field(
          'city',
          'Ville',
          optional: true,
          initial: institution['city'] as String?,
        ),
      ],
      (data) async {
        await _gateway.updateInstitution(_iid!, {
          ...data,
          'expected_version': institution['row_version'],
        });
      },
    );
  }

  List<CampusRow> get _assignable => [
        for (final role in campusOfferedRoles(_membership))
          {'id': role, 'name': campusRoleLabel(role)},
      ];

  bool _canManage(CampusRow member) =>
      campusMayManageMember(_membership, member);

  Future<void> _inviteMember() => _form(
        'Inviter un membre',
        [
          _field('account_id', 'Identifiant du compte EduNova'),
          _field('role', 'Rôle', options: _assignable),
          _field(
            'unit_id',
            'Périmètre académique',
            options: _units,
            optional: !_facultyOnly,
          ),
        ],
        (data) async {
          await _gateway.inviteMember(_iid!, data);
        },
      );

  Future<void> _changeRole(CampusRow member) => _form(
        'Modifier le rôle',
        [
          _field(
            'role',
            'Rôle',
            options: _assignable
                .where(
                  (r) =>
                      r['id'] != 'faculty_admin' || member['unit_id'] != null,
                )
                .toList(),
          ),
        ],
        (data) async {
          await _gateway
              .changeMemberRole(_iid!, member['account_id'] as String, {
            ...data,
            'expected_version': member['row_version'],
          });
        },
      );

  Future<void> _changeState(CampusRow member, String state) async {
    final epoch = _scopeEpoch;
    final label = switch (state) {
      'active' => 'Réactiver',
      'suspended' => 'Suspendre',
      _ => 'Révoquer',
    };
    final confirmed = await _showCampusDialog<bool>(
      builder: (context) => AlertDialog(
        title: Text('$label cet accès ?'),
        content: const Text(
          'Cette opération modifie uniquement l’accès à cet établissement, pas le compte personnel.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(label),
          ),
        ],
      ),
    );
    if (confirmed == true && mounted && epoch == _scopeEpoch) {
      await _mutate(() async {
        await _gateway.changeMemberState(
          _iid!,
          member['account_id'] as String,
          {'state': state, 'expected_version': member['row_version']},
        );
      });
    }
  }

  Future<void> _clone(CampusRow curriculum) => _form(
        'Nouvelle version du programme',
        [
          _field('effective_academic_year_id', 'Année académique',
              options: _years),
          _field(
            'title',
            'Intitulé',
            optional: true,
            initial: curriculum['title'] as String?,
          ),
        ],
        (data) async {
          await _gateway.cloneCurriculum(
              _iid!, curriculum['id'] as String, data);
        },
      );

  Future<void> _retire(CampusRow curriculum) async {
    final epoch = _scopeEpoch;
    final confirmed = await _showCampusDialog<bool>(
      builder: (context) => AlertDialog(
        title: const Text('Archiver cette version publiée ?'),
        content: const Text(
          'Cette version reste dans l’historique. Elle ne pourra plus être affectée à une nouvelle promotion.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Archiver'),
          ),
        ],
      ),
    );
    if (confirmed == true && mounted && epoch == _scopeEpoch) {
      await _mutate(() async {
        await _gateway.retireCurriculum(
          _iid!,
          curriculum['id'] as String,
          curriculum['row_version'] as int,
        );
      });
    }
  }

  Future<void> _createCurriculum() => _form(
        'Créer un programme de cours',
        [
          _field('program_unit_id', 'Programme', options: _programs),
          _field('effective_academic_year_id', 'Année académique',
              options: _years),
          _field('code', 'Code du programme de cours'),
          _field('title', 'Intitulé'),
          _field('version', 'Numéro de version (ex. 1)'),
        ],
        (data) async {
          data['version'] = int.parse(data['version'] as String);
          await _gateway.createCurriculum(_iid!, data);
        },
      );

  Future<void> _createSubject(CampusRow curriculum) => _form(
        'Ajouter une matière',
        [
          _field('title', 'Intitulé de la matière'),
          _field('code', 'Code matière'),
          _field('ue_code', 'Code unité d’enseignement'),
          _field('semester', 'Numéro du semestre'),
          _field('credits', 'Crédits', optional: true),
          _field('total_hours', 'Volume horaire', optional: true),
          _field('level', 'Niveau (ex. BAC1)', optional: true),
        ],
        (data) async {
          data['semester'] = int.parse(data['semester'] as String);
          if (data.containsKey('credits')) {
            data['credits'] = double.parse(data['credits'] as String);
          }
          if (data.containsKey('total_hours')) {
            data['total_hours'] = int.parse(data['total_hours'] as String);
          }
          await _gateway.createSubject(_iid!, curriculum['id'] as String, data);
        },
      );

  Future<void> _editSubject(CampusRow curriculum, CampusRow subject) => _form(
        'Modifier la matière',
        [
          _field(
            'title',
            'Intitulé de la matière',
            initial: subject['title']?.toString(),
          ),
          _field('code', 'Code matière', initial: subject['code']?.toString()),
          _field(
            'ue_code',
            'Code unité d’enseignement',
            initial: subject['ue_code']?.toString(),
          ),
          _field(
            'semester',
            'Numéro du semestre',
            initial: subject['semester']?.toString(),
          ),
          _field(
            'credits',
            'Crédits',
            optional: true,
            initial: subject['credits']?.toString(),
          ),
          _field(
            'total_hours',
            'Volume horaire',
            optional: true,
            initial: subject['total_hours']?.toString(),
          ),
          _field(
            'level',
            'Niveau (ex. BAC1)',
            optional: true,
            initial: subject['level']?.toString(),
          ),
          _field(
            'cycle',
            'Cycle',
            optional: true,
            initial: subject['cycle']?.toString(),
          ),
        ],
        (data) async {
          await _gateway.reviseSubject(
            _iid!,
            curriculum['id'] as String,
            subject['id'] as String,
            {
              ...data,
              'semester': int.parse(data['semester'] as String),
              'credits': data.containsKey('credits')
                  ? double.parse(data['credits'] as String)
                  : null,
              'total_hours': data.containsKey('total_hours')
                  ? int.parse(data['total_hours'] as String)
                  : null,
              'expected_version': curriculum['row_version'],
            },
          );
        },
      );

  Future<void> _removeDraftItem(
    CampusRow curriculum,
    CampusRow row, {
    required bool prerequisite,
  }) async {
    final epoch = _scopeEpoch;
    final confirmed = await _showCampusDialog<bool>(
      builder: (context) => AlertDialog(
        title: Text(
          prerequisite
              ? 'Retirer ce prérequis ?'
              : 'Retirer cette matière du brouillon ?',
        ),
        content: Text(
          prerequisite
              ? 'Cette relation ne fera plus partie du brouillon.'
              : 'Retirez d’abord les prérequis qui concernent cette matière. Les versions déjà publiées ne sont pas modifiées.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Retirer'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted || epoch != _scopeEpoch) return;
    await _mutate(() async {
      final cid = curriculum['id'] as String;
      final version = curriculum['row_version'] as int;
      if (prerequisite) {
        await _gateway.removePrerequisite(
          _iid!,
          cid,
          row['course_id'] as String,
          row['required_course_id'] as String,
          version,
        );
      } else {
        await _gateway.removeSubject(_iid!, cid, row['id'] as String, version);
      }
    });
  }

  Future<void> _showSubjects(CampusRow curriculum) async {
    final epoch = _scopeEpoch;
    if (_busy || !_authorized) return;
    setState(() {
      _busy = true;
    });
    ({String kind, CampusRow row})? choice;
    CampusRow? latest;
    try {
      await _guard(epoch);
      final detail = await _gateway.curriculum(
        _iid!,
        curriculum['id'] as String,
      );
      await _guard(epoch);
      if (!mounted || epoch != _scopeEpoch) return;
      latest = CampusRow.from(detail['curriculum'] as Map);
      final rows = (detail['courses'] as List)
          .map((r) => CampusRow.from(r as Map))
          .toList();
      final prerequisites = detail['prerequisites'] is List
          ? (detail['prerequisites'] as List)
              .map((r) => CampusRow.from(r as Map))
              .toList()
          : <CampusRow>[];
      final titles = {for (final row in rows) row['id']: row['title']};
      final draft = latest['state'] == 'draft';
      choice = await _showCampusDialog<({String kind, CampusRow row})>(
        builder: (context) => AlertDialog(
          title: const Text('Matières du programme'),
          content: SizedBox(
            width: 400,
            child: rows.isEmpty
                ? const Text('Aucune matière pour le moment.')
                : ListView(
                    shrinkWrap: true,
                    children: [
                      for (final row in rows)
                        ListTile(
                          title: Text('${row['title']}'),
                          subtitle: Text(
                            '${row['code']} · Semestre ${row['semester']}',
                          ),
                          trailing: draft
                              ? PopupMenuButton<String>(
                                  tooltip: 'Gérer la matière ${row['code']}',
                                  onSelected: (kind) => Navigator.pop(context, (
                                    kind: kind,
                                    row: row,
                                  )),
                                  itemBuilder: (_) => const [
                                    PopupMenuItem(
                                      value: 'edit',
                                      child: Text('Modifier la matière'),
                                    ),
                                    PopupMenuItem(
                                      value: 'remove',
                                      child: Text('Retirer du brouillon'),
                                    ),
                                  ],
                                )
                              : null,
                        ),
                      if (prerequisites.isNotEmpty) const Text('Prérequis'),
                      for (final link in prerequisites)
                        ListTile(
                          leading: const Icon(Icons.link),
                          title: Text(
                            '${titles[link['course_id']] ?? '—'} nécessite ${titles[link['required_course_id']] ?? '—'}',
                          ),
                          subtitle: Text('${link['minimum_status']}'),
                          trailing: draft
                              ? IconButton(
                                  tooltip: 'Retirer le prérequis',
                                  onPressed: () => Navigator.pop(context, (
                                    kind: 'unlink',
                                    row: link,
                                  )),
                                  icon: const Icon(Icons.link_off_outlined),
                                )
                              : null,
                        ),
                    ],
                  ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Fermer'),
            ),
          ],
        ),
      );
    } catch (e) {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _error = _safeError(e);
        });
      }
    } finally {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _busy = false;
        });
      }
    }
    if (!mounted || epoch != _scopeEpoch || choice == null || latest == null) {
      return;
    }
    if (choice.kind == 'edit') {
      await _editSubject(latest, choice.row);
    } else {
      await _removeDraftItem(
        latest,
        choice.row,
        prerequisite: choice.kind == 'unlink',
      );
    }
  }

  Future<void> _addPrerequisite(CampusRow curriculum) async {
    final epoch = _scopeEpoch;
    if (_busy || !_authorized) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    List<CampusRow> courses;
    try {
      await _guard(epoch);
      final detail = await _gateway.curriculum(
        _iid!,
        curriculum['id'] as String,
      );
      await _guard(epoch);
      courses = (detail['courses'] as List)
          .map((row) => CampusRow.from(row as Map))
          .toList();
    } catch (e) {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _busy = false;
          _authorized = false;
          _error = _safeError(e);
        });
      }
      return;
    }
    if (!mounted || epoch != _scopeEpoch) return;
    setState(() {
      _busy = false;
    });
    if (courses.length < 2) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Ajoutez au moins deux matières.')),
      );
      return;
    }
    await _form(
      'Ajouter un prérequis',
      [
        _field('course_id', 'Matière à suivre', options: courses),
        _field('required_course_id', 'Matière préalable', options: courses),
        _field(
          'minimum_status',
          'Statut minimum',
          options: [
            {'id': 'passed', 'name': 'Réussi'},
            {'id': 'validated', 'name': 'Validé'},
            {'id': 'completed', 'name': 'Terminé'},
          ],
        ),
      ],
      (data) async {
        if (data['course_id'] == data['required_course_id']) {
          throw const FormatException('prerequisite');
        }
        await _gateway.addPrerequisite(_iid!, curriculum['id'] as String, data);
      },
    );
  }

  Future<void> _publish(CampusRow curriculum) async {
    final epoch = _scopeEpoch;
    if (_busy || !_authorized) return;
    setState(() {
      _busy = true;
    });
    try {
      await _guard(epoch);
      final cid = curriculum['id'] as String;
      final report = await _gateway.validateCurriculum(_iid!, cid);
      await _guard(epoch);
      if (!mounted || epoch != _scopeEpoch) return;
      if (report['publishable'] != true) {
        setState(() {
          _error =
              'Publication refusée : ${report['blocking_count']} problème(s) bloquant(s). Vérifiez les matières.';
        });
        return;
      }
      final confirmed = await _showCampusDialog<bool>(
        builder: (context) => AlertDialog(
          title: const Text('Publier le programme de cours ?'),
          content: Text(
            '${report['course_count']} matière(s). Vérifiez le programme officiel. Après publication, cette version ne peut plus être modifiée directement.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Annuler'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: const Text('Publier'),
            ),
          ],
        ),
      );
      if (confirmed != true || !mounted || epoch != _scopeEpoch) return;
      setState(() {
        _busy = false;
      });
      await _mutate(() async {
        await _gateway.publishCurriculum(
          _iid!,
          cid,
          curriculum['row_version'] as int,
        );
      });
    } catch (e) {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _authorized = false;
          _error = _safeError(e);
        });
      }
    } finally {
      if (mounted && epoch == _scopeEpoch) {
        setState(() {
          _busy = false;
        });
      }
    }
  }

  List<CampusRow> _compatible(CampusRow curriculum) =>
      campusSetupCompatibleCohorts(curriculum, _cohorts, _periods);

  Future<void> _bind(CampusRow curriculum) => _form(
        'Associer une promotion',
        [
          _field(
            'cohort_id',
            'Promotion compatible',
            options: _compatible(curriculum),
          ),
        ],
        (data) async {
          await _gateway.bindCohort(
            _iid!,
            curriculum['id'] as String,
            data['cohort_id'] as String,
          );
        },
      );

  bool _matches(CampusRow row) =>
      _filter.isEmpty ||
      [
        row['name'],
        row['title'],
        row['code'],
        row['level'],
        row['account_id'],
      ].any(
        (value) => (value ?? '').toString().toLowerCase().contains(_filter),
      );
  String _entityName(Object? id, List<CampusRow> rows) =>
      (rows.where((r) => r['id'] == id).firstOrNull?['name'] ?? '—').toString();

  IconData _entityIcon(CampusRow row) => switch (row['kind']) {
        'campus' => Icons.location_city_outlined,
        'section' => Icons.wb_twilight_outlined,
        'faculty' => Icons.account_balance_outlined,
        'department' => Icons.apartment_outlined,
        'program' => Icons.school_outlined,
        'academic_year' => Icons.calendar_month_outlined,
        'semester' || 'term' => Icons.date_range_outlined,
        _ => Icons.groups_outlined,
      };

  String _rowDetails(CampusRow row) {
    final parts = <String>[
      if (row['code'] != null) '${row['code']}',
      if (row['level'] != null) '${row['level']}',
      if (row['starts_on'] != null) 'du ${readableDay(row['starts_on'])} au ${readableDay(row['ends_on'])}',
      if (row['parent_id'] != null)
        _entityName(
          row['parent_id'],
          row['starts_on'] != null ? _periods : _units,
        ),
      if (row['program_unit_id'] != null)
        _entityName(row['program_unit_id'], _units),
      if (row['academic_period_id'] != null)
        _entityName(row['academic_period_id'], _periods),
    ];
    return parts.join(' · ');
  }

  Widget _section(
    String title,
    String description,
    List<Widget> actions,
    List<CampusRow> rows, {
    required IconData icon,
    void Function(CampusRow)? rename,
  }) =>
      Card(
        margin: const EdgeInsets.only(bottom: 12),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(icon, color: Theme.of(context).colorScheme.primary),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      title,
                      style: Theme.of(context).textTheme.titleLarge,
                    ),
                  ),
                ],
              ),
              Text(description),
              const SizedBox(height: 8),
              if (actions.isNotEmpty)
                Wrap(spacing: 8, runSpacing: 8, children: actions),
              if (!rows.any(_matches))
                Text(rows.isEmpty
                    ? 'Aucun élément configuré.'
                    : 'Aucun résultat.'),
              for (final item in campusSetupHierarchy(rows)
                  .where((entry) => _matches(entry.row)))
                ListTile(
                  contentPadding: EdgeInsetsDirectional.only(
                    start: item.depth.clamp(0, 3).toDouble() * 16,
                  ),
                  leading: Icon(_entityIcon(item.row)),
                  title: Text(
                      (item.row['name'] ?? item.row['title'] ?? '').toString()),
                  subtitle: Text(_rowDetails(item.row)),
                  trailing: rename == null
                      ? null
                      : IconButton(
                          tooltip: 'Modifier le nom : ${item.row['name']}',
                          onPressed: _busy ? null : () => rename(item.row),
                          icon: const Icon(Icons.edit_outlined),
                        ),
                ),
            ],
          ),
        ),
      );

  static const _needs = {
    'Campus': 'structure.units',
    'Section': 'structure.units',
    'Faculté': 'structure.units',
    'Département': 'structure.units',
    'Programme': 'structure.units',
    'Année académique': 'structure.years',
    'Semestre': 'structure.years',
    'Trimestre': 'structure.years',
    'Promotion': 'structure.cohorts',
    'Programme de cours': 'curricula.create',
    'Inviter un membre': 'members.invite',
  };

  Widget _action(String text, VoidCallback? action) =>
      _needs[text] != null && !_may(_needs[text]!)
          ? const SizedBox.shrink()
          : OutlinedButton.icon(
        onPressed: _busy ? null : action,
        icon: const Icon(Icons.add),
        label: Text(text),
      );

  @override
  Widget build(BuildContext context) {
    if (_access.captureRevision() != _revision) {
      return Scaffold(
        appBar: AppBar(title: const Text('Configuration Campus')),
        body: const Center(
          child: Text('Session modifiée. Retournez à votre espace Campus.'),
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: const Text('Configuration Campus'),
        actions: [
          IconButton(
            tooltip: 'Actualiser',
            onPressed: _busy ? null : _refresh,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1160),
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (_busy) const LinearProgressIndicator(),
              if (_error != null)
                Card(
                  child: ListTile(
                    title: Text(_error!),
                    trailing: IconButton(
                      tooltip: 'Actualiser',
                      onPressed: _busy ? null : _refresh,
                      icon: const Icon(Icons.refresh),
                    ),
                  ),
                ),
              if (_authorized && _iid == null) ...[
                const Text(
                  'Nouveau Campus',
                  style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                ),
                const Text(
                  'Créez un établissement distinct seulement si vous êtes chargé de sa configuration. Vous en deviendrez le propriétaire.',
                ),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: _busy ? null : _createInstitution,
                  child: const Text('Créer un établissement'),
                ),
              ],
              if (_authorized && _iid != null) ...[
                Text(
                  (_institution['name'] ?? '').toString(),
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const Text(
                  'Configurez les éléments dans l’ordre. Les modifications nécessitent une connexion.',
                ),
                const SizedBox(height: 12),
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.cloud_outlined),
                    title: const Text('Gestion connectée'),
                    subtitle: const Text(
                      'Les accès, modifications et validations sont contrôlés par le serveur. Aucun changement n’est mis en file hors connexion.',
                    ),
                    trailing:
                        !_facultyOnly &&
                                _may('structure.identity') &&
                                _institution['row_version'] is int
                            ? IconButton(
                                tooltip: 'Modifier l’établissement',
                                onPressed: _busy ? null : _editInstitution,
                                icon: const Icon(Icons.edit_outlined),
                              )
                            : null,
                  ),
                ),
                const SizedBox(height: 8),
                TextField(
                  decoration: const InputDecoration(
                    labelText: 'Rechercher dans l’organisation',
                    prefixIcon: Icon(Icons.search),
                  ),
                  onChanged: (value) =>
                      setState(() => _filter = value.trim().toLowerCase()),
                ),
                const SizedBox(height: 8),
                _section(
                  '1. Structure académique',
                  'Sections, facultés, départements et programmes.',
                  [
                    if (!_facultyOnly)
                      _action(
                        'Campus',
                        () => _createUnit(
                          'campus',
                          'un campus',
                          [],
                          rootAllowed: true,
                        ),
                      ),
                    if (!_facultyOnly)
                      _action(
                        'Section',
                        () => _createUnit(
                          'section',
                          'une section (ex. section du soir)',
                          _campuses,
                          rootAllowed: true,
                        ),
                      ),
                    _action(
                      'Faculté',
                      !_facultyOnly || _facultyParents.isNotEmpty
                          ? () => _createUnit(
                                'faculty',
                                'une faculté',
                                _facultyParents,
                                rootAllowed: !_facultyOnly,
                              )
                          : null,
                    ),
                    _action(
                      'Département',
                      _departmentParents.isEmpty
                          ? null
                          : () => _createUnit(
                                'department',
                                'un département',
                                _departmentParents,
                              ),
                    ),
                    _action(
                      'Programme',
                      _programParents.isNotEmpty || !_facultyOnly
                          ? () => _createUnit(
                                'program',
                                'un programme',
                                _programParents,
                                rootAllowed: !_facultyOnly,
                              )
                          : null,
                    ),
                  ],
                  _units,
                  icon: Icons.account_tree_outlined,
                  rename: (row) => _rename(
                    row,
                    (id, data) => _gateway.renameUnit(_iid!, id, data),
                  ),
                ),
                _section(
                  '2. Années académiques',
                  'Définissez les dates officielles.',
                  [
                    if (!_facultyOnly) ...[
                      _action('Année académique', _createYear),
                      _action(
                        'Semestre',
                        _years.isEmpty
                            ? null
                            : () => _createPeriod(
                                'semester', 'un semestre', _years),
                      ),
                      _action(
                        'Trimestre',
                        _years.isEmpty
                            ? null
                            : () => _createPeriod('term', 'un trimestre', [
                                  ..._years,
                                  ..._semesters,
                                ]),
                      ),
                    ],
                  ],
                  _periods,
                  icon: Icons.calendar_month_outlined,
                  rename: _facultyOnly
                      ? null
                      : (row) => _rename(
                            row,
                            (id, data) =>
                                _gateway.renamePeriod(_iid!, id, data),
                          ),
                ),
                _section(
                  '3. Promotions',
                  'Associez un programme à une période académique.',
                  [
                    _action(
                      'Promotion',
                      _programs.isEmpty || _years.isEmpty
                          ? null
                          : _createCohort,
                    ),
                  ],
                  _cohorts,
                  icon: Icons.groups_outlined,
                  rename: (row) => _rename(
                    row,
                    (id, data) => _gateway.renameCohort(_iid!, id, data),
                  ),
                ),
                if (_canCurriculum)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Icon(
                                Icons.menu_book_outlined,
                                color: Theme.of(context).colorScheme.primary,
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Text(
                                  '4. Programmes de cours et matières',
                                  style: Theme.of(context).textTheme.titleLarge,
                                ),
                              ),
                            ],
                          ),
                          const Text(
                            'Préparez les matières en brouillon, validez le programme, puis associez une promotion. Aucun support privé n’est importé ici.',
                          ),
                          _action(
                            'Programme de cours',
                            _programs.isEmpty || _years.isEmpty
                                ? null
                                : _createCurriculum,
                          ),
                          for (final curriculum in _curricula.where(_matches))
                            Card(
                              child: Padding(
                                padding: const EdgeInsets.all(12),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      '${curriculum['title']} · v${curriculum['version']}',
                                      style: Theme.of(context)
                                          .textTheme
                                          .titleMedium,
                                    ),
                                    Text(
                                      curriculum['state'] == 'published'
                                          ? 'Publié'
                                          : curriculum['state'] == 'draft'
                                              ? 'Brouillon'
                                              : 'Archivé',
                                    ),
                                    Wrap(
                                      spacing: 8,
                                      children: [
                                        TextButton(
                                          onPressed: _busy
                                              ? null
                                              : () => _showSubjects(curriculum),
                                          child: const Text('Voir matières'),
                                        ),
                                        if (curriculum['state'] == 'draft') ...[
                                          TextButton(
                                            onPressed: _busy
                                                ? null
                                                : () =>
                                                    _createSubject(curriculum),
                                            child: const Text(
                                              'Ajouter une matière',
                                            ),
                                          ),
                                          TextButton(
                                            onPressed: _busy
                                                ? null
                                                : () => _addPrerequisite(
                                                    curriculum),
                                            child: const Text(
                                              'Ajouter un prérequis',
                                            ),
                                          ),
                                          TextButton(
                                            onPressed: _busy
                                                ? null
                                                : () => _publish(curriculum),
                                            child: const Text(
                                                'Valider et publier'),
                                          ),
                                        ],
                                        if (curriculum['state'] ==
                                            'published') ...[
                                          TextButton(
                                            onPressed: _busy ||
                                                    _compatible(curriculum)
                                                        .isEmpty
                                                ? null
                                                : () => _bind(curriculum),
                                            child: const Text(
                                              'Associer une promotion',
                                            ),
                                          ),
                                          TextButton(
                                            onPressed: _busy
                                                ? null
                                                : () => _retire(curriculum),
                                            child: const Text('Archiver'),
                                          ),
                                        ],
                                        if (curriculum['state'] != 'draft')
                                          TextButton(
                                            onPressed: _busy || _years.isEmpty
                                                ? null
                                                : () => _clone(curriculum),
                                            child:
                                                const Text('Nouvelle version'),
                                          ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(
                              Icons.manage_accounts_outlined,
                              color: Theme.of(context).colorScheme.primary,
                            ),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                '5. Membres et accès',
                                style: Theme.of(context).textTheme.titleLarge,
                              ),
                            ),
                          ],
                        ),
                        const Text(
                            'Rôles et invitations dans cet établissement.'),
                        _action('Inviter un membre', _inviteMember),
                        for (final member in _members.where(_matches))
                          ListTile(
                            leading: const Icon(Icons.person_outline),
                            title: Text('${member['name'] ?? member['account_id']}'),
                            subtitle: Text(
                              '${campusRoleLabel('${member['role']}')} · ${member['account_id']}\n${campusStateLabel(member['state'], 'active')} · ${_entityName(member['unit_id'], _units)}',
                            ),
                            trailing: _canManage(member) &&
                                    member['state'] != 'revoked'
                                ? PopupMenuButton<String>(
                                    tooltip:
                                        'Gérer le membre ${member['account_id']}',
                                    enabled: !_busy,
                                    onSelected: (value) {
                                      if (value == 'role') {
                                        _changeRole(member);
                                      } else {
                                        _changeState(member, value);
                                      }
                                    },
                                    itemBuilder: (_) => [
                                      if (_may('members.role'))
                                        const PopupMenuItem(
                                        value: 'role',
                                        child: Text('Modifier le rôle'),
                                      ),
                                      if (member['state'] == 'active' &&
                                          _may('members.state'))
                                        const PopupMenuItem(
                                          value: 'suspended',
                                          child: Text('Suspendre'),
                                        ),
                                      if (member['state'] == 'suspended' &&
                                          _may('members.state'))
                                        const PopupMenuItem(
                                          value: 'active',
                                          child: Text('Réactiver'),
                                        ),
                                      if (_may('members.state'))
                                        const PopupMenuItem(
                                        value: 'revoked',
                                        child: Text('Révoquer'),
                                      ),
                                    ],
                                  )
                                : null,
                          ),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

enum _FormResult { saved, unconfirmed, contextChanged }

class _SetupForm extends StatefulWidget {
  const _SetupForm({
    required this.title,
    required this.fields,
    required this.submit,
  });
  final String title;
  final List<_Field> fields;
  final Future<_FormResult> Function(CampusRow) submit;
  @override
  State<_SetupForm> createState() => _SetupFormState();
}

class _SetupFormState extends State<_SetupForm> with WidgetsBindingObserver {
  final _key = GlobalKey<FormState>();
  final CampusRow _data = {};
  String? _formError;
  bool _submitting = false;
  bool _unconfirmed = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if ((state == AppLifecycleState.paused ||
            state == AppLifecycleState.hidden) &&
        mounted &&
        ModalRoute.of(context)?.isCurrent == true) {
      // No account identifiers or form drafts are retained when backgrounded.
      Navigator.pop(context);
    }
  }

  DateTime? _date(String value) {
    if (!RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(value)) return null;
    final parsed = DateTime.tryParse(value);
    if (parsed == null || parsed.toIso8601String().substring(0, 10) != value) {
      return null;
    }
    return parsed;
  }

  String? _validateText(_Field field, String? raw) {
    final value = (raw ?? '').trim();
    if (value.isEmpty) return field.optional ? null : 'Champ obligatoire';
    if (field.key == 'account_id' &&
        !RegExp(r'^[a-zA-Z0-9_-]{1,64}$').hasMatch(value)) {
      return 'Identifiant valide requis';
    }
    if (field.key == 'starts_on' || field.key == 'ends_on') {
      return _date(value) == null
          ? 'Date valide au format AAAA-MM-JJ requise'
          : null;
    }
    if (const {'semester', 'version', 'total_hours'}.contains(field.key)) {
      final number = int.tryParse(value);
      if (number == null ||
          number < (field.key == 'total_hours' ? 0 : 1) ||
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
        content: SizedBox(
          width: 400,
          child: SingleChildScrollView(
            child: Form(
              key: _key,
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (final field in widget.fields)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: field.options == null
                          ? TextFormField(
                              enabled: !_submitting,
                              initialValue: field.initial,
                              decoration:
                                  InputDecoration(labelText: field.label),
                              validator: (value) => _validateText(field, value),
                              onSaved: (value) {
                                if ((value ?? '').trim().isNotEmpty ||
                                    (field.initial != null &&
                                        const {
                                          'city',
                                          'legal_name',
                                        }.contains(field.key))) {
                                  _data[field.key] = field.key == 'credits'
                                      ? value!.trim().replaceAll(',', '.')
                                      : value!.trim();
                                }
                              },
                            )
                          : DropdownButtonFormField<String>(
                              isExpanded: true,
                              decoration:
                                  InputDecoration(labelText: field.label),
                              items: [
                                if (field.optional)
                                  const DropdownMenuItem(
                                    value: '',
                                    child: Text('Aucun'),
                                  ),
                                for (final row in field.options!)
                                  DropdownMenuItem(
                                    value: row['id'] as String,
                                    child: Text(
                                      (row['name'] ?? row['title'] ?? '')
                                          .toString(),
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                              ],
                              onChanged: _submitting ? null : (_) {},
                              validator: (value) => !field.optional &&
                                      (value == null || value.isEmpty)
                                  ? 'Choix obligatoire'
                                  : null,
                              onSaved: (value) {
                                if (value != null && value.isNotEmpty) {
                                  _data[field.key] = value;
                                }
                              },
                            ),
                    ),
                  if (_formError != null)
                    Text(
                      _formError!,
                      style:
                          TextStyle(color: Theme.of(context).colorScheme.error),
                    ),
                ],
              ),
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: _submitting ? null : () => Navigator.pop(context),
            child: Text(_unconfirmed ? 'Fermer la saisie' : 'Annuler'),
          ),
          FilledButton(
            onPressed: _submitting || _unconfirmed
                ? null
                : () async {
                    if (_key.currentState?.validate() != true) return;
                    _data.clear();
                    _key.currentState!.save();
                    if (_data.containsKey('starts_on') &&
                        _data.containsKey('ends_on') &&
                        !_date(_data['ends_on'] as String)!
                            .isAfter(_date(_data['starts_on'] as String)!)) {
                      setState(() {
                        _formError = 'La fin doit suivre la date de début.';
                      });
                      return;
                    }
                    setState(() {
                      _submitting = true;
                      _formError = null;
                    });
                    final outcome = await widget.submit(CampusRow.from(_data));
                    if (!context.mounted) return;
                    if (outcome == _FormResult.saved ||
                        outcome == _FormResult.contextChanged) {
                      Navigator.pop(context);
                    } else {
                      setState(() {
                        _submitting = false;
                        _unconfirmed = true;
                        _formError =
                            'Enregistrement non confirmé. Votre saisie reste disponible dans cette fenêtre. '
                            'Copiez les valeurs nécessaires avant de fermer, puis actualisez et vérifiez le résultat '
                            'sur le serveur avant de recommencer. Aucun envoi automatique.';
                      });
                    }
                  },
            child: Text(_submitting ? 'Enregistrement…' : 'Enregistrer'),
          ),
        ],
      );
}
