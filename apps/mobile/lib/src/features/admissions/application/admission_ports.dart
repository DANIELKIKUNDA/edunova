import 'dart:typed_data';

import '../domain/admission_models.dart';

/// Candidate read and write use cases stay independent from the Dio adapter.
abstract interface class CandidateAdmissionQueries {
  Future<List<AdmissionCampaign>> publicCampaigns(String institutionSlug);
  Future<CampaignDetail> publicCampaign(
    String institutionSlug,
    String campaignSlug,
  );
  Future<List<CandidateApplication>> mine();
  Future<CandidateDetail> candidateDetail(String id);
}

class CandidateFields {
  const CandidateFields({
    required this.givenNames,
    required this.familyName,
    this.birthDate,
    this.nationality,
    this.email,
    this.phone,
    this.city,
    this.address,
    this.countryCode,
    this.gender,
  });
  final String givenNames, familyName;
  final String? birthDate,
      nationality,
      email,
      phone,
      city,
      address,
      countryCode,
      gender;
}

class CandidateUpload {
  const CandidateUpload({
    required this.id,
    required this.chunks,
    required this.totalBytes,
    required this.received,
    this.completed = false,
  });
  final String id;
  final int chunks, totalBytes;
  final Set<int> received;
  final bool completed;
}

abstract interface class CandidateAdmissionCommands {
  Future<CandidateApplication> createApplication(
    String campaignId,
    CandidateFields fields,
  );
  Future<CandidateApplication> updateApplication(
    String id,
    int version,
    CandidateFields fields,
  );
  Future<void> consent(
    String id,
    String kind,
    String policyVersion,
    String evidence,
  );
  Future<CandidateUpload> beginUpload(
    String id,
    String requirement,
    String name,
    String mime,
    Uint8List data,
    int chunks,
  );
  Future<CandidateUpload> uploadStatus(String id, String uploadId);
  Future<void> uploadChunk(
    String id,
    String uploadId,
    int index,
    Uint8List data,
  );
  Future<void> finishUpload(String id, String uploadId);
  Future<void> deleteDocument(String id, String documentId);
  Future<void> submit(String id, int version);
  Future<void> withdraw(String id, int version);
}

class AdmissionFailure implements Exception {
  const AdmissionFailure(this.kind);
  final String kind;
  String get message => switch (kind) {
        'forbidden' => 'Accès refusé. Vos droits ou votre session ont changé.',
        'network' =>
          'Connexion indisponible. Aucun nouvel état officiel n’est confirmé. Reconnectez-vous puis actualisez.',
        'conflict' => 'Le dossier a changé. Actualisez avant de recommencer.',
        'application_incomplete' =>
          'Complétez les informations et toutes les pièces obligatoires.',
        'application_consents_required' =>
          'Lisez et acceptez les deux déclarations avant de soumettre.',
        'application_campaign_not_open' =>
          'Cette campagne ne reçoit plus de candidatures.',
        'application_document_type_not_allowed' ||
        'application_document_signature_mismatch' =>
          'Le format de la pièce n’est pas accepté.',
        'application_document_size_invalid' =>
          'La pièce doit faire au maximum 12 Mo et ne pas être vide.',
        _ =>
          'L’opération a été refusée. Actualisez et vérifiez les informations.',
      };
}
