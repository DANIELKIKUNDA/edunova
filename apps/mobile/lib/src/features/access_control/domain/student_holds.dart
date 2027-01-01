import 'access_settings.dart';

class StudentHold {
  const StudentHold(this.id, this.reason, this.processes,
      {required this.active, this.expiresOn, this.releaseNote});
  final String id, reason;
  final List<String> processes;
  final bool active;
  final String? expiresOn, releaseNote;
}

class StudentWaiver {
  const StudentWaiver(this.reason, this.processes, this.until,
      {required this.active});
  final String reason, until;
  final List<String> processes;
  final bool active;
}

/// What stops one student now, whatever set it: a rule or a person.
class StudentSituation {
  const StudentSituation(this.label, this.stops, this.waived);
  final String label;
  final List<String> stops, waived;
}

class StudentHolds {
  const StudentHolds(
      {required this.situations,
      required this.placed,
      required this.waivers,
      required this.processes});
  final List<StudentSituation> situations;
  final List<StudentHold> placed;
  final List<StudentWaiver> waivers;
  final List<AccessChoice> processes;

  String labels(List<String> codes) => [
        for (final p in processes)
          if (codes.contains(p.code)) p.label
      ].join('\n');
}
