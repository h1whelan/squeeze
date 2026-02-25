"""Output formatters: Markdown, XML, and plain text."""

from __future__ import annotations

from pathlib import Path

from .discovery import FileEntry
from .outline import extract_outline
from .tokens import estimate_tokens


def _read_file(entry: FileEntry) -> str:
    """Read file content with error handling."""
    try:
        return entry.path.read_text(errors="replace")
    except (OSError, PermissionError):
        return f"[Error reading file: {entry.rel_path}]"


def _build_tree(files: list[FileEntry], root: Path) -> str:
    """Build an ASCII directory tree from file list."""
    # Collect all paths
    paths = sorted(str(f.rel_path) for f in files)
    if not paths:
        return "(empty)"

    tree_lines: list[str] = []
    tree_lines.append(root.name + "/")

    # Build tree structure
    dirs_seen: set[str] = set()
    for path_str in paths:
        parts = Path(path_str).parts
        # Add directory entries
        for i in range(len(parts) - 1):
            dir_path = "/".join(parts[:i + 1])
            if dir_path not in dirs_seen:
                dirs_seen.add(dir_path)
                indent = "  " * (i + 1)
                tree_lines.append(f"{indent}{parts[i]}/")
        # Add file entry
        indent = "  " * len(parts)
        tree_lines.append(f"{indent}{parts[-1]}")

    return "\n".join(tree_lines)


def format_markdown(
    files: list[FileEntry],
    root: Path,
    excluded: list[FileEntry] | None = None,
    show_tree: bool = True,
    show_outlines: bool = True,
) -> str:
    """Format files as Markdown with fenced code blocks."""
    parts: list[str] = []

    # Header
    parts.append(f"# Project: {root.name}\n")

    # Directory tree
    if show_tree:
        parts.append("## File Tree\n")
        parts.append("```")
        parts.append(_build_tree(files, root))
        parts.append("```\n")

    # File contents
    parts.append("## Source Files\n")
    for entry in files:
        content = _read_file(entry)
        lang = _ext_to_lang(entry.extension)
        tokens = estimate_tokens(content)
        parts.append(f"### `{entry.rel_path}` ({entry.lines} lines, ~{tokens:,} tokens)\n")
        parts.append(f"```{lang}")
        parts.append(content)
        parts.append("```\n")

    # Excluded files summary
    if excluded:
        parts.append("## Excluded Files\n")
        parts.append("The following files were discovered but excluded due to token budget:\n")
        for entry in excluded[:20]:
            parts.append(f"- `{entry.rel_path}` ({entry.lines} lines)")
        if len(excluded) > 20:
            parts.append(f"- ... and {len(excluded) - 20} more files")
        parts.append("")

        # Show outlines of excluded files if requested
        if show_outlines:
            outlined = 0
            for entry in excluded:
                if outlined >= 10:
                    break
                content = _read_file(entry)
                outline = extract_outline(content, entry.extension)
                if outline and len(outline) > 50:
                    lang = _ext_to_lang(entry.extension)
                    parts.append(f"### `{entry.rel_path}` (outline only)\n")
                    parts.append(f"```{lang}")
                    parts.append(outline)
                    parts.append("```\n")
                    outlined += 1

    return "\n".join(parts)


def format_xml(
    files: list[FileEntry],
    root: Path,
    excluded: list[FileEntry] | None = None,
    show_tree: bool = True,
    show_outlines: bool = True,
) -> str:
    """Format files as XML (Claude's preferred structured format)."""
    parts: list[str] = []

    parts.append(f'<project name="{root.name}">')

    # Directory tree
    if show_tree:
        parts.append("<file_tree>")
        parts.append(_build_tree(files, root))
        parts.append("</file_tree>")

    # File contents
    parts.append("<source_files>")
    for entry in files:
        content = _read_file(entry)
        lang = _ext_to_lang(entry.extension)
        parts.append(
            f'<file path="{entry.rel_path}" language="{lang}" '
            f'lines="{entry.lines}" tokens="~{estimate_tokens(content)}">'
        )
        parts.append(_xml_escape(content))
        parts.append("</file>")

    parts.append("</source_files>")

    # Excluded files
    if excluded:
        parts.append("<excluded_files>")
        for entry in excluded[:20]:
            parts.append(f'<file path="{entry.rel_path}" lines="{entry.lines}" reason="token_budget"/>')

        if show_outlines:
            outlined = 0
            for entry in excluded:
                if outlined >= 10:
                    break
                content = _read_file(entry)
                outline = extract_outline(content, entry.extension)
                if outline and len(outline) > 50:
                    lang = _ext_to_lang(entry.extension)
                    parts.append(
                        f'<file path="{entry.rel_path}" language="{lang}" type="outline">'
                    )
                    parts.append(_xml_escape(outline))
                    parts.append("</file>")
                    outlined += 1

        parts.append("</excluded_files>")

    parts.append("</project>")

    return "\n".join(parts)


def format_plain(
    files: list[FileEntry],
    root: Path,
    excluded: list[FileEntry] | None = None,
    show_tree: bool = True,
    show_outlines: bool = True,
) -> str:
    """Format files as plain text with clear separators."""
    parts: list[str] = []

    parts.append(f"PROJECT: {root.name}")
    parts.append("=" * 60)
    parts.append("")

    if show_tree:
        parts.append("FILE TREE:")
        parts.append("-" * 40)
        parts.append(_build_tree(files, root))
        parts.append("")

    for entry in files:
        content = _read_file(entry)
        tokens = estimate_tokens(content)
        parts.append("=" * 60)
        parts.append(f"FILE: {entry.rel_path} ({entry.lines} lines, ~{tokens:,} tokens)")
        parts.append("=" * 60)
        parts.append(content)
        parts.append("")

    if excluded:
        parts.append("=" * 60)
        parts.append("EXCLUDED FILES (token budget exceeded):")
        parts.append("-" * 40)
        for entry in excluded[:20]:
            parts.append(f"  {entry.rel_path} ({entry.lines} lines)")
        if len(excluded) > 20:
            parts.append(f"  ... and {len(excluded) - 20} more")
        parts.append("")

    return "\n".join(parts)


def _ext_to_lang(ext: str) -> str:
    """Map file extension to language identifier for syntax highlighting."""
    mapping: dict[str, str] = {
        ".py": "python", ".js": "javascript", ".ts": "typescript",
        ".tsx": "tsx", ".jsx": "jsx", ".rs": "rust", ".go": "go",
        ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp",
        ".java": "java", ".kt": "kotlin", ".scala": "scala",
        ".rb": "ruby", ".php": "php", ".swift": "swift",
        ".cs": "csharp", ".fs": "fsharp",
        ".ex": "elixir", ".exs": "elixir", ".erl": "erlang",
        ".hs": "haskell", ".ml": "ocaml",
        ".lua": "lua", ".r": "r", ".R": "r", ".jl": "julia",
        ".sh": "bash", ".bash": "bash", ".zsh": "zsh",
        ".sql": "sql", ".html": "html", ".css": "css",
        ".scss": "scss", ".yaml": "yaml", ".yml": "yaml",
        ".toml": "toml", ".json": "json", ".xml": "xml",
        ".md": "markdown", ".rst": "rst",
        ".dockerfile": "dockerfile",
        ".zig": "zig", ".nim": "nim", ".dart": "dart",
        ".clj": "clojure", ".lisp": "lisp", ".el": "elisp",
    }
    return mapping.get(ext, "")


def _xml_escape(text: str) -> str:
    """Escape text for XML inclusion."""
    return (
        text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
