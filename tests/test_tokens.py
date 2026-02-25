"""Tests for token estimation and budget parsing."""

import pytest
from squeeze.tokens import estimate_tokens, parse_token_budget, pack_to_budget
from squeeze.discovery import FileEntry
from pathlib import Path


def test_estimate_tokens():
    assert estimate_tokens("") == 1  # minimum 1
    assert estimate_tokens("hello world") > 0
    # ~3.7 chars/token
    text = "a" * 370
    tokens = estimate_tokens(text)
    assert 90 <= tokens <= 110  # ~100 tokens


def test_parse_budget_number():
    assert parse_token_budget("128000") == 128000


def test_parse_budget_shorthand():
    assert parse_token_budget("128k") == 128000
    assert parse_token_budget("1m") == 1000000
    assert parse_token_budget("32k") == 32000


def test_parse_budget_model():
    assert parse_token_budget("claude-3.5-sonnet") == 200000
    assert parse_token_budget("gpt-4o") == 128000
    assert parse_token_budget("gpt-4") == 8192


def test_parse_budget_percentage():
    assert parse_token_budget("50% of claude-3.5-sonnet") == 100000
    assert parse_token_budget("50%@gpt-4o") == 64000


def test_parse_budget_invalid():
    with pytest.raises(ValueError):
        parse_token_budget("not-a-budget")


def test_pack_to_budget():
    entries = [
        FileEntry(path=Path(f"/fake/{i}.py"), rel_path=Path(f"{i}.py"),
                  size=1000, extension=".py", filename=f"{i}.py",
                  lines=30, priority=100 - i)
        for i in range(10)
    ]
    result = pack_to_budget(entries, budget=2000, overhead_tokens=100)
    assert len(result.included) > 0
    assert len(result.included) + len(result.excluded) == 10
    assert result.total_tokens <= result.budget
