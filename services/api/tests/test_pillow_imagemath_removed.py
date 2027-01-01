"""CVE-2026-137940: the production image ships without PIL.ImageMath."""
from pathlib import Path

API = Path(__file__).parents[1]


def test_application_never_uses_imagemath():
    users = [str(p.relative_to(API)) for p in (API / "app").rglob("*.py")
             if "ImageMath" in p.read_text(encoding="utf-8")]
    assert users == []


def test_image_removes_the_vulnerable_module():
    dockerfile = (API / "Dockerfile").read_text()
    assert '"$PIL_DIR"/ImageMath.py "$PIL_DIR"/_imagingmath*.so' in dockerfile
