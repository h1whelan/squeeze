"""Tests for file ranking."""

from pathlib import Path
from squeeze.discovery import FileEntry
from squeeze.ranking import rank_files


def _make_entry(rel: str, size: int = 1000) -> FileEntry:
    return FileEntry(
        path=Path(f"/fake/{rel}"),
        rel_path=Path(rel),
        size=size,
        extension=Path(rel).suffix.lower(),
        filename=Path(rel).name,
        lines=size // 30,
    )


def test_readme_ranked_highest():
    files = [
        _make_entry("src/app.py"),
        _make_entry("README.md"),
        _make_entry("tests/test_app.py"),
    ]
    ranked = rank_files(files)
    assert ranked[0].filename == "README.md"


def test_config_ranked_high():
    files = [
        _make_entry("src/utils.py"),
        _make_entry("pyproject.toml"),
        _make_entry("src/deep/nested/thing.py"),
    ]
    ranked = rank_files(files)
    assert ranked[0].filename == "pyproject.toml"


def test_tests_ranked_lower():
    files = [
        _make_entry("src/main.py"),
        _make_entry("tests/test_main.py"),
    ]
    ranked = rank_files(files)
    assert ranked[0].filename == "main.py"


def test_entry_points_ranked_high():
    files = [
        _make_entry("src/main.py"),
        _make_entry("src/utils.py"),
        _make_entry("src/helpers.py"),
    ]
    ranked = rank_files(files)
    assert ranked[0].filename == "main.py"
