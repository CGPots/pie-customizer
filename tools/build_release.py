#!/usr/bin/env python3
"""Validate, test, and build Pie Customizer from its canonical source tree."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "pie_customizer"
MANIFEST = SOURCE / "blender_manifest.toml"
RELEASE_NOTES = ROOT / "next_release" / "RELEASE_NOTES.md"
DIST = ROOT / "dist"
VERSION_RE = re.compile(r'^version\s*=\s*"(?P<version>[^"]+)"\s*$', re.MULTILINE)


def _blender_path(explicit: str) -> str:
    candidates = (
        explicit,
        os.environ.get("PIE_CUSTOMIZER_BLENDER", ""),
        shutil.which("blender") or "",
        "/Applications/Blender.app/Contents/MacOS/Blender",
    )
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise SystemExit(
        "Blender was not found. Pass --blender or set PIE_CUSTOMIZER_BLENDER."
    )


def _run(*command: str) -> None:
    if "--background" not in command:
        subprocess.run(command, cwd=ROOT, check=True)
        return
    with tempfile.TemporaryDirectory(prefix="pie-release-") as directory:
        env = os.environ.copy()
        for kind in ("CONFIG", "SCRIPTS", "EXTENSIONS"):
            path = Path(directory) / kind.lower()
            path.mkdir()
            env[f"BLENDER_USER_{kind}"] = str(path)
        subprocess.run(command, cwd=ROOT, check=True, env=env)


def _write_checksum(archive: Path) -> Path:
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_suffix(".sha256")
    checksum.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return checksum


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="", help="Path to the Blender executable")
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Build without unit and Blender smoke tests",
    )
    args = parser.parse_args()

    blender = _blender_path(args.blender)
    version_match = VERSION_RE.search(MANIFEST.read_text(encoding="utf-8"))
    if version_match is None:
        raise SystemExit("Version is missing from blender_manifest.toml")
    version = version_match.group("version")
    archive = DIST / f"pie_customizer-{version}.zip"
    notes = DIST / f"pie_customizer-{version}-release-notes.md"
    DIST.mkdir(exist_ok=True)

    if not args.skip_tests:
        _run(
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-p",
            "test_*.py",
        )
        _run(
            blender,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            "tests/blender_release_smoke.py",
            "--",
            str(ROOT),
        )

    _run(
        blender,
        "--background",
        "--factory-startup",
        "--command",
        "extension",
        "validate",
        str(SOURCE),
    )
    archive.unlink(missing_ok=True)
    _run(
        blender,
        "--background",
        "--factory-startup",
        "--command",
        "extension",
        "build",
        "--source-dir",
        str(SOURCE),
        "--output-filepath",
        str(archive),
    )
    shutil.copyfile(RELEASE_NOTES, notes)
    checksum = _write_checksum(archive)
    print(f"Built {archive}")
    print(f"Checksum {checksum}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
