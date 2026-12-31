/// The work waiting for a member. A subject they may not treat is absent.
class WorkStudent {
  const WorkStudent(this.id, this.name, {this.matricule, this.cohort});
  final String id, name;
  final String? matricule, cohort;
}

enum RequestStep { fresh, inReview, waitingStudent, toPrepare }

class DeskRequest {
  const DeskRequest(
      {required this.id,
      required this.kind,
      required this.subject,
      required this.step,
      required this.version,
      required this.createdAt,
      this.details = '',
      this.note,
      this.student});
  final String id, kind, subject, details, createdAt;
  final RequestStep step;
  final int version;
  final String? note;
  final WorkStudent? student;

  /// A request ends with an official document, or with a simple answer.
  bool get endsWithDocument =>
      const {'attestation', 'transcript', 'diploma', 'certificate'}
          .contains(kind);

  /// A duplicate must name the document it replaces: not possible here yet.
  bool get endsWithAnswer =>
      const {'admin_correction', 'appeal', 'other'}.contains(kind);
}

class RequestCounts {
  const RequestCounts(
      {this.fresh = 0,
      this.inReview = 0,
      this.waitingStudent = 0,
      this.toPrepare = 0});
  final int fresh, inReview, waitingStudent, toPrepare;

  /// What the staff can move forward without waiting for anybody.
  int get toTreat => fresh + inReview + toPrepare;
  int of(RequestStep step) => switch (step) {
        RequestStep.fresh => fresh,
        RequestStep.inReview => inReview,
        RequestStep.waitingStudent => waitingStudent,
        RequestStep.toPrepare => toPrepare,
      };
}

class RequestQueue {
  const RequestQueue(this.counts, this.items);
  final RequestCounts counts;
  final List<DeskRequest> items;
}

class AdmissionWork {
  const AdmissionWork(this.toCheck, this.toDecide, this.oldestDays);
  final int toCheck, toDecide;
  final int? oldestDays;
}

class CohortRegistrations {
  const CohortRegistrations(this.name, this.students, this.registered);
  final String name;
  final int students, registered;
  double get ratio => students == 0 ? 1 : registered / students;
}

class RegistrationWork {
  const RegistrationWork(this.missing, this.cohorts);
  final int missing;
  final List<CohortRegistrations> cohorts;
}

class ContactStudent {
  const ContactStudent(this.student, this.category, this.reason,
      {this.urgent = false});
  final WorkStudent student;
  final String category, reason;
  final bool urgent;
}

class FollowUpWork {
  const FollowUpWork(this.students, this.items);
  final int students;
  final List<ContactStudent> items;
}

class DayOfWork {
  const DayOfWork(
      {this.admissions, this.requests, this.registrations, this.followUp});
  final AdmissionWork? admissions;
  final RequestQueue? requests;
  final RegistrationWork? registrations;
  final FollowUpWork? followUp;

  static const permissions = {
    'admissions.view',
    'requests.view',
    'records.view',
    'success.view'
  };
}
