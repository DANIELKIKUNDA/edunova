import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:pdfrx/pdfrx.dart';
import '../../../core/di/providers.dart';
import '../../../core/security/local_account_access.dart';
import '../../library/domain/library.dart';
import '../application/open_offline_pdf.dart';

/// Native PDF reading. Browser downloads use SQLite chunks, not file paths.
class OfflinePdfPage extends ConsumerStatefulWidget {
  const OfflinePdfPage({super.key, required this.resource, required this.courseId});
  final String courseId;
  final LibraryResourceView resource;
  @override
  ConsumerState<OfflinePdfPage> createState() => _OfflinePdfPageState();
}

class _OfflinePdfPageState extends ConsumerState<OfflinePdfPage> {
  late final Future<String> _file;
  bool _revoked = false;
  bool _revalidating = false;
  @override
  void initState() {
    super.initState();
    final access = LocalAccountAccess();
    final revision = access.captureRevision();
    final opener = OpenOfflinePdf(
      local: ref.read(offlineDeliveryRepositoryProvider),
      store: ref.read(offlineResourceStoreProvider),
      assertSessionUnchanged: () => access.assertUnchanged(revision, owned: true),
    );
    _file = _prepare(opener);
  }

  Future<String> _prepare(OpenOfflinePdf opener) async {
    if (kIsWeb) throw StateError('offline_pdf_web_not_supported');
    final entitlement = await ref.read(commerceRepositoryProvider).watchEntitlement().first;
    return opener(widget.resource, entitlement: entitlement);
  }

  Future<void> _revalidate() async {
    if (_revalidating || _revoked) return;
    _revalidating = true;
    final access = LocalAccountAccess();
    final revision = access.captureRevision();
    final local = ref.read(libraryLocalRepositoryProvider);
    try {
      await access.assertUnchanged(revision, owned: true);
      final manifest = await ref.read(libraryRemoteGatewayProvider).loadManifest(widget.courseId);
      await access.assertUnchanged(revision, owned: true);
      await local.saveManifest(manifest);
      final resource = manifest.resources.where((r) => r.id == widget.resource.id).firstOrNull;
      if (mounted && (resource == null || resource.versionId != widget.resource.versionId ||
          !resource.offlineAllowed || resource.access != 'available' ||
          resource.checksumSha256 != widget.resource.checksumSha256)) {
        setState(() => _revoked = true);
      }
    } on DioException catch (error) {
      if (libraryAccessWithdrawn(error.response?.statusCode, error.response?.data)) {
        if (mounted) setState(() => _revoked = true);
        try {
          await access.assertUnchanged(revision, owned: true);
          await local.withdrawCachedManifest(widget.courseId);
        } catch (_) {/* no cross-account writes */}
      }
    } catch (_) {
      if (mounted) setState(() => _revoked = true);
    } finally {
      _revalidating = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(networkAvailableProvider, (previous, next) {
      if (previous?.valueOrNull == false && next.valueOrNull == true) _revalidate();
    });
    final entitlement = ref.watch(entitlementProvider).valueOrNull;
    final manifestRows = ref.watch(libraryResourcesProvider(widget.resource.versionId));
    final current = manifestRows.valueOrNull?.where((r) => r.id == widget.resource.id).firstOrNull;
    final locked = (widget.resource.premiumRequired || (current?.premiumRequired ?? false)) &&
        !(entitlement?.isPremiumOffline(DateTime.now()) ?? false);
    final withdrawn = manifestRows.hasError || current == null ||
        !current.offlineAllowed || current.access != 'available' ||
        current.checksumSha256 != widget.resource.checksumSha256;
    final state = ref.watch(offlineResourceStateProvider(widget.resource.id));
    return Scaffold(appBar: AppBar(title: Text(widget.resource.title)),
      body: FutureBuilder<String>(future: _file, builder: (context, result) {
        if (result.connectionState != ConnectionState.done || state.isLoading || manifestRows.isLoading) {
          return const Center(child: CircularProgressIndicator());
        }
        if (_revoked || withdrawn || result.hasError || !result.hasData || locked ||
            state.hasError || state.valueOrNull?.ready != true) {
          return const Center(child: Padding(padding: EdgeInsets.all(24),
            child: Text('Ce PDF n’est pas accessible hors connexion. Vérifie ton accès et le téléchargement.', textAlign: TextAlign.center)));
        }
        return PdfViewer.file(result.data!);
      }),
    );
  }
}
