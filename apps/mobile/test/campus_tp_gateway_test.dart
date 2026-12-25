import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:edunova/src/core/network/api_client.dart';
import 'package:edunova/src/features/campus_tp/infrastructure/campus_tp_gateway.dart';
import 'package:edunova/src/features/campus_tp/presentation/campus_tp_shared.dart';
import 'package:edunova/src/features/identity/application/identity_repository.dart';
import 'package:edunova/src/features/identity/domain/auth_session.dart';
import 'package:flutter_test/flutter_test.dart';

class StubIdentity implements IdentityRepository {
  StubIdentity(this.session);
  AuthSession? session;
  @override
  Future<AuthSession?> currentSession() async => session;
  @override
  Future<AuthSession> refresh() async => session!;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

AuthSession validSession() => AuthSession(
  accountId: 'teacher1', displayName: 'Enseignant', accessToken: 'test-token',
  refreshToken: 'refresh', expiresAt: DateTime.now().toUtc().add(const Duration(hours: 1)),
);

void main() {
  late Dio dio;
  late CampusTpGateway gateway;
  late List<RequestOptions> requests;

  setUp(() {
    dio = Dio(BaseOptions(baseUrl: 'https://edunova.example'));
    requests = [];
    dio.interceptors.add(InterceptorsWrapper(onRequest: (options, handler) {
      requests.add(options);
      final path = options.path;
      if (path.endsWith('/file') || path.contains('/attachments/')) {
        handler.resolve(Response<dynamic>(
          requestOptions: options,
          data: Uint8List.fromList('%PDF-1.4 test'.codeUnits),
          statusCode: 200,
          headers: Headers.fromMap({
            'content-type': ['application/pdf'],
            'content-disposition': ["attachment; filename*=UTF-8''Chapitre%201.pdf"],
          }),
        ));
        return;
      }
      final dynamic body = options.method == 'GET' &&
              (path.endsWith('/students') || path.endsWith('/assignments') ||
               path.endsWith('/my-assignments') || path.endsWith('/me/offerings'))
          ? <dynamic>[]
          : <String, dynamic>{'id': 'x1', 'row_version': 1, 'ref': 'assignments/inst-1/tp-1/s/f.pdf'};
      handler.resolve(Response<dynamic>(requestOptions: options, data: body, statusCode: 200));
    }));
    gateway = CampusTpGateway(api: ApiClient(dio: dio), identity: StubIdentity(validSession()));
  });

  test('chaque appel est authentifié, sans cache, et vise la bonne route', () async {
    await gateway.students('inst-1', 'off-1');
    await gateway.teacherTps('inst-1', 'off-1');
    await gateway.myTps('inst-1', 'off-1');
    await gateway.board('inst-1', 'tp-1');
    await gateway.submission('inst-1', 'sub-1');
    await gateway.aiProposal('inst-1', 'sub-1');
    expect(requests.map((r) => r.path).toList(), [
      '/v1/assignments/institutions/inst-1/offerings/off-1/students',
      '/v1/assignments/institutions/inst-1/offerings/off-1/assignments',
      '/v1/assignments/institutions/inst-1/offerings/off-1/my-assignments',
      '/v1/assignments/institutions/inst-1/assignments/tp-1/submissions',
      '/v1/assignments/institutions/inst-1/submissions/sub-1',
      '/v1/assignments/institutions/inst-1/submissions/sub-1/ai-grade-proposal',
    ]);
    for (final r in requests) {
      expect(r.headers['Authorization'], 'Bearer test-token');
      expect(r.headers['Cache-Control'], 'no-store');
    }
  });

  test('la date limite part en UTC avec la note et les dépôts permis', () async {
    final due = DateTime(2027, 1, 15, 23, 59);
    await gateway.createTp('inst-1', 'off-1',
        title: 'TP 1', instructions: 'Consignes', dueAt: due, maxScore: 20, maxAttempts: 2);
    final body = requests.single.data as Map<String, dynamic>;
    expect(body['due_at'], due.toUtc().toIso8601String());
    expect((body['due_at'] as String).endsWith('Z'), isTrue);
    expect(body['max_score'], 20);
    expect(body['max_attempts'], 2);
  });

  test('envoi du dépôt avec les fichiers joints', () async {
    await gateway.submit('inst-1', 'tp-1', text: 'Réponse', attachmentRefs: ['assignments/inst-1/tp-1/s/f.pdf']);
    final body = requests.single.data as Map<String, dynamic>;
    expect(requests.single.path, '/v1/assignments/institutions/inst-1/assignments/tp-1/submissions');
    expect(body['text_content'], 'Réponse');
    expect(body['attachment_refs'], ['assignments/inst-1/tp-1/s/f.pdf']);
  });

  test('un document du cours est téléchargé avec son nom et son type', () async {
    final file = await gateway.courseFile('inst-1', 'res-1');
    expect(requests.single.path, '/v1/teaching/institutions/inst-1/resources/res-1/file');
    expect(file.name, 'Chapitre 1.pdf');
    expect(file.isPdf, isTrue);
    expect(file.bytes, isNotEmpty);
  });

  test('un fichier envoyé passe en multipart, et un fichier trop gros est refusé', () async {
    await gateway.sendCourseFile('inst-1', 'off-1',
        fileName: 'cours.pdf', bytes: Uint8List.fromList([1, 2, 3]), title: 'Chapitre 1');
    expect(requests.single.data, isA<FormData>());
    expect(requests.single.path, '/v1/teaching/institutions/inst-1/offerings/off-1/resource-files');
    await expectLater(
      gateway.uploadAttachment('inst-1', 'tp-1',
          fileName: 'gros.pdf', bytes: Uint8List(CampusTpGateway.maxUploadBytes + 1)),
      throwsFormatException,
    );
    expect(requests, hasLength(1));
  });

  test('un identifiant forgé est refusé avant tout appel', () async {
    await expectLater(gateway.board('inst-1', '../admin'), throwsArgumentError);
    expect(requests, isEmpty);
  });

  test('nom de fichier et rôles', () {
    expect(fileNameFromDisposition(null), 'document');
    expect(fileNameFromDisposition("attachment; filename*=UTF-8''..%2Fsecret.pdf"), 'secret.pdf');
    expect(campusRole('teacher'), CampusCourseRole.teacher);
    expect(campusRole('student'), CampusCourseRole.student);
    expect(campusRole('admin'), CampusCourseRole.other);
    expect(campusScore(12.0), '12');
    expect(campusScore(12.5), '12.5');
    expect(submissionStatusLabel('late'), 'Déposé en retard');
  });

  test('les erreurs du serveur deviennent des phrases claires', () {
    DioException err(String detail, int code) => DioException(
          requestOptions: RequestOptions(path: '/'),
          response: Response<dynamic>(requestOptions: RequestOptions(path: '/'),
              statusCode: code, data: {'detail': detail}),
        );
    expect(campusTpError(err('assignment_attempt_limit', 400)), contains('tous vos dépôts'));
    expect(campusTpError(err('assignment_ai_unavailable', 400)), contains('IA'));
    expect(campusTpError(err('autre', 403)), 'Vous n’avez pas accès à cette action.');
  });
}
