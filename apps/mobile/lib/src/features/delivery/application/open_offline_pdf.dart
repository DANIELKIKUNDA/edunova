import '../../commerce/domain/commerce.dart';
import '../../library/domain/library.dart';
import 'delivery_repository.dart';

/// Admit only a previously authorized PDF whose local content still matches
/// the server checksum. Ownership is checked before and after the I/O.
class OpenOfflinePdf {
  const OpenOfflinePdf({required this.local, required this.store, required this.assertSessionUnchanged});
  final OfflineDeliveryRepository local;
  final OfflineResourceStore store;
  final Future<void> Function() assertSessionUnchanged;

  Future<String> call(LibraryResourceView resource, {
    EntitlementSnapshot? entitlement, DateTime? now,
  }) async {
    await assertSessionUnchanged();
    if (!resource.offlineAllowed || resource.access != 'available' ||
        resource.mimeType != 'application/pdf' ||
        (resource.premiumRequired && !(entitlement?.isPremiumOffline(now ?? DateTime.now()) ?? false))) {
      throw StateError('offline_pdf_access_denied');
    }
    final cached = await local.getState(resource.id);
    if (cached == null || !cached.ready || cached.resourceId != resource.id) throw StateError('offline_pdf_missing');
    final expected = resource.checksumSha256 ?? cached.checksumSha256;
    if (expected == null || !RegExp(r'^[a-fA-F0-9]{64}$').hasMatch(expected) ||
        (cached.checksumSha256 != null && cached.checksumSha256!.toLowerCase() != expected.toLowerCase())) {
      throw StateError('offline_pdf_unverified');
    }
    final uri = await store.finalUri(resource.id);
    if (uri == null || uri != cached.localUri) throw StateError('offline_pdf_missing');
    if ((await store.sha256Hex(resource.id, finalized: true)).toLowerCase() != expected.toLowerCase()) {
      throw StateError('offline_pdf_checksum_mismatch');
    }
    await assertSessionUnchanged();
    await local.touch(resource.id);
    await assertSessionUnchanged();
    return uri;
  }
}
