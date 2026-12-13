"""One release number for the API, the student app and the administration app.

Before the pilot the three components carried unrelated numbers (API 0.52.7,
mobile 0.53.0, admin 0.52.3) and the app announced 0.11.0 to the sync API,
which made support and device diagnostics misleading.
"""
from pathlib import Path
import re

from app.version import __version__

ROOT = Path(__file__).resolve().parents[3]


def _pubspec_version(app: str) -> tuple[str, int]:
    text = (ROOT / 'apps' / app / 'pubspec.yaml').read_text(encoding='utf-8')
    match = re.search(r'^version:\s*(\d+\.\d+\.\d+)\+(\d+)\s*$', text, re.M)
    assert match, f'apps/{app}/pubspec.yaml has no name+build version'
    return match[1], int(match[2])


def test_api_mobile_and_admin_share_one_release_number():
    mobile, _ = _pubspec_version('mobile')
    admin, _ = _pubspec_version('admin')
    assert mobile == admin == __version__


def test_mobile_reports_its_real_version_to_sync():
    source = (ROOT / 'apps/mobile/lib/src/core/app_version.dart').read_text(encoding='utf-8')
    assert f"eduNovaAppVersion = '{__version__}'" in source
    providers = (ROOT / 'apps/mobile/lib/src/core/di/providers.dart').read_text(encoding='utf-8')
    assert 'appVersion: eduNovaAppVersion' in providers


def test_android_identity_is_not_the_flutter_template():
    for app in ('mobile', 'admin'):
        gradle = (ROOT / 'apps' / app / 'android/app/build.gradle.kts').read_text(encoding='utf-8')
        assert 'com.example' not in gradle
        assert 'applicationId = "tech.volcano.edunova' in gradle
        assert 'EDUNOVA_REQUIRE_RELEASE_SIGNING' in gradle


def test_android_build_number_can_be_uploaded_after_previous_builds():
    # Play Store version codes must only grow: 18000 (mobile) and 17003 (admin) were used.
    assert _pubspec_version('mobile')[1] > 18000
    assert _pubspec_version('admin')[1] > 17003


def test_release_apps_may_reach_the_api():
    # The Flutter template declares INTERNET only for debug/profile builds.
    for app in ('mobile', 'admin'):
        manifest = (ROOT / 'apps' / app / 'android/app/src/main/AndroidManifest.xml').read_text(encoding='utf-8')
        assert 'android.permission.INTERNET' in manifest
