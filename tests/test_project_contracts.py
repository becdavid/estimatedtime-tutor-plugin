"""Behavioral and artifact-level project contract tests."""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
from pathlib import Path

from tutorestimatedtime.__about__ import __version__

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "tutorestimatedtime"
BACKEND = PACKAGE / "templates/estimatedtime/build/backend"
FRONTEND = PACKAGE / "templates/estimatedtime/build/frontend"


def test_all_backend_python_sources_parse() -> None:
    for source_path in BACKEND.rglob("*.py"):
        ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))


def test_frontend_metadata_preserves_public_package_contract() -> None:
    package_source = (FRONTEND / "package.json").read_text(encoding="utf-8")
    metadata = json.loads(package_source)

    assert metadata["name"] == "@openedx/estimated-time-to-complete"
    assert metadata["version"] == __version__
    assert metadata["main"] == "src/index.js"
    assert metadata["types"] == "src/index.d.ts"


def test_artifact_versions_are_rendered_from_the_tutor_setting() -> None:
    marker = "{{ ESTIMATEDTIME_VERSION }}"
    assert marker in (BACKEND / "pyproject.toml").read_text(encoding="utf-8")
    assert marker in (BACKEND / "estimated_time_to_complete/__init__.py").read_text(
        encoding="utf-8"
    )
    frontend_metadata = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    assert frontend_metadata["version"] == __version__


def test_mfe_patch_scripts_parse_and_shared_utilities_behave() -> None:
    node = shutil.which("node")
    if node is None:
        return

    patches = FRONTEND / "patches"
    for script_name in ("patch-authoring-mfe.js", "patch-learning-mfe.js", "patch-utils.js"):
        subprocess.run(
            [node, "--check", str(patches / script_name)],
            check=True,
            capture_output=True,
            text=True,
        )
    subprocess.run(
        [node, "--test", str(patches / "patch-utils.test.js")],
        check=True,
        capture_output=True,
        text=True,
    )


def test_repository_does_not_retain_legacy_or_generated_package_content() -> None:
    assert not (ROOT / "tutor_estimated_time").exists()
    tracked_files = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert not any("__pycache__" in path or path.endswith(".pyc") for path in tracked_files)
    assert not (FRONTEND / "src/OutlineWrappers.jsx").exists()


def test_standard_cookiecutter_project_files_exist() -> None:
    for relative_path in (
        ".github/workflows/test.yml",
        "CHANGELOG.md",
        "LICENSE.txt",
        "Makefile",
        "MANIFEST.in",
        "README.rst",
        "pyproject.toml",
    ):
        assert (ROOT / relative_path).is_file()
