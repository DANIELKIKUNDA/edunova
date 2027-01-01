#!/usr/bin/env python3
"""Finalize a release web build with a versioned, verified public asset cache.

Do not run this on a deployment directory with user uploads or API data.
Flutter's own worker is retired, and is never registered by our bootstrap.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct

TOKEN = "/* EDUNOVA_STATIC_MANIFEST */ null"
ROOT_FILES = frozenset({
    "index.html", "offline.html", "favicon.png", "manifest.json", "version.json",
    "flutter.js", "flutter_bootstrap.js", "main.dart.js",
    "drift_worker.js", "sqlite3.wasm",
})
REQUIRED = ROOT_FILES | {
    "assets/AssetManifest.bin", "assets/AssetManifest.bin.json",
    "assets/FontManifest.json", "canvaskit/canvaskit.js", "canvaskit/canvaskit.wasm",
    "assets/shaders/stretch_effect.frag", "assets/shaders/ink_sparkle.frag",
    "assets/NOTICES", "icons/Icon-192.png",
}
ASSET_EXTENSIONS = frozenset({
    ".bin", ".json", ".js", ".wasm", ".ttf", ".otf", ".woff", ".woff2",
    ".png", ".jpg", ".jpeg", ".webp", ".svg", ".frag", ".vert", ".ico", ".txt",
})
PATH_PATTERN = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*")
MAX_SHELL_BYTES = 70 * 1024**2


class AssetManifestReader:
    """The Flutter StandardMessageCodec subset used in AssetManifest.bin.

    Only strings, primitive metadata, lists and maps are accepted; unknown
    codecs/shape changes fail closed rather than accidentally broadening the
    cache. Flutter web ships the same manifest base64-encoded in a JSON string.
    """
    def __init__(self, body: bytes):
        self.body = body
        self.pos = 0

    def take(self, size: int) -> bytes:
        if size < 0 or self.pos + size > len(self.body):
            raise ValueError("Truncated Flutter asset manifest")
        data = self.body[self.pos:self.pos + size]
        self.pos += size
        return data

    def number(self, fmt: str):
        return struct.unpack("<" + fmt, self.take(struct.calcsize(fmt)))[0]

    def size(self) -> int:
        value = self.number("B")
        if value == 254:
            return self.number("H")
        if value == 255:
            return self.number("I")
        return value

    def read(self, depth: int = 0):
        if depth > 20:
            raise ValueError("Unexpectedly nested Flutter asset manifest")
        kind = self.number("B")
        if kind == 0:
            return None
        if kind in (1, 2):
            return kind == 1
        if kind in (3, 4, 6):
            if kind == 6:
                self.take((-self.pos) % 8)
            return self.number({3: "i", 4: "q", 6: "d"}[kind])
        if kind == 7:
            return self.take(self.size()).decode("utf-8")
        if kind in (12, 13):
            size = self.size()
            if size > len(self.body):
                raise ValueError("Invalid Flutter asset manifest length")
            if kind == 12:
                return [self.read(depth + 1) for _ in range(size)]
            result = {}
            for _ in range(size):
                key, value = self.read(depth + 1), self.read(depth + 1)
                if not isinstance(key, str) or key in result:
                    raise ValueError("Invalid Flutter asset manifest key")
                result[key] = value
            return result
        raise ValueError(f"Unsupported Flutter asset manifest codec {kind}")


def expected_assets(build: Path) -> set[str]:
    # Enumerate the actual Flutter declarations instead of caching every file
    # someone might copy into build/web/assets or a hosting directory.
    body = (build / "assets/AssetManifest.bin").read_bytes()
    encoded = json.loads((build / "assets/AssetManifest.bin.json").read_text(encoding="utf-8"))
    if not isinstance(encoded, str) or base64.b64decode(encoded, validate=True) != body:
        raise ValueError("Flutter binary and web asset manifests differ")
    reader = AssetManifestReader(body)
    manifest = reader.read()
    if reader.pos != len(body) or not isinstance(manifest, dict):
        raise ValueError("Invalid Flutter asset manifest shape")
    expected = set(REQUIRED)

    def declare(asset: str) -> None:
        if not isinstance(asset, str) or not PATH_PATTERN.fullmatch(asset):
            raise ValueError("Unsafe declared asset")
        # PDFium is an optional renderer, not a shell startup requirement or
        # a certified offline web PDF reader. Never preload course documents.
        if asset.startswith("packages/pdfrx/") or Path(asset).suffix not in ASSET_EXTENSIONS:
            return
        expected.add("assets/" + asset)

    for logical_path, variants in manifest.items():
        if not isinstance(logical_path, str) or not isinstance(variants, list):
            raise ValueError("Invalid Flutter asset variants")
        for variant in variants:
            if not isinstance(variant, dict) or "asset" not in variant:
                raise ValueError("Invalid declared Flutter asset")
            declare(variant["asset"])

    fonts = json.loads((build / "assets/FontManifest.json").read_text(encoding="utf-8"))
    for family in fonts:
        for font in family["fonts"]:
            declare(font["asset"])
    web_manifest = json.loads((build / "manifest.json").read_text(encoding="utf-8"))
    for icon in web_manifest["icons"]:
        name = icon["src"]
        if not isinstance(name, str) or not PATH_PATTERN.fullmatch(name) or not name.startswith("icons/") or Path(name).suffix != ".png":
            raise ValueError("Unsafe shell icon")
        expected.add(name)
    return expected


def verify_bootstrap(build: Path) -> None:
    text = (build / "flutter_bootstrap.js").read_text(encoding="utf-8")
    match = re.search(r"_flutter\.buildConfig\s*=\s*(\{.*?\});", text, re.DOTALL)
    if match is None:
        raise ValueError("Flutter build configuration missing")
    config = json.loads(match.group(1))
    if config.get("useLocalCanvasKit") is not True:
        raise ValueError("Build with --no-web-resources-cdn before finalizing")
    # Flutter 3.47.9 inserts an exact empty build descriptor for its
    # WebAssembly compatibility dry run; it is not a selectable renderer.
    # Reject every nonempty uncertified renderer, and require a real JS build.
    builds = config.get("builds")
    renderers = [item for item in builds if item != {}] if isinstance(builds, list) else []
    if not renderers or any(
        not isinstance(item, dict)
        or item.get("compileTarget") != "dart2js"
        or item.get("renderer") != "canvaskit"
        for item in renderers
    ):
        raise ValueError("Unsupported shell renderer; certify its assets before enabling offline")
    if not re.search(r"_flutter\.loader\.load\(\{config:\s*\{canvasKitVariant:\s*'full'\}\}\);", text):
        raise ValueError("The EduNova bootstrap must own registration; do not register Flutter's old worker")
    index = (build / "index.html").read_text(encoding="utf-8")
    if "navigator.serviceWorker.register" not in index or "'sw.js'" not in index:
        raise ValueError("Offline shell registration missing from index")


def finalize(build: Path, template: Path) -> dict:
    build = build.resolve(strict=True)
    source = template.read_text(encoding="utf-8")
    if source.count(TOKEN) != 1:
        raise ValueError("Invalid offline worker template")
    verify_bootstrap(build)
    entries = []
    size = 0
    expected = expected_assets(build)
    for relative in sorted(expected):
        file = build / relative
        if not PATH_PATTERN.fullmatch(relative) or any(
            (build / Path(*Path(relative).parts[:index])).is_symlink()
            for index in range(1, len(Path(relative).parts) + 1)
        ):
            raise ValueError(f"Unsafe static asset: {relative}")
        if not file.is_file():
            raise ValueError(f"Missing offline build asset: {relative}")
        size += file.stat().st_size
        if size > MAX_SHELL_BYTES:
            raise ValueError(f"Offline shell too large ({size} bytes); limit {MAX_SHELL_BYTES}. Separate non-shell content.")
        body = file.read_bytes()
        if not body:
            raise ValueError(f"Empty required static asset: {relative}")
        entries.append({"path": relative, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    if sum(item["bytes"] for item in entries) != size:
        raise ValueError("Build changed during shell finalization")
    manifest_json = json.dumps(entries, sort_keys=True, separators=(",", ":"))
    version = hashlib.sha256((source + "\n" + manifest_json).encode()).hexdigest()
    manifest = {"version": version, "bytes": size, "files": entries}
    worker = source.replace(TOKEN, json.dumps(manifest, sort_keys=True, separators=(",", ":")))
    candidate = build / "sw.js.tmp"
    candidate.write_text(worker, encoding="utf-8")
    candidate.replace(build / "sw.js")
    return manifest


def main() -> None:
    mobile = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=mobile / "build/web")
    args = parser.parse_args()
    result = finalize(args.build, mobile / "web/sw.js")
    print(f"EduNova verified offline shell {result['version']}: {len(result['files'])} files, {result['bytes']} bytes")


if __name__ == "__main__":
    main()
