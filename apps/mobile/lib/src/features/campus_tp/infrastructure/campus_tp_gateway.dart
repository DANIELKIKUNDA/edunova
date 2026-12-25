import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';

/// A file downloaded from the campus (course document or TP copy).
class CampusFile {
  const CampusFile({required this.name, required this.contentType, required this.bytes});
  final String name;
  final String contentType;
  final Uint8List bytes;
  bool get isPdf => contentType == 'application/pdf';
  bool get isImage => contentType.startsWith('image/');
}

/// TP and course documents of a campus. Every call is identity-bound and the
/// server decides who may read or change what; nothing here is cached offline.
class CampusTpGateway {
  CampusTpGateway({required ApiClient api, required IdentityRepository identity})
      : _api = api, _identity = identity;
  final ApiClient _api;
  final IdentityRepository _identity;

  static const maxUploadBytes = 20 * 1024 * 1024;

  static String _id(String id) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(id)) {
      throw ArgumentError.value(id, 'id', 'Identifiant invalide');
    }
    return Uri.encodeComponent(id);
  }

  String _tp(String iid) => '/v1/assignments/institutions/${_id(iid)}';
  String _teaching(String iid) => '/v1/teaching/institutions/${_id(iid)}';

  Future<Options> _auth({ResponseType? responseType}) async {
    var session = await _identity.currentSession();
    if (session == null) throw StateError('authentication_required');
    if (session.accessExpired) session = await _identity.refresh();
    return Options(
      headers: {'Authorization': 'Bearer ${session.accessToken}', 'Cache-Control': 'no-store'},
      responseType: responseType,
    );
  }

  Future<dynamic> _get(String path) async =>
      (await _api.dio.get<dynamic>(path, options: await _auth())).data;

  Future<dynamic> _post(String path, [Object? data]) async =>
      (await _api.dio.post<dynamic>(path, data: data, options: await _auth())).data;

  // Courses ---------------------------------------------------------------
  Future<List<Map<String, dynamic>>> institutions() async =>
      maps(await _get('/v1/campus/me/institutions'));

  Future<List<Map<String, dynamic>>> myCourses(String iid) async =>
      maps(await _get('${_teaching(iid)}/me/offerings'));

  Future<Map<String, dynamic>> courseDetail(String iid, String offeringId) async =>
      map(await _get('${_teaching(iid)}/offerings/${_id(offeringId)}'));

  Future<Map<String, dynamic>> sendCourseFile(String iid, String offeringId,
      {required String fileName, required Uint8List bytes, required String title}) async {
    _checkSize(bytes);
    final form = FormData.fromMap({
      'file': MultipartFile.fromBytes(bytes, filename: fileName),
      'title': title,
      'publish': 'true',
    });
    return map(await _post('${_teaching(iid)}/offerings/${_id(offeringId)}/resource-files', form));
  }

  Future<CampusFile> courseFile(String iid, String resourceId) =>
      _download('${_teaching(iid)}/resources/${_id(resourceId)}/file');

  // Teacher ---------------------------------------------------------------
  Future<List<Map<String, dynamic>>> students(String iid, String offeringId) async =>
      maps(await _get('${_tp(iid)}/offerings/${_id(offeringId)}/students'));

  Future<List<Map<String, dynamic>>> teacherTps(String iid, String offeringId) async =>
      maps(await _get('${_tp(iid)}/offerings/${_id(offeringId)}/assignments'));

  Future<Map<String, dynamic>> createTp(String iid, String offeringId, {
    required String title, required String instructions, required DateTime dueAt,
    required double maxScore, int maxAttempts = 1,
  }) async => map(await _post('${_tp(iid)}/offerings/${_id(offeringId)}/assignments', {
        'title': title, 'instructions': instructions,
        'due_at': dueAt.toUtc().toIso8601String(),
        'max_score': maxScore, 'max_attempts': maxAttempts,
      }));

  Future<Map<String, dynamic>> addCriterion(String iid, String tpId,
      {required String label, required double maxPoints}) async =>
      map(await _post('${_tp(iid)}/assignments/${_id(tpId)}/rubric',
          {'label': label, 'max_points': maxPoints}));

  Future<Map<String, dynamic>> publishTp(String iid, String tpId, int version) async =>
      map(await _post('${_tp(iid)}/assignments/${_id(tpId)}/publish', {'expected_version': version}));

  Future<Map<String, dynamic>> changeTpState(String iid, String tpId,
      {required String toState, required int version}) async =>
      map(await _post('${_tp(iid)}/assignments/${_id(tpId)}/transition',
          {'to_state': toState, 'expected_version': version}));

  Future<Map<String, dynamic>> publishResults(String iid, String tpId, int version) async =>
      map(await _post('${_tp(iid)}/assignments/${_id(tpId)}/publish-results',
          {'expected_version': version}));

  Future<Map<String, dynamic>> board(String iid, String tpId) async =>
      map(await _get('${_tp(iid)}/assignments/${_id(tpId)}/submissions'));

  Future<Map<String, dynamic>> submission(String iid, String submissionId) async =>
      map(await _get('${_tp(iid)}/submissions/${_id(submissionId)}'));

  Future<Map<String, dynamic>> aiProposal(String iid, String submissionId) async =>
      map(await _post('${_tp(iid)}/submissions/${_id(submissionId)}/ai-grade-proposal'));

  Future<Map<String, dynamic>> validateGrade(String iid, String submissionId,
      {required double finalScore, String? feedback}) async =>
      map(await _post('${_tp(iid)}/submissions/${_id(submissionId)}/validate-grade',
          {'final_score': finalScore, 'feedback': feedback}));

  // Student and shared ------------------------------------------------------
  Future<List<Map<String, dynamic>>> myTps(String iid, String offeringId) async =>
      maps(await _get('${_tp(iid)}/offerings/${_id(offeringId)}/my-assignments'));

  Future<Map<String, dynamic>> uploadAttachment(String iid, String tpId,
      {required String fileName, required Uint8List bytes}) async {
    _checkSize(bytes);
    final form = FormData.fromMap({'file': MultipartFile.fromBytes(bytes, filename: fileName)});
    return map(await _post('${_tp(iid)}/assignments/${_id(tpId)}/attachments', form));
  }

  Future<Map<String, dynamic>> submit(String iid, String tpId,
      {required String text, required List<String> attachmentRefs}) async =>
      map(await _post('${_tp(iid)}/assignments/${_id(tpId)}/submissions',
          {'text_content': text, 'attachment_refs': attachmentRefs}));

  Future<CampusFile> attachment(String iid, String submissionId, int index) =>
      _download('${_tp(iid)}/submissions/${_id(submissionId)}/attachments/$index');

  Future<CampusFile> _download(String path) async {
    final response = await _api.dio.get<List<int>>(path,
        options: await _auth(responseType: ResponseType.bytes));
    final data = response.data;
    if (data == null || data.isEmpty) throw const FormatException('Fichier vide');
    final type = (response.headers.value(Headers.contentTypeHeader) ?? 'application/octet-stream')
        .split(';').first.trim().toLowerCase();
    return CampusFile(name: fileNameFromDisposition(
        response.headers.value('content-disposition')), contentType: type,
        bytes: Uint8List.fromList(data));
  }

  static void _checkSize(Uint8List bytes) {
    if (bytes.isEmpty || bytes.length > maxUploadBytes) {
      throw const FormatException('Le fichier doit faire au plus 20 Mo.');
    }
  }

  static Map<String, dynamic> map(dynamic data) {
    if (data is! Map) throw const FormatException('Réponse invalide');
    return Map<String, dynamic>.from(data);
  }

  static List<Map<String, dynamic>> maps(dynamic data) {
    if (data is! List) throw const FormatException('Liste invalide');
    return data.map(map).toList(growable: false);
  }
}

