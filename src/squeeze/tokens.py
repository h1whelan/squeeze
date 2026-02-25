"""Token estimation and budget management."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .discovery import FileEntry

# Average characters per token varies by content type.
# For code, empirical measurements show ~3.5-4.0 chars/token on average.
# We use a conservative estimate to avoid over-packing.
CHARS_PER_TOKEN = 3.7

# Known context window sizes for common models
CONTEXT_WINDOWS: dict[str, int] = {
    "gpt-4": 8_192,
    "gpt-4-turbo": 128_000,
    "gpt-4o": 128_000,
    "gpt-4o-mini": 128_000,
    "gpt-4.5": 128_000,
    "o1": 200_000,
    "o3": 200_000,
    "o3-mini": 200_000,
    "o4-mini": 200_000,
    "claude-3-opus": 200_000,
    "claude-3-sonnet": 200_000,
    "claude-3-haiku": 200_000,
    "claude-3.5-sonnet": 200_000,
    "claude-3.5-haiku": 200_000,
    "claude-4-opus": 200_000,
    "claude-4-sonnet": 200_000,
    "gemini-pro": 1_000_000,
    "gemini-2.0-flash": 1_000_000,
    "deepseek-v3": 128_000,
    "deepseek-r1": 128_000,
    "llama-3": 128_000,
    "mistral-large": 128_000,
    "qwen-2.5": 128_000,
}

# Common shorthands
CONTEXT_SHORTCUTS: dict[str, int] = {
    "8k": 8_000,
    "16k": 16_000,
    "32k": 32_000,
    "64k": 64_000,
    "100k": 100_000,
    "128k": 128_000,
    "200k": 200_000,
    "1m": 1_000_000,
}


def estimate_tokens(text: str) -> int:
    """Estimate token count from text using character-based heuristic."""
    return max(1, int(len(text) / CHARS_PER_TOKEN))


def estimate_file_tokens(entry: FileEntry) -> int:
    """Estimate tokens for a file based on its size."""
    return max(1, int(entry.size / CHARS_PER_TOKEN))


def parse_token_budget(budget_str: str) -> int:
    """
    Parse a token budget string.

    Accepts:
    - Plain numbers: "128000"
    - Shorthand: "128k", "1m"
    - Model names: "claude-3.5-sonnet", "gpt-4o"
    - Percentages of model: "50% of claude-3.5-sonnet" or "50%@claude-3.5-sonnet"
    """
    budget_str = budget_str.strip().lower()

    # Check shortcuts first
    if budget_str in CONTEXT_SHORTCUTS:
        return CONTEXT_SHORTCUTS[budget_str]

    # Check model names
    if budget_str in CONTEXT_WINDOWS:
        return CONTEXT_WINDOWS[budget_str]

    # Check percentage of model
    pct_match = re.match(r"(\d+)%\s*(?:of\s+|@)(.+)", budget_str)
    if pct_match:
        pct = int(pct_match.group(1))
        model = pct_match.group(2).strip()
        if model in CONTEXT_WINDOWS:
            return int(CONTEXT_WINDOWS[model] * pct / 100)
        if model in CONTEXT_SHORTCUTS:
            return int(CONTEXT_SHORTCUTS[model] * pct / 100)

    # Try parsing as number with optional k/m suffix
    num_match = re.match(r"^(\d+(?:\.\d+)?)\s*([km]?)$", budget_str)
    if num_match:
        num = float(num_match.group(1))
        suffix = num_match.group(2)
        if suffix == "k":
            return int(num * 1_000)
        elif suffix == "m":
            return int(num * 1_000_000)
        return int(num)

    raise ValueError(
        f"Cannot parse token budget: '{budget_str}'. "
        f"Use a number (128000), shorthand (128k), or model name (claude-3.5-sonnet)"
    )


@dataclass
class BudgetResult:
    """Result of budget-aware file packing."""
    included: list[FileEntry]
    excluded: list[FileEntry]
    total_tokens: int
    budget: int
    utilization: float  # 0.0 - 1.0


def pack_to_budget(
    files: list[FileEntry],
    budget: int,
    overhead_tokens: int = 500,
) -> BudgetResult:
    """
    Greedily pack files into a token budget.

    Files should already be sorted by priority (highest first).
    We reserve some tokens for the tree/header overhead.
    """
    remaining = budget - overhead_tokens
    included: list[FileEntry] = []
    excluded: list[FileEntry] = []
    total_tokens = overhead_tokens

    for entry in files:
        est_tokens = estimate_file_tokens(entry)
        if est_tokens <= remaining:
            included.append(entry)
            remaining -= est_tokens
            total_tokens += est_tokens
        else:
            excluded.append(entry)

    utilization = total_tokens / budget if budget > 0 else 0.0

    return BudgetResult(
        included=included,
        excluded=excluded,
        total_tokens=total_tokens,
        budget=budget,
        utilization=utilization,
    )
