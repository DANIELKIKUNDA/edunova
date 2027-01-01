import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';

import '../../../core/network/api_client.dart';
import '../../identity/application/identity_repository.dart';
import '../../identity/infrastructure/secure_session_store.dart';
import '../application/admission_ports.dart';
import '../domain/admission_models.dart';

/// The same strict online/account boundary is used for every request. Never
/// persist applications, PII, document bytes or authorization snapshots.
class AdmissionTransport {
  const AdmissionTransport(this.api, this.identity);
  final ApiClient api;
  final IdentityRepository identity;

  static String id(String value) {
    if (!RegExp(r'^[a-zA-Z0-9_-]{1,128}$').hasMatch(value)) {
      throw const AdmissionFailure('invalid_id');
    }
    return Uri.encodeComponent(value);
  }

  Future<dynamic> call(
    String method,
    String path, {
    Object? body,
    Map<String, Object>? params,
    ResponseType? responseType,
    Duration? patience,
  }) async {
    final revision = SecureSessionStore.sessionRevision;
    try {
      var session = await identity.currentSession();
      if (session == null) throw const AdmissionFailure('forbidden');
      final account = session.accountId;
      if (session.accessExpired) session = await identity.refresh();
      if (session.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const AdmissionFailure('forbidden');
      }
      final result = await api.dio.request<dynamic>(
        path,
        data: body,
        queryParameters: params,
        options: Options(
          method: method,
          responseType: responseType,
          receiveTimeout: patience,
          sendTimeout: patience,
          headers: {
            'Authorization': 'Bearer ${session.accessToken}',
            'Cache-Control': 'no-store',
            'Pragma': 'no-cache',
          },
        ),
      );
      final after = await identity.currentSession();
      if (after?.accountId != account ||
          revision != SecureSessionStore.sessionRevision) {
        throw const AdmissionFailure('forbidden');
      }
      return result.data;
    } on DioException catch (error) {
      final code = error.response?.statusCode;
      if (code == null || code >= 500) throw const AdmissionFailure('network');
      if (code == 401 || code == 403) throw const AdmissionFailure('forbidden');
      if (code == 409) throw const AdmissionFailure('conflict');
      final response = error.response?.data;
      final detail = response is Map ? response['detail'] : null;
      throw AdmissionFailure(
        detail is String && detail.endsWith('concurrent_modification')
            ? 'conflict'
            : detail is String
                ? detail
                : 'refused',
      );
    }
  }
}

typedef Json = Map<String, dynamic>;
Json jsonMap(Object? raw) => Map<String, dynamic>.from(raw as Map);
List<Json> jsonRows(Object? raw) =>
    (raw as List).map(jsonMap).toList(growable: false);
String textValue(Json raw, String key) => raw[key] as String;
String? optionalText(Json raw, String key) => raw[key] as String?;

AdmissionCampaign campaignFrom(Json x) => AdmissionCampaign(
      id: textValue(x, 'id'),
      slug: textValue(x, 'slug'),
      title: textValue(x, 'title'),
      state: textValue(x, 'state'),
      version: x['row_version'] as int,
      programId: textValue(x, 'program_unit_id'),
      yearId: textValue(x, 'academic_year_id'),
      curriculumId: textValue(x, 'curriculum_id'),
      opensAt: textValue(x, 'opens_at'),
      closesAt: textValue(x, 'closes_at'),
      summary: optionalText(x, 'summary') ?? '',
      instructions: optionalText(x, 'instructions') ?? '',
      availability: optionalText(x, 'availability'),
      capacity: x['capacity'] as int?,
      feeMinor: x['application_fee_minor'] as int? ?? 0,
      currency: optionalText(x, 'currency') ?? 'USD',
      studyMode: optionalText(x, 'study_mode') ?? 'on_campus',
      contactEmail: optionalText(x, 'contact_email'),
      campusLabel: optionalText(x, 'campus_label'),
      intakeLabel: optionalText(x, 'intake_label'),
      eligibilitySummary: optionalText(x, 'eligibility_summary'),
    );

AdmissionRequirement requirementFrom(Json x) => AdmissionRequirement(
      id: optionalText(x, 'id'),
      code: textValue(x, 'code'),
      label: textValue(x, 'label'),
      required: x['required'] as bool,
      documentRequired: x['document_required'] as bool,
      description: optionalText(x, 'description'),
    );

CandidateApplication applicationFrom(Json x) => CandidateApplication(
      id: textValue(x, 'id'),
      campaignId: textValue(x, 'campaign_id'),
      givenNames: textValue(x, 'given_names'),
      familyName: textValue(x, 'family_name'),
      state: textValue(x, 'state'),
      version: x['row_version'] as int,
      birthDate: optionalText(x, 'birth_date'),
      nationality: optionalText(x, 'nationality_code'),
      email: optionalText(x, 'email'),
      phone: optionalText(x, 'phone_number'),
      city: optionalText(x, 'city'),
      address: optionalText(x, 'address'),
      countryCode: optionalText(x, 'country_code'),
      gender: optionalText(x, 'gender'),
    );

CandidateDocument documentFrom(Json x, {Json? review}) => CandidateDocument(
      id: textValue(x, 'id'),
      requirementCode: textValue(x, 'requirement_code'),
      name: textValue(x, 'original_name'),
      contentType: textValue(x, 'content_type'),
      size: x['size_bytes'] as int,
      state: optionalText(x, 'state') ?? 'uploaded',
      reviewState: review?['state'] as String?,
      reviewNote: review?['note'] as String?,
    );

CampaignDetail campaignDetailFrom(Json x) => CampaignDetail(
      campaignFrom(jsonMap(x['campaign'])),
      jsonRows(x['requirements']).map(requirementFrom).toList(growable: false),
    );

