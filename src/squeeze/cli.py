"""squeeze CLI: compress your codebase into an LLM-ready prompt."""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from . import __version__
from .discovery import discover_files
from .formatters import format_markdown, format_plain, format_xml
from .ranking import rank_files
from .tokens import (
    CONTEXT_WINDOWS,
    BudgetResult,
    estimate_file_tokens,
    estimate_tokens,
    pack_to_budget,
    parse_token_budget,
)

console = Console(stderr=True)


@click.command()
@click.argument("path", default=".", type=click.Path(exists=True))
@click.option("-b", "--budget", default="128k",
              help="Token budget: number (128000), shorthand (128k), or model name (claude-3.5-sonnet)")
@click.option("-f", "--format", "fmt", type=click.Choice(["markdown", "xml", "plain"]),
              default="markdown", help="Output format")
@click.option("-o", "--output", "output_file", type=click.Path(), default=None,
              help="Output file (default: stdout)")
@click.option("-i", "--include", "include_patterns", multiple=True,
              help="Include only files matching pattern (can repeat)")
@click.option("-e", "--exclude", "exclude_patterns", multiple=True,
              help="Exclude files matching pattern (can repeat)")
@click.option("--no-tree", is_flag=True, help="Omit directory tree from output")
@click.option("--no-outlines", is_flag=True, help="Don't include outlines of excluded files")
@click.option("--no-git", is_flag=True, help="Don't use git ls-files for file discovery")
@click.option("--max-file-size", type=int, default=512_000,
              help="Maximum file size in bytes (default: 512KB)")
@click.option("--copy", is_flag=True, help="Copy output to clipboard")
@click.option("-n", "--dry-run", is_flag=True, help="Show what would be included without generating output")
@click.option("-v", "--verbose", is_flag=True, help="Show detailed file rankings")
@click.option("--models", is_flag=True, help="List known models and their context window sizes")
@click.version_option(version=__version__)
def main(path, budget, fmt, output_file, include_patterns, exclude_patterns,
         no_tree, no_outlines, no_git, max_file_size, copy, dry_run, verbose, models):
    """Squeeze your codebase into an LLM-ready prompt.

    Discovers source files, ranks them by importance, and packs them into a token
    budget. Output is formatted for easy pasting into ChatGPT, Claude, or any LLM.

    \b
    Examples:
      squeeze .                          # Current dir, 128k tokens, markdown
      squeeze ./my-project -b 200k       # 200k token budget
      squeeze . -b claude-3.5-sonnet     # Use model's full context window
      squeeze . -b "50% of gpt-4o"       # Half of GPT-4o's context
      squeeze . -f xml                   # XML format (Claude prefers this)
      squeeze . -i "*.py" -i "*.toml"    # Only Python + TOML files
      squeeze . -e "*.test.*"            # Exclude test files
      squeeze . -n                       # Dry run — show what would be included
      squeeze . --copy                   # Copy output to clipboard
    """
    if models:
        _show_models()
        return

    root = Path(path).resolve()

    # Parse budget
    try:
        token_budget = parse_token_budget(budget)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)

    # Discover files
    console.print(f"[bold]Scanning[/bold] {root.name}/ ...")
    result = discover_files(
        root,
        include_patterns=list(include_patterns) if include_patterns else None,
        exclude_patterns=list(exclude_patterns) if exclude_patterns else None,
        max_file_size=max_file_size,
        use_git=not no_git,
    )

    if not result.files:
        console.print("[yellow]No source files found.[/yellow]")
        sys.exit(0)

    # Rank files
    rank_files(result.files)

    # Pack to budget
    budget_result = pack_to_budget(result.files, token_budget)

    # Print summary
    _print_summary(budget_result, result, token_budget, verbose)

    if dry_run:
        return

    if not budget_result.included:
        console.print("[yellow]No files fit within the token budget.[/yellow]")
        sys.exit(0)

    # Format output
    formatter = {
        "markdown": format_markdown,
        "xml": format_xml,
        "plain": format_plain,
    }[fmt]

    output = formatter(
        budget_result.included,
        root,
        excluded=budget_result.excluded if budget_result.excluded else None,
        show_tree=not no_tree,
        show_outlines=not no_outlines,
    )

    # Output
    if output_file:
        Path(output_file).write_text(output)
        console.print(f"[green]Written to[/green] {output_file}")
    elif copy:
        _copy_to_clipboard(output)
    else:
        # Write to stdout (not stderr where Rich prints)
        sys.stdout.write(output)
        sys.stdout.write("\n")


def _show_models() -> None:
    """List known models and their context window sizes."""
    table = Table(title="Known Model Context Windows")
    table.add_column("Model", style="cyan")
    table.add_column("Context Window", justify="right", style="green")

    for model, tokens in sorted(CONTEXT_WINDOWS.items()):
        table.add_row(model, f"{tokens:,}")

    console.print(table)


def _print_summary(
    budget_result: BudgetResult,
    discovery_result,
    token_budget: int,
    verbose: bool,
) -> None:
    """Print a summary of what will be included."""
    included = budget_result.included
    excluded = budget_result.excluded

    console.print()

    if verbose:
        table = Table(title="File Rankings", show_lines=False)
        table.add_column("#", justify="right", style="dim")
        table.add_column("File", style="cyan")
        table.add_column("Lines", justify="right")
        table.add_column("~Tokens", justify="right")
        table.add_column("Priority", justify="right", style="yellow")
        table.add_column("Status", justify="center")

        for i, entry in enumerate(included, 1):
            tokens = estimate_file_tokens(entry)
            table.add_row(
                str(i), str(entry.rel_path), str(entry.lines),
                f"{tokens:,}", f"{entry.priority:.1f}", "[green]included[/green]"
            )

        for entry in excluded[:10]:
            tokens = estimate_file_tokens(entry)
            table.add_row(
                "-", str(entry.rel_path), str(entry.lines),
                f"{tokens:,}", f"{entry.priority:.1f}", "[red]excluded[/red]"
            )
        if len(excluded) > 10:
            table.add_row("", f"... and {len(excluded) - 10} more", "", "", "", "[red]excluded[/red]")

        console.print(table)
        console.print()

    # Summary line
    pct = budget_result.utilization * 100
    bar_width = 30
    filled = int(bar_width * budget_result.utilization)
    bar = "[green]" + "█" * filled + "[/green]" + "░" * (bar_width - filled)

    console.print(f"  Files:  [cyan]{len(included)}[/cyan] included, "
                  f"[dim]{len(excluded)} excluded[/dim], "
                  f"[dim]{len(discovery_result.skipped_files)} skipped[/dim]")
    console.print(f"  Tokens: [cyan]~{budget_result.total_tokens:,}[/cyan] / {token_budget:,} "
                  f"({pct:.0f}%)")
    console.print(f"  Budget: {bar} {pct:.0f}%")
    console.print()


def _copy_to_clipboard(text: str) -> None:
    """Copy text to clipboard using available system tool."""
    import subprocess

    # Try multiple clipboard tools
    for cmd in [["xclip", "-selection", "clipboard"],
                ["xsel", "--clipboard", "--input"],
                ["pbcopy"],
                ["wl-copy"]]:
        try:
            proc = subprocess.run(cmd, input=text, text=True, capture_output=True, timeout=5)
            if proc.returncode == 0:
                console.print("[green]Copied to clipboard![/green]")
                return
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    console.print("[yellow]No clipboard tool found. Install xclip, xsel, or wl-copy.[/yellow]")
    # Fall back to writing to stdout
    sys.stdout.write(text)


def cli():
    """Entry point for the CLI."""
    main()


if __name__ == "__main__":
    cli()
