"""Extract code outlines (signatures, class definitions) for summarized inclusion."""

from __future__ import annotations

import re
from pathlib import Path


def extract_outline(content: str, extension: str) -> str | None:
    """
    Extract a structural outline from source code.

    Returns function/class signatures, type definitions, and important constants
    without implementation bodies. Used when a file is too large to include in full
    but its interface should still be visible.
    """
    if extension in (".py",):
        return _outline_python(content)
    elif extension in (".ts", ".tsx", ".js", ".jsx"):
        return _outline_typescript(content)
    elif extension in (".rs",):
        return _outline_rust(content)
    elif extension in (".go",):
        return _outline_go(content)
    elif extension in (".java", ".kt", ".scala", ".cs"):
        return _outline_java_like(content)
    elif extension in (".c", ".h", ".cpp", ".hpp"):
        return _outline_c(content)
    else:
        return None


def _outline_python(content: str) -> str:
    """Extract Python outline: classes, functions, type aliases, important assignments."""
    lines = content.splitlines()
    outline_lines: list[str] = []
    i = 0
    in_class = False
    class_indent = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Imports (keep them — they show dependencies)
        if stripped.startswith(("import ", "from ")):
            outline_lines.append(line)
            i += 1
            continue

        # Module-level assignments (constants, type aliases)
        if re.match(r"^[A-Z_][A-Z_0-9]*\s*[=:]", stripped):
            outline_lines.append(line)
            i += 1
            continue

        # Class definitions
        if re.match(r"^class\s+", stripped):
            outline_lines.append("")
            outline_lines.append(line)
            in_class = True
            class_indent = len(line) - len(stripped)
            # Include docstring if present
            i += 1
            i = _collect_docstring(lines, i, outline_lines)
            continue

        # Function/method definitions
        if re.match(r"^(\s*)def\s+", line):
            outline_lines.append("")
            # Collect full signature (may span multiple lines)
            sig_lines = [line]
            while i + 1 < len(lines) and not stripped.endswith(":"):
                i += 1
                line = lines[i]
                stripped = line.strip()
                sig_lines.append(line)
            outline_lines.extend(sig_lines)
            # Include docstring
            i += 1
            i = _collect_docstring(lines, i, outline_lines)
            # Add ... to indicate body is omitted
            indent = len(sig_lines[0]) - len(sig_lines[0].lstrip())
            outline_lines.append(" " * (indent + 4) + "...")
            continue

        # Decorated definitions
        if stripped.startswith("@"):
            outline_lines.append("")
            outline_lines.append(line)
            i += 1
            continue

        i += 1

    return "\n".join(outline_lines).strip()


def _collect_docstring(lines: list[str], i: int, outline_lines: list[str]) -> int:
    """Collect a Python docstring starting at line i."""
    if i >= len(lines):
        return i
    stripped = lines[i].strip()
    if stripped.startswith(('"""', "'''")):
        quote = stripped[:3]
        outline_lines.append(lines[i])
        if stripped.count(quote) >= 2 and len(stripped) > 3:
            return i + 1
        i += 1
        while i < len(lines):
            outline_lines.append(lines[i])
            if quote in lines[i]:
                return i + 1
            i += 1
    return i


def _outline_typescript(content: str) -> str:
    """Extract TypeScript/JavaScript outline."""
    lines = content.splitlines()
    outline_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        # Imports and exports
        if stripped.startswith(("import ", "export ")):
            outline_lines.append(line)
            continue

        # Type/interface definitions
        if re.match(r"^(export\s+)?(type|interface|enum)\s+", stripped):
            outline_lines.append(line)
            continue

        # Function declarations
        if re.match(r"^(export\s+)?(async\s+)?function\s+", stripped):
            # Extract just the signature
            sig = re.match(r"^.*?\)(?:\s*:\s*[^{]+)?", line)
            if sig:
                outline_lines.append("")
                outline_lines.append(sig.group(0).rstrip() + " { ... }")
            continue

        # Const/let/var assignments (especially arrow functions and objects)
        if re.match(r"^(export\s+)?(const|let|var)\s+[A-Z]", stripped):
            outline_lines.append(line)
            continue

        # Class declarations
        if re.match(r"^(export\s+)?(abstract\s+)?class\s+", stripped):
            outline_lines.append("")
            outline_lines.append(line)
            continue

    return "\n".join(outline_lines).strip()


