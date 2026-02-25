"""File discovery: find relevant source files, respect .gitignore, apply filters."""

from __future__ import annotations

import fnmatch
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


# Extensions we consider "source code" by default
SOURCE_EXTENSIONS: set[str] = {
    # Languages
    ".py", ".js", ".ts", ".tsx", ".jsx", ".rs", ".go", ".c", ".h", ".cpp", ".hpp",
    ".java", ".kt", ".kts", ".scala", ".rb", ".php", ".swift", ".m", ".cs", ".fs",
    ".ex", ".exs", ".erl", ".hs", ".ml", ".mli", ".lua", ".r", ".R", ".jl",
    ".pl", ".pm", ".sh", ".bash", ".zsh", ".fish", ".ps1", ".bat", ".cmd",
    ".sql", ".v", ".sv", ".vhd", ".zig", ".nim", ".d", ".dart", ".groovy",
    ".clj", ".cljs", ".cljc", ".lisp", ".cl", ".el", ".scm", ".rkt",
    # Config & data
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env.example",
    ".xml", ".html", ".css", ".scss", ".sass", ".less",
    # Docs
    ".md", ".rst", ".txt", ".adoc",
    # Build
    ".cmake", ".gradle", ".sbt",
}

# Files that are important regardless of extension
IMPORTANT_FILENAMES: set[str] = {
    "Makefile", "Dockerfile", "Containerfile", "Vagrantfile", "Procfile",
    "Rakefile", "Gemfile", "Justfile", "Taskfile",
    ".gitignore", ".dockerignore", ".editorconfig",
    "requirements.txt", "setup.py", "setup.cfg", "pyproject.toml",
    "package.json", "tsconfig.json", "Cargo.toml", "go.mod", "go.sum",
    "pom.xml", "build.gradle", "build.sbt", "Gemfile", "composer.json",
    "CMakeLists.txt", "meson.build",
}

# Directories to always skip
SKIP_DIRS: set[str] = {
    ".git", ".svn", ".hg", ".bzr",
    "node_modules", "__pycache__", ".mypy_cache", ".pytest_cache",
    ".tox", ".nox", ".eggs", "*.egg-info",
    "venv", ".venv", "env", ".env",
    "dist", "build", "target", "out", "bin", "obj",
    ".next", ".nuxt", ".output",
    "vendor", "third_party", "third-party",
    ".terraform", ".serverless",
    "coverage", ".coverage", "htmlcov",
    ".idea", ".vscode", ".vs",
}

# Binary / generated extensions to always skip
SKIP_EXTENSIONS: set[str] = {
    ".pyc", ".pyo", ".class", ".o", ".obj", ".a", ".lib", ".so", ".dylib", ".dll",
    ".exe", ".bin", ".dat", ".db", ".sqlite", ".sqlite3",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    ".mp3", ".mp4", ".avi", ".mov", ".wav", ".flac",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".lock",  # lock files are usually huge and auto-generated
    ".min.js", ".min.css",  # minified files
    ".map",  # source maps
}


@dataclass
class FileEntry:
    """A discovered source file with metadata."""
    path: Path            # absolute path
    rel_path: Path        # relative to project root
    size: int             # bytes
    extension: str        # lowercase, e.g. ".py"
    filename: str         # basename
    lines: int = 0        # line count (populated lazily)
    priority: float = 0.0 # higher = more important


@dataclass
class DiscoveryResult:
    """Result of file discovery."""
    root: Path
    files: list[FileEntry] = field(default_factory=list)
    skipped_dirs: list[str] = field(default_factory=list)
    skipped_files: list[str] = field(default_factory=list)
    total_size: int = 0


