"""Generator tests use small synthetic static build fixtures (no real content)."""
import base64
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from finalize_offline_shell import finalize, REQUIRED, TOKEN


class FinalizerTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.build = self.root / "web"
        for name in REQUIRED:
            target = self.build / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"public-static-" + name.encode())
        (self.build / "flutter_bootstrap.js").write_text(
            '_flutter.buildConfig = {"useLocalCanvasKit":true,"builds":'
            '[{"compileTarget":"dart2js","renderer":"canvaskit"}]};\n'
            "_flutter.loader.load({config: {canvasKitVariant: 'full'}});"
        )
        (self.build / "index.html").write_text("navigator.serviceWorker.register('sw.js')")
        # StandardMessageCodec map {} (13, 0) for this minimal fixture.
        manifest = bytes([13, 0])
        (self.build / "assets/AssetManifest.bin").write_bytes(manifest)
        (self.build / "assets/AssetManifest.bin.json").write_text(json.dumps(base64.b64encode(manifest).decode()))
        (self.build / "assets/FontManifest.json").write_text("[]")
        (self.build / "manifest.json").write_text('{"icons":[{"src":"icons/Icon-192.png"}]}')
        self.template = self.root / "worker.js"
        self.template.write_text("const manifest = " + TOKEN + ";")

    def test_repeatable_hashes_and_scope_of_assets(self):
        for name in ["v1/student.json", "private-token.json", "assets/private-token.json", "assets/example.pdf",
                     "main.dart.js.map", "canvaskit/skwasm.wasm", "canvaskit/webparagraph/canvaskit.wasm",
                     "assets/packages/pdfrx/assets/pdfium.wasm"]:
            target = self.build / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("excluded")
        first = finalize(self.build, self.template)
        self.assertEqual({f["path"] for f in first["files"]}, REQUIRED)
        self.assertEqual(first, finalize(self.build, self.template))
        for file in first["files"]:
            self.assertEqual(file["sha256"], hashlib.sha256((self.build / file["path"]).read_bytes()).hexdigest())
        (self.build / "version.json").write_text("new release")
        self.assertNotEqual(first["version"], finalize(self.build, self.template)["version"])

    def test_only_declared_variant_and_font_are_selected(self):
        def string(value):
            body = value.encode()
            return bytes([7, len(body)]) + body
        asset = "branding/public.png"
        manifest = bytes([13, 1]) + string(asset) + bytes([12, 1, 13, 1]) + string("asset") + string(asset)
        (self.build / "assets/AssetManifest.bin").write_bytes(manifest)
        (self.build / "assets/AssetManifest.bin.json").write_text(json.dumps(base64.b64encode(manifest).decode()))
        (self.build / "assets/branding").mkdir()
        (self.build / "assets/branding/public.png").write_bytes(b"public")
        (self.build / "assets/branding/private-token.json").write_text("excluded")
        (self.build / "assets/FontManifest.json").write_text(json.dumps([{"fonts": [{"asset": "fonts/local.ttf"}]}]))
        (self.build / "assets/fonts").mkdir()
        (self.build / "assets/fonts/local.ttf").write_bytes(b"font")
        files = {entry["path"] for entry in finalize(self.build, self.template)["files"]}
        self.assertEqual(files, REQUIRED | {"assets/branding/public.png", "assets/fonts/local.ttf"})
        (self.build / "assets/AssetManifest.bin.json").write_text(json.dumps("AAAA"))
        with self.assertRaisesRegex(ValueError, "differ"):
            finalize(self.build, self.template)

    def test_failed_input_does_not_replace_previous_worker(self):
        finalize(self.build, self.template)
        installed = (self.build / "sw.js").read_bytes()
        (self.build / "drift_worker.js").unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            finalize(self.build, self.template)
        self.assertEqual(installed, (self.build / "sw.js").read_bytes())

    def test_flutter_dry_run_empty_descriptor_is_not_a_renderer(self):
        path = self.build / "flutter_bootstrap.js"
        original = path.read_text()
        path.write_text(original.replace('[{"compileTarget"', '[{},{"compileTarget"'))
        self.assertTrue(finalize(self.build, self.template)["files"])
        # Only the SDK's exact empty dry-run placeholder is harmless.
        for descriptor in ['{}', '{"renderer":"skwasm","compileTarget":"dart2wasm"}',
                           '{"renderer":"canvaskit"}']:
            candidate = ('[' + descriptor + ']') if descriptor == '{}' else (
                '[{"compileTarget":"dart2js","renderer":"canvaskit"},' + descriptor + ']')
            path.write_text(original.replace('[{"compileTarget":"dart2js","renderer":"canvaskit"}]', candidate))
            with self.assertRaisesRegex(ValueError, "Unsupported shell renderer"):
                finalize(self.build, self.template)

    def test_requires_local_canvas_and_our_bootstrap(self):
        path = self.build / "flutter_bootstrap.js"
        text = path.read_text()
        path.write_text(text.replace("true", "false"))
        with self.assertRaisesRegex(ValueError, "no-web-resources-cdn"):
            finalize(self.build, self.template)
        path.write_text(text.replace("canvasKitVariant: 'full'", "serviceWorkerSettings: {}"))
        with self.assertRaisesRegex(ValueError, "bootstrap"):
            finalize(self.build, self.template)


if __name__ == "__main__":
    unittest.main()
