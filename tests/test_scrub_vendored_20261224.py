"""The copy of ThemeForge is exempt from the LOCAL identifier rules, and from nothing else.

Every identifier and token here is made up.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
VENDORED = "crucibleforge/gui/static/ui-theme/"
WORD = "zorblatt-quux"
TOKEN = "ghp_" + "A" * 30      # assembled here, so this file carries no line the scanner would flag


@pytest.fixture
def scan(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("scrub_vendored", ROOT / "scripts" / "scrub_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "scrub-rules.local.txt").write_text(WORD + "\n", encoding="utf-8")
    monkeypatch.setattr(mod, "REPO", tmp_path)

    def run(rel: str, text: str) -> list[str]:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
        return mod.scan(tmp_path)

    return run


def test_a_local_identifier_in_the_copy_is_not_flagged(scan):
    assert scan(VENDORED + "ui-theme.css", f'[data-palette="{WORD}"] {{}}') == []


@pytest.mark.parametrize("rel", ["crucibleforge/gui/static/app.js", "crucibleforge/gui/static/ui-theme-extra/a.js",
                                 "docs/" + VENDORED + "a.js"])
def test_a_local_identifier_anywhere_else_is_still_flagged(scan, rel):
    problems = scan(rel, f"// {WORD}")
    assert len(problems) == 1 and problems[0].startswith(rel + ":1:") and "local private identifier" in problems[0]


def test_the_general_rules_still_run_in_the_copy(scan):
    problems = scan(VENDORED + "ui-theme.js", f'const KEY = "{TOKEN}";')
    assert len(problems) == 1 and problems[0].startswith(VENDORED)
