"""File ranking: score files by importance for LLM context packing."""

from __future__ import annotations

import re
from pathlib import Path

from .discovery import FileEntry

# Files that are almost always the most important to include
TOP_PRIORITY_NAMES: dict[str, float] = {
    "README.md": 100, "README.rst": 100, "README.txt": 100, "README": 100,
    "pyproject.toml": 90, "Cargo.toml": 90, "package.json": 90,
    "go.mod": 90, "pom.xml": 90, "build.gradle": 90,
    "setup.py": 85, "setup.cfg": 85,
    "Makefile": 80, "Justfile": 80, "Taskfile": 80,
    "Dockerfile": 75, "docker-compose.yml": 75, "docker-compose.yaml": 75,
    "requirements.txt": 70,
    ".env.example": 65,
    "tsconfig.json": 60,
    "CMakeLists.txt": 60,
}

# Directory depth penalty: deeper files are usually less important
DEPTH_PENALTY = 2.0

# Size penalty: very large files are less likely to be core logic
SIZE_PENALTY_THRESHOLD = 10_000  # bytes
SIZE_PENALTY_FACTOR = 0.5


def _path_heuristic_score(entry: FileEntry) -> float:
    """Score based on path patterns indicating importance."""
    rel = str(entry.rel_path).lower()
    parts = entry.rel_path.parts
    score = 0.0

    # Entry points and main files
    if entry.filename in ("main.py", "main.go", "main.rs", "main.ts", "main.js",
                          "main.c", "main.cpp", "main.java", "index.ts", "index.js",
                          "index.tsx", "index.jsx", "app.py", "app.ts", "app.js",
                          "server.py", "server.ts", "server.js", "mod.rs", "lib.rs"):
        score += 40

    # __init__.py and __main__.py
    if entry.filename == "__init__.py":
        score += 15 if len(parts) <= 2 else 5
    if entry.filename == "__main__.py":
        score += 30

    # Config files at root are more important
    if len(parts) == 1:
        score += 20

    # Source in conventional directories
    if any(p in ("src", "lib", "core", "pkg", "internal", "cmd") for p in parts):
        score += 10

    # Test files are lower priority
    if any(p in ("test", "tests", "spec", "specs", "__tests__", "testing") for p in parts):
        score -= 20
    if re.search(r"(test_|_test\.|\.test\.|\.spec\.|_spec\.)", entry.filename.lower()):
        score -= 15

    # Examples and docs are lower priority
    if any(p in ("examples", "example", "docs", "doc", "documentation", "samples") for p in parts):
        score -= 10

    # Generated, vendored, or migration files
    if any(p in ("generated", "vendor", "vendored", "migrations", "migration") for p in parts):
        score -= 25

    # Fixtures and mock data
    if any(p in ("fixtures", "mocks", "testdata", "test_data", "snapshots") for p in parts):
        score -= 20

    return score


def _extension_score(ext: str) -> float:
    """Score by file extension/type."""
    scores: dict[str, float] = {
        # Core language files
        ".py": 10, ".rs": 10, ".go": 10, ".ts": 10, ".js": 10,
        ".java": 10, ".c": 10, ".cpp": 10, ".rb": 10, ".ex": 10,
        ".swift": 10, ".kt": 10, ".scala": 10, ".cs": 10,
        # Config
        ".toml": 8, ".yaml": 7, ".yml": 7, ".json": 5,
        # Web
        ".tsx": 10, ".jsx": 10, ".html": 3, ".css": 2, ".scss": 2,
        # Docs
        ".md": 5, ".rst": 5, ".txt": 2,
        # Shell
        ".sh": 6, ".bash": 6,
        # SQL
        ".sql": 7,
        # Data
        ".xml": 2, ".ini": 3, ".cfg": 3,
    }
    return scores.get(ext, 0)


def rank_files(files: list[FileEntry]) -> list[FileEntry]:
    """
    Rank files by estimated importance for LLM understanding.

    Returns files sorted by priority (highest first).
    """
    for entry in files:
        score = 0.0

        # 1. Named file priority (README, pyproject.toml, etc.)
        name_score = TOP_PRIORITY_NAMES.get(entry.filename, 0)
        score += name_score

        # 2. Path heuristics
        score += _path_heuristic_score(entry)

        # 3. Extension score
        score += _extension_score(entry.extension)

        # 4. Depth penalty
        depth = len(entry.rel_path.parts)
        score -= depth * DEPTH_PENALTY

        # 5. Size: moderate size is ideal, very large is penalized
        if entry.size > SIZE_PENALTY_THRESHOLD:
            over = entry.size - SIZE_PENALTY_THRESHOLD
            score -= (over / SIZE_PENALTY_THRESHOLD) * SIZE_PENALTY_FACTOR

        entry.priority = score

    files.sort(key=lambda f: f.priority, reverse=True)
    return files
