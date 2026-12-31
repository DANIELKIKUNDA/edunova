import 'dart:typed_data';
import 'admission_ports.dart';

/// Upload checkpoint exists only in RAM, scoped to the selected dossier and
/// file. Re-read server chunk status before sending; never queue an official
/// submission or replay it automatically.
class ResumeCandidateUpload {
  ResumeCandidateUpload(
      {required this.applicationId,
      required this.requirement,
      required this.name,
      required this.mime,
      required this.bytes});
  final String applicationId, requirement, name, mime;
  final Uint8List bytes;
  String? uploadId;
  bool _cancelled = false;
  static const chunkBytes = 512 * 1024;
  void cancel() {
    _cancelled = true;
    bytes.fillRange(0, bytes.length, 0);
  }

  void _ensureActive() {
    if (_cancelled) throw const AdmissionFailure('forbidden');
  }

  Future<void> run(CandidateAdmissionCommands commands,
      void Function(int, int) progress) async {
    _ensureActive();
    if (bytes.isEmpty || bytes.length > 12 * 1024 * 1024) {
      throw const AdmissionFailure('application_document_size_invalid');
    }
    final count = (bytes.length + chunkBytes - 1) ~/ chunkBytes;
    final remote = uploadId == null
        ? await commands.beginUpload(
            applicationId, requirement, name, mime, bytes, count)
        : await commands.uploadStatus(applicationId, uploadId!);
    _ensureActive();
    uploadId = remote.id;
    if (remote.chunks != count || remote.totalBytes != bytes.length) {
      throw const AdmissionFailure('conflict');
    }
    if (remote.completed) return;
    var done = remote.received.length;
    progress(done, count);
    for (var i = 0; i < count; i++) {
      _ensureActive();
      if (remote.received.contains(i)) continue;
      final end = (i + 1) * chunkBytes > bytes.length
          ? bytes.length
          : (i + 1) * chunkBytes;
      await commands.uploadChunk(applicationId, remote.id, i,
          Uint8List.sublistView(bytes, i * chunkBytes, end));
      _ensureActive();
      progress(++done, count);
    }
    await commands.finishUpload(applicationId, remote.id);
    _ensureActive();
  }
}
