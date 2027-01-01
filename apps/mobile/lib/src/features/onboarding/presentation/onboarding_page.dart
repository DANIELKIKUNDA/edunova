import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:uuid/uuid.dart';

import '../../../core/di/providers.dart';
import '../../../core/theme/tokens.dart';
import '../../academic_profile/domain/academic_profile.dart';
import 'campus_launch_providers.dart';

class OnboardingPage extends ConsumerStatefulWidget {
  const OnboardingPage({super.key});

  @override
  ConsumerState<OnboardingPage> createState() => _OnboardingPageState();
}

class _OnboardingPageState extends ConsumerState<OnboardingPage> {
  final _formKey = GlobalKey<FormState>();
  final _faculty = TextEditingController();
  final _program = TextEditingController();
  final _level = TextEditingController();
  final _semester = TextEditingController();
  final _institution = TextEditingController();
  bool _saving = false;
  bool _openingCampus = false;
  String? _error;
  String? _existingProfileId;

  @override
  void initState() {
    super.initState();
    _loadExisting();
  }

  // Opening this screen again from "Moi" edits the current path instead of
  // creating a second profile.
  Future<void> _loadExisting() async {
    try {
      final existing = await ref.read(academicProfileRepositoryProvider).getActive();
      if (!mounted || existing == null) return;
      final untouched = [_faculty, _program, _level, _semester, _institution].every((c) => c.text.isEmpty);
      if (!untouched) return;
      setState(() {
        _existingProfileId = existing.id;
        _faculty.text = existing.faculty;
        _program.text = existing.program;
        _level.text = existing.level;
        _semester.text = existing.semester;
        _institution.text = existing.institution ?? '';
      });
    } catch (_) {
      // No readable profile yet: the form simply starts empty.
    }
  }

  @override
  void dispose() {
    _faculty.dispose();
    _program.dispose();
    _level.dispose();
    _semester.dispose();
    _institution.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 620),
            child: ListView(
              padding: const EdgeInsets.all(24),
              children: [
                const SizedBox(height: 16),
                Icon(Icons.auto_awesome_rounded, size: 56, color: Theme.of(context).colorScheme.primary),
                const SizedBox(height: 20),
                Text('Configure ton parcours', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.w900)),
                const SizedBox(height: 8),
                Text('EduNova utilisera ton parcours pour organiser tes cours et tes priorités. Ton université reste facultative.', textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyLarge),
                const SizedBox(height: 16),
                Card(
                  color: Theme.of(context).colorScheme.surfaceContainerLow,
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text('Espace universitaire', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
                        const SizedBox(height: 5),
                        const Text(
                          'Vous souhaitez rejoindre ou administrer un établissement ? '
                          'Aucun parcours personnel n’est obligatoire.',
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: _saving || _openingCampus ? null : _openCampus,
                          icon: const Icon(Icons.account_balance_outlined),
                          label: const Text('Accéder à mon université'),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: EduNovaSpace.lg),
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Form(
                      key: _formKey,
                      child: Column(
                        children: [
                          _field(_faculty, 'Faculté / domaine', Icons.account_balance_rounded),
                          const SizedBox(height: 12),
                          _field(_program, 'Filière / programme', Icons.hub_rounded),
                          const SizedBox(height: 12),
                          Row(children: [
                            Expanded(child: _field(_level, 'Niveau', Icons.stairs_rounded)),
                            const SizedBox(width: 12),
                            Expanded(child: _field(_semester, 'Semestre', Icons.calendar_view_month_rounded)),
                          ]),
                          const SizedBox(height: 12),
                          TextFormField(
                            controller: _institution,
                            decoration: const InputDecoration(prefixIcon: Icon(Icons.location_city_rounded), labelText: 'Université / établissement (facultatif)'),
                          ),
                          if (_error != null) Padding(
                            padding: const EdgeInsets.only(top: 12),
                            child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                          ),
                          const SizedBox(height: 20),
                          SizedBox(
                            width: double.infinity,
                            child: FilledButton.icon(
                              onPressed: _saving || _openingCampus ? null : _save,
                              icon: _saving ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.arrow_forward_rounded),
                              label: const Text('Continuer'),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _field(TextEditingController controller, String label, IconData icon) {
    return TextFormField(
      controller: controller,
      decoration: InputDecoration(prefixIcon: Icon(icon), labelText: label),
      validator: (value) => value == null || value.trim().isEmpty ? 'Champ requis' : null,
    );
  }

  Future<void> _openCampus() async {
    if (_openingCampus || _saving) return;
    setState(() => _openingCampus = true);
    final authenticated = await ref.read(campusLaunchPreferenceProvider).chooseCampus();
    if (!mounted) return;
    ref.invalidate(prefersCampusLaunchProvider);
    // No academic profile is saved. The regular protected route and Campus
    // server queries still enforce authentication and membership.
    context.go(authenticated ? '/campus' : '/login');
  }

  Future<void> _save() async {
    if (_saving || _openingCampus || !_formKey.currentState!.validate()) return;
    setState(() { _saving = true; _error = null; });
    final profile = AcademicProfile(
      id: _existingProfileId ?? const Uuid().v4(),
      faculty: _faculty.text.trim(),
      program: _program.text.trim(),
      level: _level.text.trim(),
      semester: _semester.text.trim(),
      institution: _institution.text.trim().isEmpty ? null : _institution.text.trim(),
      updatedAt: DateTime.now().toUtc(),
    );
    try {
      await ref.read(academicProfileRepositoryProvider).save(profile);
      if (!mounted) return;
      context.go('/home');
    } catch (_) {
      if (mounted) setState(() {
        _saving = false;
        _error = 'Impossible d’enregistrer le parcours. Réessayez.';
      });
    }
  }
}