class ApiCandidateAdmissions
    implements CandidateAdmissionQueries, CandidateAdmissionCommands {
  const ApiCandidateAdmissions(this.transport);
  final AdmissionTransport transport;
  static const _root = '/v1/admissions/applications';
  String _application(String id) => '$_root/${AdmissionTransport.id(id)}';
  String _public(String institution) =>
      '/v1/admissions-catalog/public/institutions/${AdmissionTransport.id(institution)}/campaigns';
  Json _fields(CandidateFields x) => {
        'given_names': x.givenNames,
        'family_name': x.familyName,
        'birth_date': x.birthDate,
        'nationality_code': x.nationality,
        'email': x.email,
        'phone_number': x.phone,
        'city': x.city,
        'address': x.address,
        'country_code': x.countryCode,
        'gender': x.gender,
      };
  @override
  Future<List<AdmissionCampaign>> publicCampaigns(
    String institutionSlug,
  ) async {
    final data = jsonMap(await transport.call('GET', _public(institutionSlug)));
    return jsonRows(data['campaigns'])
        .map(campaignFrom)
        .toList(growable: false);
  }

  @override
  Future<CampaignDetail> publicCampaign(
    String institutionSlug,
    String campaignSlug,
  ) async =>
      campaignDetailFrom(
        jsonMap(
          await transport.call(
            'GET',
            '${_public(institutionSlug)}/${AdmissionTransport.id(campaignSlug)}',
          ),
        ),
      );
  @override
  Future<List<CandidateApplication>> mine() async =>
      jsonRows(await transport.call('GET', _root))
          .map(applicationFrom)
          .toList(growable: false);
  @override
  Future<CandidateDetail> candidateDetail(String id) async {
    final x = jsonMap(await transport.call('GET', _application(id)));
    final status = jsonMap(
      await transport.call('GET', '${_application(id)}/status'),
    );
    final readiness = jsonMap(x['readiness']);
    return CandidateDetail(
      application: applicationFrom(jsonMap(x['application'])),
      requirements: jsonRows(x['requirements'])
          .map(requirementFrom)
          .toList(growable: false),
      documents: jsonRows(x['documents'])
          .map((x) => documentFrom(x))
          .toList(growable: false),
      missing: List<String>.from(readiness['missing'] as List),
      consents: jsonRows(x['consents'])
          .map((c) => textValue(c, 'kind'))
          .toList(growable: false),
      status: textValue(status, 'status'),
      reason: optionalText(status, 'reason'),
    );
  }

  @override
  Future<CandidateApplication> createApplication(
    String campaignId,
    CandidateFields fields,
  ) async =>
      applicationFrom(
        jsonMap(
          await transport.call(
            'POST',
            _root,
            body: {'campaign_id': campaignId, ..._fields(fields)},
          ),
        ),
      );
  @override
  Future<CandidateApplication> updateApplication(
    String id,
    int version,
    CandidateFields fields,
  ) async =>
      applicationFrom(
        jsonMap(
          await transport.call(
            'PATCH',
            _application(id),
            params: {'expected_version': version},
            body: _fields(fields),
          ),
        ),
      );
  @override
  Future<void> consent(
    String id,
    String kind,
    String policyVersion,
    String evidence,
  ) async {
    await transport.call(
      'POST',
      '${_application(id)}/consents',
      body: {
        'kind': kind,
        'policy_version': policyVersion,
        'evidence': evidence,
      },
    );
  }

  @override
  Future<CandidateUpload> beginUpload(
    String id,
    String requirement,
    String name,
    String mime,
    Uint8List data,
    int chunks,
  ) async {
    final x = jsonMap(
      await transport.call(
        'POST',
        '${_application(id)}/uploads',
        body: {
          'requirement_code': requirement,
          'filename': name,
          'content_type': mime,
          'total_bytes': data.length,
          'total_chunks': chunks,
          'expected_sha256': sha256.convert(data).toString(),
        },
      ),
    );
    return CandidateUpload(
      id: textValue(x, 'upload_id'),
      chunks: x['total_chunks'] as int,
      totalBytes: x['total_bytes'] as int,
      received: {},
    );
  }

  String _upload(String id, String uploadId) =>
      '${_application(id)}/uploads/${AdmissionTransport.id(uploadId)}';
  @override
  Future<CandidateUpload> uploadStatus(String id, String uploadId) async {
    final x = jsonMap(await transport.call('GET', _upload(id, uploadId)));
    return CandidateUpload(
      id: textValue(x, 'upload_id'),
      chunks: x['total_chunks'] as int,
      totalBytes: x['total_bytes'] as int,
      received: Set<int>.from(x['received_chunks'] as List),
      completed: x['completed'] == true,
    );
  }

  @override
  Future<void> uploadChunk(
    String id,
    String uploadId,
    int index,
    Uint8List data,
  ) async {
    await transport.call(
      'PUT',
      '${_upload(id, uploadId)}/chunks/$index',
      body: FormData.fromMap({
        'file': MultipartFile.fromBytes(data, filename: 'chunk.bin'),
      }),
    );
  }

  @override
  Future<void> finishUpload(String id, String uploadId) async {
    await transport.call('POST', '${_upload(id, uploadId)}/complete');
  }

  @override
  Future<void> deleteDocument(String id, String documentId) async {
    await transport.call(
      'DELETE',
      '${_application(id)}/documents/${AdmissionTransport.id(documentId)}',
    );
  }

  @override
  Future<void> submit(String id, int version) async {
    await transport.call(
      'POST',
      '${_application(id)}/submit',
      params: {'expected_version': version},
    );
  }

  @override
  Future<void> withdraw(String id, int version) async {
    await transport.call(
      'POST',
      '${_application(id)}/withdraw',
      params: {'expected_version': version},
    );
  }
}
