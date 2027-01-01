import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../shared/files/export_file.dart';
import '../../admissions/presentation/admission_providers.dart';
import '../application/graduation_ports.dart';
import '../domain/graduation.dart';
import '../infrastructure/api_graduation.dart';

final _api = Provider<ApiGraduation>(
    (ref) => ApiGraduation(ref.watch(admissionTransportProvider)));
final graduationQueriesProvider =
    Provider<GraduationQueries>((ref) => ref.watch(_api));
final graduationCommandsProvider =
    Provider<GraduationCommands>((ref) => ref.watch(_api));

/// At the top of the student's own file, once a degree is in the register.
class MyDegrees extends ConsumerStatefulWidget {
  const MyDegrees({super.key, required this.institution});
  final String institution;
  @override
  ConsumerState<MyDegrees> createState() => _MyDegreesState();
}

class _MyDegreesState extends ConsumerState<MyDegrees> {
  List<Degree> _degrees = const [];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final found =
          await ref.read(graduationQueriesProvider).mine(widget.institution);
      if (mounted) setState(() => _degrees = found);
    } catch (_) {
      // The file itself stays readable; refreshing it asks again.
    }
  }

  Future<void> _download(Degree degree) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      await exportFile(
          'diplome.pdf',
          await ref
              .read(graduationQueriesProvider)
              .diploma(widget.institution, degree.diploma!));
    } catch (_) {
      messenger.showSnackBar(const SnackBar(
          content: Text('Diplôme indisponible pour le moment. Réessayez.')));
    }
  }

  @override
  Widget build(BuildContext context) => Column(children: [
        for (final d in _degrees)
          Card(
              color: Theme.of(context).colorScheme.primaryContainer,
              child: Padding(
                  padding: const EdgeInsets.all(8),
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        ListTile(
                            leading: const Icon(Icons.workspace_premium_outlined),
                            title: Text(d.title),
                            subtitle: Text([
                              if (d.honour != null) 'Mention ${d.honour}',
                              'Conféré le ${dayText(d.on)}',
                              'Registre nº ${d.number}',
                            ].join('\n'))),
                        Padding(
                            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                            child: d.diploma == null
                                ? const Text(
                                    'Votre diplôme n’est pas encore prêt. Renseignez-vous à l’apparitorat.')
                                : FilledButton.tonalIcon(
                                    onPressed: () => _download(d),
                                    icon: const Icon(Icons.download_outlined),
                                    label: const Text('Ma copie du diplôme'))),
                      ]))),
      ]);
}
