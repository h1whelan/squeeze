# squeeze

Squeeze your codebase into an LLM-ready prompt.

**squeeze** discovers source files in your project, ranks them by importance, and packs them into a token budget — so you can paste your codebase into ChatGPT, Claude, or any LLM without hitting context limits.

## What makes squeeze different?

Most code-to-prompt tools just concatenate files. squeeze is smarter:

- **Priority-aware packing** — Entry points, config files, and core logic are included first. Tests, examples, and vendor code come last.
- **Token budget management** — Set a budget by number (`128k`), model name (`claude-3.5-sonnet`), or percentage (`50% of gpt-4o`). squeeze fills it optimally.
- **Interface outlines** — Files that don't fit get their function signatures and class definitions included anyway, so the LLM knows the API surface.
- **Multiple output formats** — Markdown (for chat UIs), XML (Claude's preferred format), or plain text.
- **Respects .gitignore** — Uses `git ls-files` when available, with smart fallback.
- **Zero config** — Works out of the box on any project. No config files needed.

## Install

```bash
pip install squeeze-code
```

Or install from source:

```bash
git clone https://github.com/h1whelan/squeeze.git
cd squeeze
pip install -e .
```

## Usage

```bash
# Squeeze current directory into 128k tokens (default)
squeeze .

# Set a specific token budget
squeeze ./my-project -b 200k
squeeze ./my-project -b 32000

# Use a model's full context window
squeeze . -b claude-3.5-sonnet
squeeze . -b gpt-4o

# Use a percentage of a model's context
squeeze . -b "50% of claude-3.5-sonnet"

# Output in XML format (Claude prefers this)
squeeze . -f xml

# Only include specific file types
squeeze . -i "*.py" -i "*.toml"

# Exclude test files
squeeze . -e "*test*" -e "*spec*"

# Save to file
squeeze . -o context.md

# Copy to clipboard
squeeze . --copy

# Dry run — see what would be included
squeeze . -n

# Verbose — see file rankings and priorities
squeeze . -nv
```

## How it works

1. **Discover** — Finds source files using `git ls-files` (or walks the directory tree, respecting `.gitignore`). Skips binary files, node_modules, build artifacts, etc.

2. **Rank** — Scores each file by importance:
   - README, config files (pyproject.toml, package.json, etc.) → highest priority
   - Entry points (main.py, index.ts, app.js) → high priority
   - Source files in src/lib/core directories → medium priority
   - Tests, examples, docs → lower priority
   - Depth in directory tree, file size → tiebreakers

3. **Pack** — Greedily fills the token budget with the highest-ranked files first.

4. **Format** — Outputs the result with a directory tree, file contents in fenced blocks, and outlines of excluded files (so the LLM knows what exists but couldn't fit).

## Output formats

### Markdown (default)
Best for ChatGPT and general use. Files appear in fenced code blocks with syntax highlighting hints.

### XML (`-f xml`)
Best for Claude. Uses `<project>`, `<file>`, and `<file_tree>` tags that Claude handles well.

### Plain text (`-f plain`)
Simple separator-based format. Works everywhere.

## Token estimation

squeeze uses a character-based heuristic (~3.7 characters per token) that's accurate within ~10% for code across most tokenizers. This is intentionally conservative to avoid over-packing.

## List supported models

```bash
squeeze models
```

Shows all known models and their context window sizes.

## License

MIT
