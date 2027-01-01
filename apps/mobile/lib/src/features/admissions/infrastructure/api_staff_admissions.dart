import 'dart:typed_data';
import 'package:dio/dio.dart';
import '../application/admission_ports.dart';
import '../application/staff_admission_ports.dart';
import '../domain/admission_models.dart';
import '../domain/staff_admission_models.dart';
import 'api_candidate_admissions.dart';

class ApiStaffAdmissions
    implements StaffAdmissionQueries, StaffAdmissionCommands {
  const ApiStaffAdmissions(this.transport);
  final AdmissionTransport transport;
  String _id(String id) => AdmissionTransport.id(id);
  String _catalog(String i) =>
      '/v1/admissions-catalog/institutions/${_id(i)}/campaigns';
  String _center(String i) => '/v1/admission-center/institutions/${_id(i)}';
  String _records(String i) =>
      '/v1/student-records/institutions/${_id(i)}/students';
  String _campus(String i) => '/v1/campus/institutions/${_id(i)}';
  Future<Json> _map(String path) async =>
      jsonMap(await transport.call('GET', path));
  Future<List<Json>> _rows(String path, {Map<String, Object>? params}) async =>
      jsonRows(await transport.call('GET', path, params: params));
  Future<void> _write(String method, String path,
      {Json? body, Map<String, Object>? params}) async {
    await transport.call(method, path, body: body, params: params);
  }

  Map<String, Object> _version(int version) => {'expected_version': version};
  String _review(String i, String r) => '${_center(i)}/reviews/${_id(r)}';
  String _student(String i, String s) => '${_records(i)}/${_id(s)}';
  ReviewSummary _reviewSummary(Json x) => ReviewSummary(
      id: textValue(x, 'id'),
      state: textValue(x, 'state'),
      version: x['row_version'] as int,
      assignedTo: optionalText(x, 'assigned_to'),
      reason: optionalText(x, 'decision_reason'));
  StudentSummary _summary(Json x) => StudentSummary(
      id: textValue(x, 'id'),
      matricule: textValue(x, 'matricule'),
      givenNames: textValue(x, 'given_names'),
      familyName: textValue(x, 'family_name'),
      state: textValue(x, 'state'),
      programId: textValue(x, 'program_unit_id'),
      cohortId: textValue(x, 'cohort_id'));
  ReviewEvent _event(Json x) => ReviewEvent(
      (x['event_type'] ?? x['action_type']) as String,
      optionalText(x, 'to_state'),
      textValue(x, 'created_at'),
      (x['note'] ?? x['reason']) as String?);
  @override
  Future<List<AdmissionCampaign>> campaigns(String institution) async =>
      (await _rows(_catalog(institution)))
          .map(campaignFrom)
          .toList(growable: false);
  @override
  Future<CampaignDetail> campaign(String institution, String id) async {
    final x = await _map('${_catalog(institution)}/${_id(id)}');
    return CampaignDetail(
        campaignFrom(jsonMap(x['campaign'])),
        jsonRows(x['requirements'])
            .map(requirementFrom)
            .toList(growable: false));
  }

  @override
  Future<List<CurriculumChoice>> curricula(String institution) async {
    final programs = {
      for (final u in await _rows('${_campus(institution)}/units'))
        textValue(u, 'id'): textValue(u, 'name')
    };
    final years = {
      for (final u in await _rows('${_campus(institution)}/periods'))
        textValue(u, 'id'): textValue(u, 'name')
    };
    final rows =
        await _rows('/v1/academic/institutions/${_id(institution)}/curricula');
    return rows.where((x) => x['state'] == 'published').map((x) {
      final p = textValue(x, 'program_unit_id'),
          y = textValue(x, 'effective_academic_year_id');
      return CurriculumChoice(textValue(x, 'id'), p, y,
          '${programs[p] ?? 'Filière'} · ${years[y] ?? 'Année'} · ${textValue(x, 'title')} v${x['version']}');
    }).toList(growable: false);
  }

  Json _draft(CampaignDraft d) => {
        'slug': d.slug,
        'title': d.title,
        'summary': d.summary,
        'instructions': d.instructions,
        'opens_at': d.opensAt,
        'closes_at': d.closesAt,
        'capacity': d.capacity,
        'application_fee_minor': d.feeMinor,
        'currency': d.currency,
        'contact_email': d.contactEmail,
        'study_mode': d.studyMode,
        'campus_label': d.campusLabel,
        'intake_label': d.intakeLabel,
        'eligibility_summary': d.eligibilitySummary
      };
  @override
  Future<AdmissionCampaign> createCampaign(
          String institution, CampaignDraft draft) async =>
      campaignFrom(
          jsonMap(await transport.call('POST', _catalog(institution), body: {
        ..._draft(draft),
        'program_unit_id': draft.curriculum.programId,
        'academic_year_id': draft.curriculum.yearId,
        'curriculum_id': draft.curriculum.id
      })));
  @override
  Future<void> editCampaign(String institution, AdmissionCampaign campaign,
          CampaignDraft draft) =>
      _write('PATCH', '${_catalog(institution)}/${_id(campaign.id)}',
          body: _draft(draft), params: _version(campaign.version));
  @override
  Future<void> addRequirement(String institution, String campaignId,
          AdmissionRequirement requirement) =>
      _write('POST', '${_catalog(institution)}/${_id(campaignId)}/requirements',
          body: {
            'code': requirement.code,
            'label': requirement.label,
            'description': requirement.description,
            'required': requirement.required,
            'document_required': requirement.documentRequired
          });
  @override
  Future<void> removeRequirement(
          String institution, String campaignId, String requirementId) =>
      _write('DELETE',
          '${_catalog(institution)}/${_id(campaignId)}/requirements/${_id(requirementId)}');
  @override
  Future<CampaignValidation> validate(
      String institution, String campaignId) async {
    final x =
        await _map('${_catalog(institution)}/${_id(campaignId)}/validate');
    return CampaignValidation(
        x['publishable'] == true,
        jsonRows(x['issues'])
            .map((x) =>
                '${x['severity']} : ${x['code'] ?? x['message'] ?? 'Contrôle'}')
            .toList(growable: false));
  }

  @override
  Future<void> transitionCampaign(
          String institution, AdmissionCampaign campaign, String action) =>
      _write(
          'POST', '${_catalog(institution)}/${_id(campaign.id)}/${_id(action)}',
          params: _version(campaign.version));
  @override
  Future<List<AdmissionQueueItem>> queue(String institution) async =>
      (await _rows('${_center(institution)}/applications')).map((x) {
        final a = jsonMap(x['application']), c = jsonMap(x['campaign']);
        return AdmissionQueueItem(
            applicationId: textValue(a, 'id'),
            name: '${a['family_name']} ${a['given_names']}',
            campaignId: textValue(c, 'id'),
            programId: textValue(c, 'program_unit_id'),
            title: textValue(c, 'title'),
            review: x['review'] == null
                ? null
                : _reviewSummary(jsonMap(x['review'])));
      }).toList(growable: false);
  @override
  Future<ReviewWork> review(String institution, String reviewId) async {
    final x = await _map(_review(institution, reviewId)),
        r = _reviewSummary(jsonMap(x['review'])),
        c = jsonMap(x['campaign']);
    final a = x['application'] == null ? null : jsonMap(x['application']);
    final reviews = {
      for (final review in jsonRows(x['document_reviews']))
        textValue(review, 'document_id'): review
    };
    final detail = AdmissionReviewDetail(
        review: r,
        campaignId: textValue(c, 'id'),
        programId: textValue(c, 'program_unit_id'),
        yearId: textValue(c, 'academic_year_id'),
        curriculumId: textValue(c, 'curriculum_id'),
        title: textValue(c, 'title'),
        documents: jsonRows(x['documents'])
            .map((d) => documentFrom(d, review: reviews[d['id']]))
            .toList(growable: false),
        name: a == null ? null : '${a['family_name']} ${a['given_names']}',
        birthDate: a?['birth_date'] as String?,
        nationality: a?['nationality_code'] as String?,
        email: a?['email'] as String?,
        phone: a?['phone_number'] as String?,
        city: a?['city'] as String?);
    final timeline = (await _rows('${_review(institution, reviewId)}/timeline'))
        .map(_event)
        .toList(growable: false);
    return ReviewWork(detail, timeline,
        await eligibleMembers(institution, detail.campaignId));
  }

  @override
  Future<PrivateDocument> document(
      String institution, String reviewId, CandidateDocument doc) async {
    final result = await transport.call('GET',
        '${_review(institution, reviewId)}/documents/${_id(doc.id)}/content',
        responseType: ResponseType.bytes);
    return PrivateDocument(doc.name, doc.contentType,
        Uint8List.fromList(List<int>.from(result as List)));
  }

  @override
  Future<List<StaffChoice>> eligibleMembers(
          String institution, String campaignId,
          {bool committee = false}) async =>
      (await _rows(
              '${_center(institution)}/campaigns/${_id(campaignId)}/eligible-members',
              params: {
            'committee': committee
          }))
          .map((x) => StaffChoice(
              textValue(x, 'account_id'),
              optionalText(x, 'display_name') ??
                  'Membre ${textValue(x, 'account_id').substring(0, 6)}',
              textValue(x, 'role')))
          .toList(growable: false);
  @override
  Future<ReviewSummary> intake(
          String institution, String applicationId) async =>
      _reviewSummary(jsonMap(await transport.call('POST',
          '${_center(institution)}/applications/${_id(applicationId)}/intake')));
  @override
  Future<void> assign(
          String institution, ReviewSummary review, String assignee) =>
      _write('POST', '${_review(institution, review.id)}/assign',
          body: {'assignee': assignee, ..._version(review.version)});
  @override
  Future<void> reviewDocument(String institution, ReviewSummary review,
          String documentId, String state, String? note) =>
      _write('PUT',
          '${_review(institution, review.id)}/documents/${_id(documentId)}',
          body: {'state': state, 'note': note});
  @override
  Future<void> complete(String institution, ReviewSummary review) =>
      _write('POST', '${_review(institution, review.id)}/complete',
          body: _version(review.version));
  @override
  Future<void> requestCorrection(
          String institution, ReviewSummary review, String reason) =>
      _write('POST', '${_review(institution, review.id)}/request-correction',
          body: {..._version(review.version), 'reason': reason});
  @override
  Future<void> decide(String institution, ReviewSummary review, String state,
          String? reason) =>
      _write('POST', '${_review(institution, review.id)}/decision', body: {
        ..._version(review.version),
        'decision': state,
        'reason': reason
      });
  @override
  Future<List<CommitteeCardData>> committees(String institution) async =>
      (await _rows('${_center(institution)}/committees'))
          .map((x) => CommitteeCardData(
              textValue(x, 'id'),
              textValue(x, 'name'),
              textValue(x, 'campaign_title'),
              x['quorum'] as int,
              x['can_vote'] == true,
              jsonRows(x['cases'])
                  .map((v) => CommitteeCase(
                      textValue(v, 'review_id'),
                      '${v['family_name']} ${v['given_names']}',
                      textValue(v, 'state')))
                  .toList(growable: false)))
          .toList(growable: false);
  @override
  Future<CommitteeTally> tally(
      String institution, String committeeId, String reviewId) async {
    final x = await _map(
        '${_center(institution)}/committees/${_id(committeeId)}/reviews/${_id(reviewId)}/tally');
    return CommitteeTally(x['votes_cast'] as int, x['quorum'] as int,
        x['quorum_met'] == true, Map<String, int>.from(x['counts'] as Map));
  }

  @override
  Future<void> createCommittee(String institution, String campaignId,
          String name, String chair, List<String> members, int quorum) =>
      _write('POST', '${_center(institution)}/committees', body: {
        'campaign_id': campaignId,
        'name': name,
        'chair_account_id': chair,
        'members': members,
        'quorum': quorum
      });
  @override
  Future<void> vote(String institution, String committeeId, String reviewId,
          String recommendation, String? note) =>
      _write('POST',
          '${_center(institution)}/committees/${_id(committeeId)}/reviews/${_id(reviewId)}/vote',
          body: {'recommendation': recommendation, 'note': note});
  @override
  Future<List<CohortChoice>> cohorts(String institution) async {
    final years = {
      for (final u in await _rows('${_campus(institution)}/periods'))
        textValue(u, 'id'): textValue(u, 'name')
    };
    return (await _rows('${_campus(institution)}/cohorts'))
        .where((x) => x['active'] == true)
        .map((x) => CohortChoice(
            textValue(x, 'id'),
            textValue(x, 'program_unit_id'),
            textValue(x, 'academic_period_id'),
            '${x['name']} · ${years[x['academic_period_id']] ?? 'Année'}'))
        .toList(growable: false);
  }

  @override
  Future<StudentSummary> matriculate(
          String institution, String reviewId, String cohortId) async =>
      _summary(jsonMap(await transport.call('POST', _records(institution),
          body: {'review_id': reviewId, 'cohort_id': cohortId})));
  @override
  Future<List<StudentSummary>> students(String institution) async =>
      (await _rows(_records(institution)))
          .map(_summary)
          .toList(growable: false);
  StudentDossier _dossier(Json x) {
    final s = jsonMap(x['student']);
    return StudentDossier(
        _summary(s),
        s['row_version'] as int,
        optionalText(s, 'birth_date'),
        optionalText(s, 'nationality_code'),
        optionalText(s, 'email'),
        optionalText(s, 'phone_number'),
        jsonRows(x['registrations'])
            .map((r) => RegistrationSummary(
                textValue(r, 'id'),
                textValue(r, 'academic_year_id'),
                textValue(r, 'cohort_id'),
                textValue(r, 'state'),
                r['row_version'] as int,
                textValue(r, 'registered_at'),
                List<String>.from(r['allowed_transitions'] ?? []),
                yearName: optionalText(r, 'academic_year_name'),
                cohortName: optionalText(r, 'cohort_name'),
                cohortLevel: optionalText(r, 'cohort_level'),
                cycle: r['cycle'] as int? ?? 1))
            .toList(growable: false),
        jsonRows(x['courses'])
            .map((c) => RegisteredCourse(
                textValue(c, 'registration_id'),
                textValue(c, 'course_title'),
                c['semester'] as int,
                textValue(c, 'state')))
            .toList(growable: false),
        jsonRows(x['events']).map(_event).toList(growable: false),
        jsonRows(x['administrative_history'])
            .map(_event)
            .toList(growable: false),
        List<String>.from(s['allowed_transitions'] ?? []),
        awaitsOwner: x['awaits_owner'] == true);
  }

  @override
  Future<StudentDossier> dossier(String institution, String studentId) async =>
      _dossier(await _map(_student(institution, studentId)));
  @override
  Future<StudentDossier> myDossier(String institution) async =>
      _dossier(await _map('${_records(institution)}/me'));
  @override
  Future<void> correctIdentity(String institution, StudentDossier dossier,
          CandidateFields fields, String reason) =>
      _write('POST',
          '${_student(institution, dossier.student.id)}/identity-corrections',
          body: {
            ..._version(dossier.version),
            'reason': reason,
            'given_names': fields.givenNames,
            'family_name': fields.familyName,
            'birth_date': fields.birthDate,
            'nationality_code': fields.nationality,
            'email': fields.email,
            'phone_number': fields.phone
          });
  @override
  Future<void> studentState(String institution, StudentDossier dossier,
          String state, String reason) =>
      _write('POST', '${_student(institution, dossier.student.id)}/state',
          body: {..._version(dossier.version), 'state': state, 'note': reason});
  @override
  Future<void> registerYear(
          String institution, String studentId, String cohortId,
          {String? reason}) =>
      _write('POST', '${_student(institution, studentId)}/registrations',
          body: {
            'cohort_id': cohortId,
            if (reason != null) 'reason': reason
          });
  @override
  Future<void> registrationState(String institution, String studentId,
          RegistrationSummary registration, String state, String reason) =>
      _write('POST',
          '${_student(institution, studentId)}/registrations/${_id(registration.id)}/state',
          body: {
            ..._version(registration.version),
            'state': state,
            'reason': reason
          });
}
