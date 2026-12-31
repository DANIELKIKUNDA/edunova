import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:edunova/src/features/admissions/application/admission_ports.dart';
import 'package:edunova/src/features/admissions/application/resume_candidate_upload.dart';

class _Transport implements CandidateAdmissionCommands {
  final received = <int>{};
  var begins = 0, finishes = 0;
  bool drop = true;
  late int totalBytes, chunks;
  @override
  Future<CandidateUpload> beginUpload(String id, String requirement,
      String name, String mime, Uint8List data, int count) async {
    begins++;
    totalBytes = data.length;
    chunks = count;
    return CandidateUpload(
        id: 'upload', chunks: chunks, totalBytes: totalBytes, received: {});
  }

  @override
  Future<CandidateUpload> uploadStatus(String id, String uploadId) async =>
      CandidateUpload(
          id: uploadId,
          chunks: chunks,
          totalBytes: totalBytes,
          received: {...received},
          completed: finishes > 0);
  @override
  Future<void> uploadChunk(
      String id, String uploadId, int index, Uint8List data) async {
    expect(received.add(index), isTrue,
        reason: 'an acknowledged chunk must not be replayed');
    if (index == 0 && drop) {
      drop = false;
      throw const AdmissionFailure('network');
    }
  }

  @override
  Future<void> finishUpload(String id, String uploadId) async {
    finishes++;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  test('Lost acknowledgement: reread server status, do not duplicate a chunk',
      () async {
    final transport = _Transport();
    final upload = ResumeCandidateUpload(
        applicationId: 'candidate',
        requirement: 'PDF',
        name: 'test.pdf',
        mime: 'application/pdf',
        bytes: Uint8List(600000));
    await expectLater(
        upload.run(transport, (_, __) {}), throwsA(isA<AdmissionFailure>()));
    await upload.run(transport, (_, __) {});
    expect(transport.begins, 1);
    expect(transport.received, {0, 1});
    expect(transport.finishes, 1);
    await upload.run(transport, (_, __) {});
    expect(transport.finishes, 1);
    upload.cancel();
    await expectLater(
        upload.run(transport, (_, __) {}), throwsA(isA<AdmissionFailure>()));
  });
}
