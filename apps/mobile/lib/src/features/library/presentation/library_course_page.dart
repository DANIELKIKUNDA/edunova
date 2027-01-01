import 'package:flutter/material.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/di/providers.dart';
import '../../../core/security/local_account_access.dart';
import '../../delivery/presentation/offline_resource_tile.dart';
import '../domain/library.dart';

class LibraryCoursePage extends ConsumerStatefulWidget {
  const LibraryCoursePage({super.key, required this.courseId, required this.title});
  final String courseId;
  final String title;

  @override
  ConsumerState<LibraryCoursePage> createState() => _LibraryCoursePageState();
}

class _LibraryCoursePageState extends ConsumerState<LibraryCoursePage> {
  bool loading = true;
  bool downloading = false;
  String? error;
  bool cachedManifest = false;
  bool accessRevoked = false;
  String? versionId;
  LibraryVersionView? version;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    if (mounted) setState(() { loading = true; error = null; });
    final access = LocalAccountAccess();
    final revision = access.captureRevision();
    final local = ref.read(libraryLocalRepositoryProvider);
    try {
      await access.assertUnchanged(revision, owned: true);
      final manifest = await ref.read(libraryRemoteGatewayProvider).loadManifest(widget.courseId);
      await access.assertUnchanged(revision, owned: true);
      await local.saveManifest(manifest);
      if (!mounted) return;
      setState(() {
        accessRevoked = false;
        cachedManifest = false;
        versionId = manifest.version.id;
        version = manifest.version;
        loading = false;
      });
    } catch (e) {
      final withdrawn = e is DioException && libraryAccessWithdrawn(e.response?.statusCode, e.response?.data);
      LibraryVersionView? cached;
      try {
        await access.assertUnchanged(revision, owned: true);
        if (withdrawn) {
          await local.withdrawCachedManifest(widget.courseId);
        } else if (!accessRevoked && e is DioException &&
            (e.response == null || (e.response?.statusCode ?? 0) >= 500)) {
          cached = await local.loadCachedVersion(widget.courseId);
        }
      } catch (_) { /* No cross-account reads or writes. */ }
      if (!mounted) return;
      setState(() {
        accessRevoked = accessRevoked || withdrawn;
        versionId = cached?.id;
        version = cached;
        cachedManifest = cached != null;
        error = cached != null ? 'Version enregistrée sur cet appareil. Mise à jour indisponible.' : 'Les ressources ne sont pas accessibles actuellement.';
        loading = false;
      });
    }
  }

  Future<void> _downloadCourse() async {
    if (downloading || loading || versionId == null) return;
    setState(() => downloading = true);
    try {
      final count = await ref.read(queueCourseOfflineProvider).call(widget.courseId, immediate: 2);
      if (!mounted) return;
      var studyStatus = 'Aucun contenu pédagogique publié.';
      try {
        if (await ref.read(studyPackSyncProvider(widget.courseId).future)) {
          studyStatus = 'Résumés, fiches et quiz enregistrés.';
        }
      } catch (_) {
        studyStatus = 'Mise à jour pédagogique impossible ; contenu déjà enregistré conservé.';
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('${count == 0 ? 'Aucune ressource ajoutée' : '$count ressource(s) mises en file'} · $studyStatus')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Téléchargement impossible. Vérifie ta connexion.')));
    } finally {
      if (mounted) setState(() => downloading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(networkAvailableProvider, (previous, next) {
      if (!loading && !downloading && previous?.valueOrNull == false && next.valueOrNull == true) _load();
    });
    final resources = versionId == null ? null : ref.watch(libraryResourcesProvider(versionId!));
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(18, 10, 18, 120),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(widget.title, style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w900)),
                  const SizedBox(height: 8),
                  Text(
                    version == null
                        ? 'Cours EduNova versionné · ressources protégées · manifeste vérifié'
                        : 'Version ${version!.label}${version!.academicYear == null ? '' : ' · ${version!.academicYear}'}',
                  ),
                  if (version != null && version!.changelog.trim().isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(version!.changelog, style: Theme.of(context).textTheme.bodySmall),
                  ],
                  const SizedBox(height: 14),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      FilledButton.icon(
                        onPressed: accessRevoked ? null : () => context.push('/study/${widget.courseId}?title=${Uri.encodeComponent(widget.title)}'),
                        icon: const Icon(Icons.school_rounded),
                        label: const Text('Étudier ce cours'),
                      ),
                      FilledButton.tonalIcon(
                        onPressed: loading || downloading || versionId == null || cachedManifest ? null : _downloadCourse,
                        icon: downloading ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.download_for_offline_rounded),
                        label: Text(downloading ? 'Téléchargement en cours…' : 'Télécharger le cours'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
          Text('Ressources', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w900)),
          const SizedBox(height: 8),
          if (loading) const LinearProgressIndicator(),
          if (error != null) Card(child: ListTile(leading: const Icon(Icons.error_outline), title: Text(cachedManifest ? 'Mode hors connexion' : 'Chargement du cours impossible'), subtitle: Text(error!), trailing: TextButton(onPressed: loading ? null : _load, child: const Text('Réessayer')))),
          if (resources != null)
            resources.when(
              loading: () => const LinearProgressIndicator(),
              error: (e, _) => const Text('Les ressources ne sont pas disponibles sur cet appareil.'),
              data: (items) => Column(
                children: items
                    .map(
                      (resource) => Card(
                        child: ListTile(
                          leading: Icon(resource.access == 'locked' ? Icons.lock_rounded : Icons.description_outlined),
                          title: Text(resource.title),
                          subtitle: Text('${resource.kind}${resource.offlineAllowed ? ' · hors ligne autorisé' : ''}'),
                          trailing: OfflineResourceTile(courseId: widget.courseId, resource: resource),
                        ),
                      ),
                    )
                    .toList(growable: false),
              ),
            ),
        ],
      ),
    );
  }
}
