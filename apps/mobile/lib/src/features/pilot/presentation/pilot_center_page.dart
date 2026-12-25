import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/di/providers.dart';

class ServerCheck {
  const ServerCheck({required this.address, required this.reachable, required this.latency, this.detail});
  final String address;
  final bool reachable;
  final Duration latency;
  final String? detail;
}

/// Real check of the EduNova server from this device: the address the build
/// talks to, whether it answers and how fast.
final serverCheckProvider = FutureProvider.autoDispose<ServerCheck>((ref) async {
  final dio = ref.watch(apiClientProvider).dio;
  final watch = Stopwatch()..start();
  try {
    final response = await dio.get<Object?>('/health');
    watch.stop();
    final ok = (response.statusCode ?? 0) >= 200 && (response.statusCode ?? 0) < 300;
    return ServerCheck(address: dio.options.baseUrl, reachable: ok, latency: watch.elapsed, detail: ok ? null : 'Code ${response.statusCode}');
  } catch (error) {
    watch.stop();
    return ServerCheck(address: dio.options.baseUrl, reachable: false, latency: watch.elapsed, detail: error.runtimeType.toString());
  }
});

/// Help and diagnostics for the pilot: what a student can check, or copy and
/// send to the EduNova team, when something does not work on their phone.
class PilotCenterPage extends ConsumerWidget {
  const PilotCenterPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final server = ref.watch(serverCheckProvider);
    final session = ref.watch(authSessionProvider);
    final sync = ref.watch(cloudSyncStateProvider);
    final documents = ref.watch(personalDocumentsProvider);

    final serverLine = server.when(
      loading: () => 'Test en cours…',
      error: (_, __) => 'Test impossible',
      data: (s) => s.reachable ? 'Joignable · ${s.latency.inMilliseconds} ms' : 'Injoignable${s.detail == null ? '' : ' (${s.detail})'}',
    );
    final address = server.valueOrNull?.address ?? ref.read(apiClientProvider).dio.options.baseUrl;
    final sessionValue = session.valueOrNull;
    final accountLine = session.isLoading ? 'Lecture…' : (sessionValue == null ? 'Non connecté' : 'Connecté · ${sessionValue.displayName}');
    final syncState = sync.valueOrNull;
    final lastSync = syncState?.lastSyncAt;
    final syncLine = syncState == null
        ? 'Jamais synchronisé sur cet appareil'
        : (syncState.lastError != null
            ? 'Dernière erreur : ${syncState.lastError}'
            : (lastSync == null ? 'Appareil enregistré, pas encore synchronisé' : 'Dernière synchronisation le ${_date(lastSync)}'));
    final documentsLine = documents.when(
      loading: () => 'Lecture…',
      error: (_, __) => 'Lecture impossible',
      data: (items) => '${items.length} document(s) privé(s) sur cet appareil',
    );

    final report = [
      'Rapport EduNova',
      'Date : ${_date(DateTime.now())}',
      'Serveur : $address · $serverLine',
      'Compte : ${sessionValue == null ? 'non connecté' : 'connecté'}',
      'Synchronisation : $syncLine',
      'Documents : $documentsLine',
    ].join('\n');

    return Scaffold(
      appBar: AppBar(title: const Text('Aide et diagnostic')),
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(18), children: [
          Text('Préparation du pilote', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w900)),
          const SizedBox(height: 6),
          const Text('Ces vérifications portent sur ce téléphone. Si quelque chose ne marche pas, copie le rapport et envoie-le à ton contact EduNova.'),
          const SizedBox(height: 14),
          _Row(
            icon: server.valueOrNull?.reachable == true ? Icons.cloud_done_outlined : Icons.cloud_off_outlined,
            title: 'Serveur EduNova',
            value: serverLine,
            detail: address,
            ok: server.valueOrNull?.reachable,
          ),
          _Row(icon: Icons.person_outline_rounded, title: 'Compte', value: accountLine, ok: sessionValue != null),
          _Row(icon: Icons.cloud_sync_outlined, title: 'Synchronisation', value: syncLine, ok: syncState == null ? null : syncState.lastError == null),
          _Row(icon: Icons.folder_outlined, title: 'Données locales', value: documentsLine),
          const SizedBox(height: 12),
          Wrap(spacing: 10, runSpacing: 10, children: [
            FilledButton.tonalIcon(
              onPressed: () {
                ref.invalidate(serverCheckProvider);
                ref.invalidate(authSessionProvider);
              },
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('Tester à nouveau'),
            ),
            OutlinedButton.icon(
              onPressed: () async {
                await Clipboard.setData(ClipboardData(text: report));
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Rapport copié. Tu peux le coller dans un message.')));
                }
              },
              icon: const Icon(Icons.copy_rounded),
              label: const Text('Copier le rapport'),
            ),
          ]),
          const SizedBox(height: 28),
          const Center(child: Text('From Volcano Tech', style: TextStyle(fontSize: 11))),
        ]),
      ),
    );
  }

  static String _date(DateTime d) {
    final local = d.toLocal();
    String two(int v) => v.toString().padLeft(2, '0');
    return '${two(local.day)}/${two(local.month)}/${local.year} ${two(local.hour)}:${two(local.minute)}';
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.icon, required this.title, required this.value, this.detail, this.ok});
  final IconData icon;
  final String title;
  final String value;
  final String? detail;
  final bool? ok;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      child: ListTile(
        leading: Icon(icon),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w800)),
        subtitle: Text(detail == null ? value : '$value\n$detail'),
        isThreeLine: detail != null,
        trailing: ok == null
            ? null
            : Icon(ok! ? Icons.check_circle_rounded : Icons.warning_amber_rounded, color: ok! ? scheme.primary : scheme.error),
      ),
    );
  }
}
