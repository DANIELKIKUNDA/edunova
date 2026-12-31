import 'dart:async';
import 'package:edunova/src/core/di/providers.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:edunova/src/features/identity/infrastructure/secure_session_store.dart';
import 'package:edunova/src/features/pedagogy/application/pedagogy_repository.dart';
import 'package:edunova/src/features/pedagogy/application/study_pack_gateway.dart';
import 'package:edunova/src/features/pedagogy/domain/study_pack.dart';
import 'package:edunova/src/features/pedagogy/domain/pedagogy.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

const _pack=StudyPack(summaries:[StudySummary(id:'s',courseId:'course',kind:SummaryKind.express,
  title:'Cours',bodyMarkdown:'Texte',estimatedMinutes:1,status:ContentReviewStatus.published,sources:[])],
  flashcards:[],questions:[]);
class _Gateway implements StudyPackGateway {
  final started=Completer<void>(); final response=Completer<StudyPack?>();
  @override Future<StudyPack?> fetch(String id) { started.complete(); return response.future; }
}
class _Repo implements PedagogyRepository {
  StudyPack? cached; int writes=0;
  @override Future<void> replaceStudyPack(String id,StudyPack pack) async { cached=pack; writes++; }
  @override dynamic noSuchMethod(Invocation i)=>super.noSuchMethod(i);
}
ProviderContainer _make(_Gateway gateway,_Repo repo) {
  final container=ProviderContainer(overrides:[
    networkAvailableProvider.overrideWith((_)=>Stream.value(false)),
    studyPackGatewayProvider.overrideWithValue(gateway),pedagogyRepositoryProvider.overrideWithValue(repo),
  ]);
  container.listen(studyPackSyncProvider('course'),(_,__){});
  addTearDown(container.dispose);
  return container;
}
void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() async {
    FlutterSecureStorage.setMockInitialValues({});
    await SecureSessionStore().save(AuthSession(accountId:'student',displayName:'Étudiant',
      accessToken:'test',refreshToken:'test',expiresAt:DateTime.utc(2030)));
  });
  test('valid pack gets cached',() async {
    final gateway=_Gateway(); final repo=_Repo(); final c=_make(gateway,repo);
    final future=c.read(studyPackSyncProvider('course').future);
    await gateway.started.future; gateway.response.complete(_pack);
    expect(await future,isTrue); expect(repo.cached,_pack); expect(repo.writes,1);
  });
  test('network failure retains cached content',() async {
    final gateway=_Gateway(); final repo=_Repo()..cached=_pack; final c=_make(gateway,repo);
    final future=c.read(studyPackSyncProvider('course').future);
    final failure=expectLater(future,throwsStateError);
    await gateway.started.future; gateway.response.completeError(StateError('network unavailable'));
    await failure; expect(repo.cached,_pack); expect(repo.writes,0);
  });
  test('authoritative empty response withdraws previous material',() async {
    final gateway=_Gateway(); final repo=_Repo()..cached=_pack; final c=_make(gateway,repo);
    final future=c.read(studyPackSyncProvider('course').future);
    await gateway.started.future; gateway.response.complete(const StudyPack(summaries:[],flashcards:[],questions:[]));
    expect(await future,isFalse); expect(repo.cached?.summaries,isEmpty); expect(repo.writes,1);
  });
  test('logout before response prevents cached write',() async {
    final gateway=_Gateway(); final repo=_Repo(); final c=_make(gateway,repo);
    final future=c.read(studyPackSyncProvider('course').future);
    final failure=expectLater(future,throwsStateError);
    await gateway.started.future; await SecureSessionStore().clear();
    gateway.response.complete(_pack); await failure; expect(repo.writes,0);
  });
}
