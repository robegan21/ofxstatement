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


def legacy_namespace_bootstrap():
    """Model the fixed-path namespace bootstrap shipped by older plugin wheels."""
    lines = []
    for name in ("ofxstatement", "ofxstatement.plugins"):
        parts = tuple(name.split("."))
        line = (
            "import sys, os, types; "
            f"p = os.path.join(sys._getframe(1).f_locals['sitedir'], *{parts!r}); "
            f"m = sys.modules.setdefault({name!r}, types.ModuleType({name!r})); "
            "mp = m.__dict__.setdefault('__path__', []); "
            "(p not in mp) and mp.append(p)"
        )
        if "." in name:
            parent, _, child = name.rpartition(".")
            line += f"; setattr(sys.modules[{parent!r}], {child!r}, m)"
        lines.append(line + "\n")
    return "".join(lines)


@pytest.mark.parametrize("mode", ["wheel", "editable", "strict-editable"])
def test_installed_core_discovers_legacy_and_modern_plugins(
    packaged_core, tmp_path, mode
):
    wheel = packaged_core["wheel"]
    if mode != "wheel":
        output = tmp_path / "dist"
        output.mkdir()
        settings = {"editable-mode": "strict"} if mode == "strict-editable" else {}
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import ast, sys; from setuptools import build_meta; "
                "build_meta.build_editable(sys.argv[1], ast.literal_eval(sys.argv[2]))",
                str(output),
                repr(settings),
            ],
            cwd=packaged_core["project"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        wheel = next(output.glob("*.whl"))
    installed = tmp_path / "site-packages"
    installed.mkdir()
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(installed)

    namespace = installed / "ofxstatement" / "plugins"
    namespace.mkdir(parents=True, exist_ok=True)
    (namespace / "legacy_probe.py").write_text(
        "from ofxstatement.plugin import Plugin\n"
        "class LegacyProbe(Plugin):\n    pass\n",
        encoding="utf-8",
    )
    (installed / "modern_probe.py").write_text(
        "from ofxstatement.plugin import Plugin\n"
        "class ModernProbe(Plugin):\n    pass\n",
        encoding="utf-8",
    )
    # This must run before the core's own namespace bridge, as real plugin
    # bootstrap files can. Its fixed __path__ otherwise hides editable sources.
    (installed / "aaa_legacy_probe-nspkg.pth").write_text(
        legacy_namespace_bootstrap(), encoding="utf-8"
    )
    for name, entry in [
        ("legacy_probe", "ofxstatement.plugins.legacy_probe:LegacyProbe"),
        ("modern_probe", "modern_probe:ModernProbe"),
    ]:
        metadata = installed / f"{name}-1.0.dist-info"
        metadata.mkdir()
        (metadata / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n",
            encoding="utf-8",
        )
        (metadata / "entry_points.txt").write_text(
            f"[ofxstatement]\n{name} = {entry}\n", encoding="utf-8"
        )
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            "import site, sys; site.addsitedir(sys.argv[1]); "
            "from ofxstatement.plugin import get_plugin, list_plugins; "
            "from ofxstatement.ui import UI; "
            "assert type(get_plugin('legacy_probe', UI(), {})).__name__ == 'LegacyProbe'; "
            "assert type(get_plugin('modern_probe', UI(), {})).__name__ == 'ModernProbe'; "
            "assert {name for name, cls in list_plugins()} == "
            "{'legacy_probe', 'modern_probe'}",
            str(installed),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