def _outline_rust(content: str) -> str:
    """Extract Rust outline."""
    lines = content.splitlines()
    outline_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        # Use/mod statements
        if stripped.startswith(("use ", "mod ", "extern ")):
            outline_lines.append(line)
            continue

        # Pub items, fn, struct, enum, trait, impl, type, const
        if re.match(r"^(pub(\s*\(.*?\))?\s+)?(fn|struct|enum|trait|impl|type|const|static|macro)\s+", stripped):
            outline_lines.append("")
            # For fn, just show signature
            if "fn " in stripped:
                sig = re.match(r"^.*?\)", line)
                if sig:
                    ret = re.search(r"\)\s*(->\s*\S+)", line)
                    ret_str = " " + ret.group(1) if ret else ""
                    outline_lines.append(sig.group(0) + ret_str + " { ... }")
                else:
                    outline_lines.append(line)
            else:
                outline_lines.append(line)
            continue

        # Attributes
        if stripped.startswith("#["):
            outline_lines.append(line)
            continue

    return "\n".join(outline_lines).strip()


def _outline_go(content: str) -> str:
    """Extract Go outline."""
    lines = content.splitlines()
    outline_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        # Package and imports
        if stripped.startswith(("package ", "import ")):
            outline_lines.append(line)
            continue

        # Type definitions
        if re.match(r"^type\s+", stripped):
            outline_lines.append("")
            outline_lines.append(line)
            continue

        # Function declarations
        if re.match(r"^func\s+", stripped):
            sig = re.match(r"^func\s+.*?\)", line)
            if sig:
                ret = re.search(r"\)\s*(.+?)\s*\{", line)
                ret_str = " " + ret.group(1).strip() if ret else ""
                outline_lines.append("")
                outline_lines.append(sig.group(0) + ret_str + " { ... }")
            else:
                outline_lines.append("")
                outline_lines.append(line)
            continue

        # Const/var blocks
        if re.match(r"^(const|var)\s+", stripped):
            outline_lines.append(line)
            continue

    return "\n".join(outline_lines).strip()


def _outline_java_like(content: str) -> str:
    """Extract Java/Kotlin/C# outline."""
    lines = content.splitlines()
    outline_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        # Package/import
        if stripped.startswith(("package ", "import ")):
            outline_lines.append(line)
            continue

        # Annotations
        if stripped.startswith("@"):
            outline_lines.append(line)
            continue

        # Class/interface/enum declarations
        if re.match(r"^(public|private|protected|abstract|final|static|sealed)?\s*(class|interface|enum|record)\s+", stripped):
            outline_lines.append("")
            outline_lines.append(line)
            continue

        # Method signatures (public/private/protected ... type name(...))
        if re.match(r"^\s*(public|private|protected|static|abstract|override|final|synchronized|default)\s+", stripped):
            if "(" in stripped and "=" not in stripped.split("(")[0]:
                sig = re.match(r"^.*?\)", line)
                if sig:
                    outline_lines.append(sig.group(0) + " { ... }")
                continue

    return "\n".join(outline_lines).strip()


def _outline_c(content: str) -> str:
    """Extract C/C++ outline."""
    lines = content.splitlines()
    outline_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        # Preprocessor directives
        if stripped.startswith("#"):
            outline_lines.append(line)
            continue

        # Typedefs, structs, enums
        if re.match(r"^(typedef|struct|enum|union|class|namespace)\s+", stripped):
            outline_lines.append("")
            outline_lines.append(line)
            continue

        # Function declarations (heuristic: type name(...) at column 0)
        if re.match(r"^[a-zA-Z_]\w*[\s*]+\w+\s*\(", stripped) and not stripped.endswith(";"):
            sig = re.match(r"^.*?\)", line)
            if sig:
                outline_lines.append("")
                outline_lines.append(sig.group(0) + " { ... }")
            continue

    return "\n".join(outline_lines).strip()