/// Reads `attachment; filename*=UTF-8''name.pdf` as sent by the API.
String fileNameFromDisposition(String? header) {
  if (header == null) return 'document';
  final match = RegExp(r"filename\*=UTF-8''([^;]+)").firstMatch(header);
  if (match == null) return 'document';
  try {
    final name = Uri.decodeComponent(match.group(1)!.trim());
    return name.isEmpty ? 'document' : name.split('/').last;
  } on ArgumentError {
    return 'document';
  }
}

/// Turns an API error into a sentence a student or teacher can act on.
String campusTpError(Object error) {
  if (error is DioException) {
    final code = error.response?.statusCode;
    final detail = error.response?.data is Map ? (error.response!.data as Map)['detail']?.toString() ?? '' : '';
    if (code == 401) return 'Connectez-vous pour continuer.';
    const known = {
      'assignment_teacher_required': 'Réservé à l’enseignant de ce cours.',
      'assignment_student_required': 'Réservé aux étudiants inscrits à ce cours.',
      'assignment_not_enrolled': 'Vous n’êtes pas inscrit dans la promotion de ce cours.',
      'assignment_not_open': 'Ce TP n’est pas ouvert au dépôt.',
      'assignment_closed': 'Le dépôt de ce TP est fermé.',
      'assignment_attempt_limit': 'Vous avez déjà utilisé tous vos dépôts pour ce TP.',
      'assignment_empty_submission': 'Écrivez une réponse ou joignez un fichier.',
      'assignment_file_type_not_allowed': 'Seuls les PDF et les photos (JPEG, PNG, WebP) sont acceptés.',
      'assignment_file_size_invalid': 'Le fichier doit faire au plus 20 Mo.',
      'teaching_file_type_not_allowed': 'Seuls les PDF et les photos (JPEG, PNG, WebP) sont acceptés.',
      'teaching_file_size_invalid': 'Le fichier doit faire au plus 25 Mo.',
      'assignment_invalid_score': 'La note doit être entre 0 et la note maximale.',
      'assignment_rubric_total_mismatch': 'Le total du barème doit être égal à la note maximale.',
      'assignment_invalid_dates': 'La date limite doit être après l’ouverture.',
      'assignment_ai_unavailable': 'La correction par IA n’est pas activée pour votre université.',
      'assignment_ai_unparseable': 'L’IA n’a pas donné de note exploitable. Réessayez ou notez vous-même.',
      'assignment_ai_score_out_of_range': 'L’IA a proposé une note hors barème. Notez vous-même.',
      'assignment_ai_needs_text_answer': 'L’IA lit seulement les réponses écrites. Ouvrez le fichier et notez vous-même.',
      'assignment_results_incomplete_grading': 'Validez d’abord la note de chaque copie déposée.',
      'assignment_results_no_submissions': 'Aucune copie déposée pour ce TP.',
      'assignment_concurrent_modification': 'Ce TP vient d’être modifié. Actualisez la page.',
    };
    for (final entry in known.entries) {
      if (detail.contains(entry.key)) return entry.value;
    }
    if (code == 403) return 'Vous n’avez pas accès à cette action.';
    if (error.type == DioExceptionType.connectionError ||
        error.type == DioExceptionType.connectionTimeout) {
      return 'Pas de connexion. Réessayez quand le réseau revient.';
    }
    return 'L’opération n’a pas abouti. Réessayez.';
  }
  if (error is FormatException) return error.message;
  return 'L’opération n’a pas abouti. Réessayez.';
}
