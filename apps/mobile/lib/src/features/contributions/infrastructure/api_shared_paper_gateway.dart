import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../application/shared_paper_gateway.dart';
import '../domain/shared_paper.dart';

class ApiSharedPaperGateway implements SharedPaperGateway {
  ApiSharedPaperGateway({required ApiClient api, required IdentityRepository identity})
      : _api = api,
        _identity = identity;

  final ApiClient _api;
  final IdentityRepository _identity;
  // Photos and scans are large and student connections slow.
  static const _transfer = Duration(minutes: 3);

  Future<Options> _signedIn({ResponseType? responseType}) async {
    var session = await _identity.currentSession();
    if (session == null) throw const SharedPaperFailure('Connecte-toi pour partager avec ta promotion.');
    if (session.accessExpired) session = await _identity.refresh();
    return Options(
      headers: {'Authorization': 'Bearer ${session.accessToken}'},
      responseType: responseType,
      sendTimeout: _transfer,
      receiveTimeout: _transfer,
    );
  }

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (error) {
      throw SharedPaperFailure(_message(error));
    }
  }

  String _message(DioException error) {
    final data = error.response?.data;
    final code = data is Map ? data['detail']?.toString() : null;
    return switch (code) {
      'paper_already_shared' => 'Un autre étudiant a déjà envoyé ce document. Merci !',
      'paper_too_large' => 'Le fichier dépasse 20 Mo.',
      'paper_course_and_promotion_required' => 'Indique la matière et complète ton parcours.',
      _ => error.response == null
          ? 'Pas de connexion. Réessaie quand tu es en ligne.'
          : 'Envoi impossible. Vérifie le fichier (PDF ou photo) puis réessaie.',
    };
  }

  @override
  Future<SharedPaper> share(PaperOffer offer) => _call(() async {
        final response = await _api.dio.post(
          '/v1/contributions/papers',
          data: FormData.fromMap({
            'kind': offer.kind.code,
            'title': offer.title,
            'course_label': offer.courseName,
            'program': offer.program,
            'level': offer.level,
            'academic_year': offer.academicYear,
            'file': MultipartFile.fromBytes(offer.bytes,
                filename: offer.fileName, contentType: DioMediaType.parse(offer.mimeType)),
          }),
          options: await _signedIn(),
        );
        return _paper(Map<String, dynamic>.from(response.data as Map));
      });

  @override
  Future<List<SharedPaper>> forPromotion({required String program, required String level}) =>
      _list('/v1/contributions/papers', {'program': program, 'level': level, 'limit': 200});

  @override
  Future<List<SharedPaper>> mine() => _list('/v1/contributions/papers/mine', {'limit': 200});

  Future<List<SharedPaper>> _list(String path, Map<String, dynamic> query) => _call(() async {
        final response = await _api.dio.get(path, queryParameters: query, options: await _signedIn());
        return (response.data as List)
            .map((item) => _paper(Map<String, dynamic>.from(item as Map)))
            .toList(growable: false);
      });

  @override
  Future<Uint8List> download(String paperId) => _call(() async {
        final response = await _api.dio.get<List<int>>(
          '/v1/contributions/papers/$paperId/file',
          options: await _signedIn(responseType: ResponseType.bytes),
        );
        return Uint8List.fromList(response.data!);
      });

  SharedPaper _paper(Map<String, dynamic> json) => SharedPaper(
        id: json['id'] as String,
        kind: PaperKind.fromCode(json['kind'] as String),
        title: json['title'] as String,
        courseName: json['course_label'] as String,
        academicYear: (json['academic_year'] ?? '') as String,
        mimeType: json['mime_type'] as String,
        sizeBytes: json['size_bytes'] as int,
        state: json['state'] as String,
        reviewNote: (json['review_note'] ?? '') as String,
      );
}
