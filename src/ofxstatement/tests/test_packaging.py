"""Opt-in checks of real build artifacts, independent of installed source paths.

Set OFXSTATEMENT_PACKAGING_TESTS=1 with setuptools installed to run these checks.
"""

import email
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile

import pytest


@pytest.fixture(scope="module")
def packaged_core(tmp_path_factory):
    if os.environ.get("OFXSTATEMENT_PACKAGING_TESTS") != "1":
        pytest.skip("Set OFXSTATEMENT_PACKAGING_TESTS=1 for build integration checks")
    root = Path(__file__).resolve().parents[3]
    directory = tmp_path_factory.mktemp("core-packaging")
    project = directory / "project"
    shutil.copytree(
        root,
        project,
        ignore=shutil.ignore_patterns(
            ".git",
            ".venv",
            "build",
            "dist",
            "*.egg-info",
            "__pycache__",
            ".pytest_cache",
            ".mypy_cache",
            ".coverage",
        ),
    )
    output = directory / "dist"
    output.mkdir()
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from setuptools import build_meta; output = sys.argv[1]; "
            "build_meta.build_wheel(output); "
            "build_meta.build_sdist(output)",
            str(output),
        ],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return {
        "project": project,
        "directory": directory,
        "wheel": next(output.glob("*.whl")),
        "sdist": next(output.glob("*.tar.gz")),
        "stderr": result.stderr,
        "license": (root / "LICENSE.txt").read_bytes(),
    }


def test_wheel_keeps_license_file_without_deprecated_metadata(packaged_core):
    with zipfile.ZipFile(packaged_core["wheel"]) as archive:
        metadata_name = next(
            name for name in archive.namelist() if name.endswith(".dist-info/METADATA")
        )
        metadata = email.message_from_bytes(archive.read(metadata_name))
        license_name = next(
            name
            for name in archive.namelist()
            if name.endswith("/licenses/LICENSE.txt")
        )
        assert archive.read(license_name) == packaged_core["license"]
    assert metadata["License-File"] == "LICENSE.txt"
    assert metadata["License"] is None
    assert "project.license" not in packaged_core["stderr"]


def test_sdist_keeps_license_file_without_deprecated_metadata(packaged_core):
    with tarfile.open(packaged_core["sdist"]) as archive:
        license_file = next(
            member
            for member in archive.getmembers()
            if member.name.count("/") == 1 and member.name.endswith("/LICENSE.txt")
        )
        metadata_file = next(
            member
            for member in archive.getmembers()
            if member.name.count("/") == 1 and member.name.endswith("/PKG-INFO")
        )
        license_stream = archive.extractfile(license_file)
        metadata_stream = archive.extractfile(metadata_file)
        assert license_stream is not None and metadata_stream is not None
        assert license_stream.read() == packaged_core["license"]
        metadata = email.message_from_bytes(metadata_stream.read())
    assert metadata["License-File"] == "LICENSE.txt"
    assert metadata["License"] is None
