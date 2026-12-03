"""Tests for core/env_parsing.py: every common way of writing a list in .env works."""

from app.core.env_parsing import parse_list


def test_all_styles_mean_the_same():
    assert parse_list('["RS256"]') == ["RS256"]
    assert parse_list("RS256") == ["RS256"]
    assert parse_list("RS256, HS256") == ["RS256", "HS256"]
    assert parse_list("['admin', 'reviewer']") == ["admin", "reviewer"]
    assert parse_list(["admin"]) == ["admin"]


def test_empty_values():
    assert parse_list("") == []
    assert parse_list(None) == []
    assert parse_list("[]") == []
