"""CLI `filing section` — reading FDB-extracted sections."""

from __future__ import annotations

import json
import sys
from datetime import date
from typing import ClassVar

import pytest

from cli.main import main


class _Repo:
    last: ClassVar[dict] = {}
    section: ClassVar[dict | None] = None

    def get_latest_filing_section(self, ticker, section_key, fiscal_year=None):
        type(self).last = {
            "ticker": ticker,
            "section": section_key,
            "year": fiscal_year,
        }
        return type(self).section


class _RepoWithoutSections:
    pass


def _section() -> dict:
    return {
        "accession_number": "0000320193-26-000026",
        "filing_date": date(2026, 11, 3),
        "form": "10-K",
        "section_key": "risk_factors",
        "section_label": "Item 1A - Risk Factors",
        "item_code": "1A",
        "text_content": "Item 1A. Risk Factors ... detailed text ...",
        "char_count": 42,
        "content_hash": "abc123",
        "parser_name": "edgartools",
        "parser_version": "6.5.0",
    }


@pytest.fixture(autouse=True)
def _patch(monkeypatch):
    import backend.app.cli as cli_module

    _Repo.last = {}
    _Repo.section = _section()
    monkeypatch.setattr(cli_module, "build_financial_repository", lambda: _Repo())


def _run(*argv):
    sys.argv = ["main.py", *argv]
    main()


def test_prints_the_section(capsys):
    _run("filing", "section", "AAPL", "risk_factors")

    out = capsys.readouterr().out
    assert "Item 1A - Risk Factors · AAPL · 10-K" in out
    assert "0000320193-26-000026" in out
    assert "abc123" in out
    assert "Item 1A. Risk Factors ... detailed text ..." in out
    assert _Repo.last == {"ticker": "AAPL", "section": "risk_factors", "year": None}


def test_year_flag_is_forwarded(capsys):
    _run("filing", "section", "AAPL", "mda", "--year", "2025")

    assert _Repo.last["year"] == 2025
    assert _Repo.last["section"] == "mda"


def test_json_output(capsys):
    _run("filing", "section", "AAPL", "risk_factors", "--json")

    payload = json.loads(capsys.readouterr().out)
    assert payload["section_key"] == "risk_factors"
    assert payload["char_count"] == 42


def test_missing_section_exits_2(capsys):
    _Repo.section = None

    with pytest.raises(SystemExit) as exc:
        _run("filing", "section", "AAPL", "mda")

    assert exc.value.code == 2
    assert "no extracted 'mda' section" in capsys.readouterr().err


def test_repository_without_sections_exits_2(monkeypatch, capsys):
    import backend.app.cli as cli_module

    monkeypatch.setattr(
        cli_module, "build_financial_repository", lambda: _RepoWithoutSections()
    )

    with pytest.raises(SystemExit) as exc:
        _run("filing", "section", "AAPL", "mda")

    assert exc.value.code == 2
    assert "does not provide filing sections" in capsys.readouterr().err
