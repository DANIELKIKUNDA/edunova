/// Version name of this build, sent to the API when a device registers for
/// cloud sync. Keep it equal to the `version:` name in pubspec.yaml; the
/// release contract test (services/api/tests/test_release_versions_aligned.py)
/// fails when the API, the mobile app and the admin app disagree.
const String eduNovaAppVersion = '0.58.0';
