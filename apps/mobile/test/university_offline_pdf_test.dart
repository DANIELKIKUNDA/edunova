import 'package:edunova/src/features/commerce/domain/commerce.dart';
import 'package:edunova/src/features/delivery/application/delivery_repository.dart';
import 'package:edunova/src/features/delivery/application/open_offline_pdf.dart';
import 'package:edunova/src/features/delivery/domain/delivery.dart';
import 'package:edunova/src/features/library/domain/library.dart';
import 'package:flutter_test/flutter_test.dart';

final _digest = List.filled(64,'a').join();
const _uri = '/cache/course/content.bin';
final _at = DateTime.utc(2026,12,27);
LibraryResourceView resource({bool premium=false,bool allowed=true,String access='available'}) =>
    LibraryResourceView(id:'pdf',versionId:'v',kind:'course',title:'Cours',
      mimeType:'application/pdf',checksumSha256:_digest,premiumRequired:premium,
      offlineAllowed:allowed,access:access);
class _Local implements OfflineDeliveryRepository {
  OfflineResourceState? state = OfflineResourceState(resourceId:'pdf',state:'ready',
    bytesDownloaded:20,totalBytes:20,localUri:_uri,checksumSha256:_digest,verifiedAt:_at);
  bool touched=false;
  @override Future<OfflineResourceState?> getState(String id) async => state;
  @override Future<void> touch(String id) async { touched=true; }
  @override dynamic noSuchMethod(Invocation i)=>super.noSuchMethod(i);
}
class _Store implements OfflineResourceStore {
  String? uri=_uri;
  String digest=_digest;
  @override Future<String?> finalUri(String id) async=>uri;
  @override Future<String> sha256Hex(String id,{required bool finalized}) async=>digest;
  @override dynamic noSuchMethod(Invocation i)=>super.noSuchMethod(i);
}
void main(){
  late _Local local; late _Store store; late OpenOfflinePdf opener;
  late int checks; late int failAfter;
  setUp(() {
    local=_Local(); store=_Store(); checks=0; failAfter=99;
    opener=OpenOfflinePdf(local:local,store:store,assertSessionUnchanged:() async {
      if (++checks>=failAfter) throw StateError('session_changed');
    });
  });
  test('explicit server withdrawal differs from transport/proxy failures',(){
    expect(libraryAccessWithdrawn(404,{'detail':'library_course_not_found'}),isTrue);
    expect(libraryAccessWithdrawn(403,null),isTrue);
    expect(libraryAccessWithdrawn(404,'proxy maintenance'),isFalse);
    expect(libraryAccessWithdrawn(503,null),isFalse);
    expect(libraryAccessWithdrawn(null,null),isFalse);
  });
  test('approved integrity-checked local file can open',() async {
    expect(await opener(resource()),_uri); expect(local.touched,isTrue); expect(checks,3);
  });
  test('wrong hash and missing file cannot open',() async {
    store.uri=null; await expectLater(opener(resource()),throwsStateError);
    store.uri=_uri; store.digest=List.filled(64,'b').join();
    await expectLater(opener(resource()),throwsStateError); expect(local.touched,isFalse);
  });
  test('locked, non-offline and expired premium resources cannot open',() async {
    await expectLater(opener(resource(allowed:false)),throwsStateError);
    await expectLater(opener(resource(access:'locked')),throwsStateError);
    final expired=EntitlementSnapshot(premium:true,premiumUntil:_at.add(const Duration(days:1)),
      aiCreditsRemaining:0,issuedAt:_at,offlineValidUntil:_at,revision:'old');
    await expectLater(opener(resource(premium:true),entitlement:expired,now:_at),throwsStateError);
    expect(local.touched,isFalse);
  });
  test('account change before handoff blocks PDF',() async {
    failAfter=2; await expectLater(opener(resource()),throwsStateError); expect(local.touched,isFalse);
  });
}