def _git_ls_files(root: Path) -> set[str] | None:
    """Use git ls-files to get tracked + untracked non-ignored files."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=root, capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return {line.strip() for line in result.stdout.splitlines() if line.strip()}
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    return None


def _parse_gitignore(root: Path) -> list[str]:
    """Parse .gitignore patterns from project root."""
    gitignore = root / ".gitignore"
    if not gitignore.exists():
        return []
    patterns = []
    for line in gitignore.read_text(errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            patterns.append(line)
    return patterns


def _matches_gitignore(rel_path: str, patterns: list[str]) -> bool:
    """Check if a relative path matches any gitignore pattern."""
    for pattern in patterns:
        # Directory patterns
        if pattern.endswith("/"):
            dir_pattern = pattern.rstrip("/")
            parts = rel_path.split("/")
            if any(fnmatch.fnmatch(part, dir_pattern) for part in parts[:-1]):
                return True
        # File patterns
        if fnmatch.fnmatch(rel_path, pattern):
            return True
        if fnmatch.fnmatch(os.path.basename(rel_path), pattern):
            return True
    return False


def _should_skip_dir(dirname: str) -> bool:
    """Check if directory should be skipped."""
    if dirname.startswith("."):
        return dirname in SKIP_DIRS or dirname not in {".github", ".circleci"}
    return dirname in SKIP_DIRS or any(
        fnmatch.fnmatch(dirname, pattern) for pattern in SKIP_DIRS
    )


def _is_source_file(path: Path) -> bool:
    """Check if file looks like a source file we should include."""
    name = path.name
    ext = path.suffix.lower()
    if ext in SKIP_EXTENSIONS:
        return False
    if name in IMPORTANT_FILENAMES:
        return True
    if ext in SOURCE_EXTENSIONS:
        return True
    # Check for extensionless files that might be scripts
    if not ext and path.stat().st_size < 100_000:
        try:
            with open(path, "rb") as f:
                first_bytes = f.read(256)
                if first_bytes.startswith(b"#!"):
                    return True
                # Check if it looks like text
                if b"\x00" in first_bytes:
                    return False
        except (OSError, PermissionError):
            return False
    return False


def _count_lines(path: Path) -> int:
    """Fast line count."""
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except (OSError, PermissionError):
        return 0


def discover_files(
    root: str | Path,
    include_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    max_file_size: int = 512_000,  # 512KB default
    use_git: bool = True,
) -> DiscoveryResult:
    """
    Discover source files in a project directory.

    Uses git ls-files if available, falls back to walking the directory tree
    with .gitignore parsing and heuristic filtering.
    """
    root = Path(root).resolve()
    result = DiscoveryResult(root=root)

    # Try git ls-files first for most accurate results
    git_files: set[str] | None = None
    if use_git:
        git_files = _git_ls_files(root)

    gitignore_patterns = _parse_gitignore(root) if git_files is None else []

    if git_files is not None:
        # Use git's file list
        for rel_str in sorted(git_files):
            abs_path = root / rel_str
            if not abs_path.is_file():
                continue
            _process_file(
                abs_path, root, result,
                include_patterns, exclude_patterns, max_file_size,
            )
    else:
        # Walk directory tree manually
        for dirpath_str, dirnames, filenames in os.walk(root):
            dirpath = Path(dirpath_str)

            # Filter directories in-place
            dirnames[:] = [
                d for d in dirnames
                if not _should_skip_dir(d)
            ]

            for fname in filenames:
                abs_path = dirpath / fname
                rel_path = abs_path.relative_to(root)
                rel_str = str(rel_path)

                if _matches_gitignore(rel_str, gitignore_patterns):
                    result.skipped_files.append(rel_str)
                    continue

                _process_file(
                    abs_path, root, result,
                    include_patterns, exclude_patterns, max_file_size,
                )

    result.total_size = sum(f.size for f in result.files)
    return result


def _process_file(
    abs_path: Path,
    root: Path,
    result: DiscoveryResult,
    include_patterns: list[str] | None,
    exclude_patterns: list[str] | None,
    max_file_size: int,
) -> None:
    """Process a single file for inclusion."""
    rel_path = abs_path.relative_to(root)
    rel_str = str(rel_path)

    # Apply include patterns (if specified, file must match at least one)
    if include_patterns:
        if not any(fnmatch.fnmatch(rel_str, p) or fnmatch.fnmatch(abs_path.name, p)
                   for p in include_patterns):
            return

    # Apply exclude patterns
    if exclude_patterns:
        if any(fnmatch.fnmatch(rel_str, p) or fnmatch.fnmatch(abs_path.name, p)
               for p in exclude_patterns):
            result.skipped_files.append(rel_str)
            return

    # Check if it's a source file
    if not _is_source_file(abs_path):
        return

    # Check file size
    try:
        size = abs_path.stat().st_size
    except (OSError, PermissionError):
        return

    if size > max_file_size:
        result.skipped_files.append(f"{rel_str} (>{max_file_size // 1024}KB)")
        return

    if size == 0:
        return

    entry = FileEntry(
        path=abs_path,
        rel_path=rel_path,
        size=size,
        extension=abs_path.suffix.lower(),
        filename=abs_path.name,
        lines=_count_lines(abs_path),
    )
    result.files.append(entry)
