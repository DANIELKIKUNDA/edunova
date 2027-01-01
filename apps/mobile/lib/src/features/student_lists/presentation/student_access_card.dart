import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../admissions/domain/staff_admission_models.dart';
import '../../admissions/presentation/candidate_admissions_page.dart';
import '../domain/student_list.dart';
import 'student_list_providers.dart';

/// For one student who lost the slip, or arrived after the others.
class StudentAccessCard extends ConsumerStatefulWidget {
  const StudentAccessCard(
      {super.key, required this.institution, required this.dossier});
  final String institution;
  final StudentDossier dossier;
  @override
  ConsumerState<StudentAccessCard> createState() => _StudentAccessState();
}

class _StudentAccessState extends ConsumerState<StudentAccessCard> {
  String? _code, _error;
  bool _busy = false;

  Future<void> _ask() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    String? code, error;
    try {
      code = await ref
          .read(studentListCommandsProvider)
          .accessCode(widget.institution, widget.dossier.student.id);
    } catch (failure) {
      error = admissionError(failure);
    }
    if (!mounted) return;
    setState(() {
      _busy = false;
      _code = code ?? _code;
      _error = error;
    });
  }

  @override
  Widget build(BuildContext context) {
    final code = _code == null ? null : readableCode(_code!);
    return Card(
        child: Padding(
            padding: const EdgeInsets.all(16),
            child:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Compte pas encore activé',
                  style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 6),
              Text(code == null
                  ? 'Cet étudiant a besoin d’un code pour choisir son mot de passe. Un nouveau code remplace l’ancien.'
                  : 'Remettez ce code à l’étudiant. Il ne sera plus affiché ensuite.'),
              if (code != null) ...[
                const SizedBox(height: 10),
                SelectableText(code,
                    style: const TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 18,
                        letterSpacing: 1.2)),
              ],
              if (_error != null) ...[
                const SizedBox(height: 10),
                Text(_error!,
                    style:
                        TextStyle(color: Theme.of(context).colorScheme.error)),
              ],
              const SizedBox(height: 12),
              if (code == null)
                FilledButton.tonalIcon(
                    onPressed: _busy ? null : _ask,
                    icon: const Icon(Icons.key_outlined),
                    label: const Text('Créer un code d’accès'))
              else
                OutlinedButton.icon(
                    onPressed: () async {
                      await Clipboard.setData(ClipboardData(
                          text:
                              'Bonjour ${widget.dossier.student.fullName}. Dans EduNova, touchez « J’ai un code d’étudiant » et écrivez : $code. Ce code est personnel.'));
                      if (context.mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('Message copié.')));
                      }
                    },
                    icon: const Icon(Icons.copy_rounded),
                    label: const Text('Copier le message')),
            ])));
  }
}
