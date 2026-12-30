"""The control page: it opens without building the generated questions, says what a run asks, and takes its colours from
the copy of ThemeForge alone (readable in every theme the page offers)."""
from __future__ import annotations

import collections
import json
import re
import threading
from pathlib import Path

import pytest
import yaml
from _guiserver import Gui

from crucibleforge import lazycase, profiles
from crucibleforge.config import CATEGORIES, load_cases
from crucibleforge.gui import server as srv

STATIC = Path(__file__).resolve().parents[1] / "crucibleforge" / "gui" / "static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
JS = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")
SHARED = STATIC / "ui-theme"
MANIFEST = json.loads((Path(__file__).resolve().parents[1] / "forgeui.json").read_text(encoding="utf-8"))


@pytest.fixture
def gui(tmp_path, monkeypatch):
    g = Gui(tmp_path, monkeypatch)
    yield g
    g.close()


@pytest.fixture
def no_builds(monkeypatch):
    """Building every generated question takes over a minute; the page must open without one."""
    def refuse(self):
        raise AssertionError(f"{dict.get(self, 'id')} was built")
    monkeypatch.setattr(lazycase.LazyCase, "render", refuse)


# ------------------------------------------------------------------ the server's part
@pytest.mark.live_ladder
def test_the_first_answer_builds_no_question_and_says_what_a_run_asks(gui, no_builds):
    code, _, s = gui.req("GET", "/api/state")
    assert code == 200
    assert s["default_profile"] == profiles.active_name({})
    assert s["default_profile"] in [p["name"] for p in s["profiles"]]
    for p in s["profiles"]:
        assert sum(p["asked"].values()) == p["n_cases"] + p["chains"]
    totals = collections.Counter(dict.get(c, "category") for c in load_cases())
    assert {k: v["total"] for k, v in s["cases"].items()} == dict(totals)


def test_the_number_of_questions_is_what_a_run_loads(gui):
    """`asked` is worked out beside apply_profile, so it is held to the list apply_profile gives a run."""
    s = gui.req("GET", "/api/state")[2]
    for name in ("bench45", "bench"):
        asked = next(p["asked"] for p in s["profiles"] if p["name"] == name)
        _cfg, cases = profiles.apply_profile(profiles.load_profile(name, {}), {"defaults": {}})
        assert asked == dict(collections.Counter(dict.get(c, "category") for c in cases))


@pytest.mark.live_ladder
def test_the_quick_list_names_every_question_and_builds_none(gui, no_builds):
    code, _, out = gui.req("GET", "/api/cases?quick=1")
    assert code == 200
    assert sorted(c["id"] for c in out["cases"]) == sorted(dict.get(c, "id") for c in load_cases())
    waiting = [c for c in out["cases"] if c.get("unbuilt")]
    assert waiting and all(c["prompt"] == "" and c["difficulty"] == "" for c in waiting)
    assert all(c["prompt"] and c["difficulty"] for c in out["cases"] if not c.get("unbuilt"))


def test_the_full_list_is_what_it_was(gui):
    cases = gui.req("GET", "/api/cases?categories=reasoning")[2]["cases"]
    assert cases and all(set(c) == {"id", "category", "difficulty", "grader", "smoke", "prompt"} for c in cases)


def test_a_hosted_model_without_a_price_is_sent_to_the_place_that_sets_it(gui):
    code, _, out = gui.req("POST", "/api/run", {"models": ["cloudy"], "categories": [], "profile": "bench45"})
    assert code == 400 and "cloudy" in out["error"] and "under Settings, Models" in out["error"]


def test_the_price_can_be_set_by_an_edit(gui):
    assert gui.req("POST", "/api/models/update", {"name": "cloudy", "price": {"input": 0.5, "output": 1.5}})[0] == 200
    m = next(m for m in gui.registry()["models"] if m["name"] == "cloudy")
    assert (m["price"]["input"], m["price"]["output"]) == (0.5, 1.5)


def _set(gui, **models_or_judge):
    """Write more into the registry than the page's forms hold, as a person does by hand."""
    reg = gui.registry()
    for key, value in models_or_judge.items():
        if key == "judge":
            reg["judge"]["candidates"] = value
        else:
            next(m for m in reg["models"] if m["name"] == key).update(value)
    gui.path.write_text(yaml.safe_dump(reg), encoding="utf-8")


def _model(gui, name):
    return next(m for m in gui.registry()["models"] if m["name"] == name)


def test_a_new_price_keeps_the_other_price_settings(gui):
    _set(gui, cloudy={"price": {"input": 1.0, "output": 2.0, "cache_read": 0.1, "basis": "list"}})
    assert gui.req("POST", "/api/models/update", {"name": "cloudy", "price": {"input": 0.5, "output": 1.5}})[0] == 200
    assert _model(gui, "cloudy")["price"] == {"input": 0.5, "output": 1.5, "cache_read": 0.1, "basis": "list"}
    assert gui.req("POST", "/api/models/update", {"name": "cloudy", "price": None})[0] == 200
    assert "price" not in _model(gui, "cloudy")


def test_an_emptied_context_length_goes_back_to_the_default(gui):
    assert gui.req("POST", "/api/models/update", {"name": "alpha", "enabled": True})[0] == 200
    assert _model(gui, "alpha")["context_length"] == 32768          # an edit that does not name it leaves it alone
    assert gui.req("POST", "/api/models/update", {"name": "alpha", "context_length": ""})[0] == 200
    assert "context_length" not in _model(gui, "alpha")


FULL = [{"provider": "rig", "model_id": "pub/judge", "name": "first", "price": {"input": 1.0, "output": 2.0},
         "extra_body": {"top_k": 1}, "context_length": 65536, "thinking": False},
        {"provider": "rig", "model_id": "pub/judge", "name": "second", "extra_body": {"top_k": 9}},
        {"provider": "fake", "model_id": "pub/other", "name": "third", "thinking": True}]


def test_a_moved_or_removed_judge_leaves_every_entry_whole(gui):
    _set(gui, judge=FULL)
    gui.req("POST", "/api/models/update", {"name": "alpha", "enabled": True})       # any save reads the file again
    listed = gui.req("GET", "/api/state")[2]["judge"]["candidates"]
    assert listed == FULL
    for order in ([1, 0, 2], [2, 1, 0], [2, 1]):
        assert gui.req("POST", "/api/judge-candidates", {"candidates": [FULL[i] for i in order]})[0] == 200
        assert gui.registry()["judge"]["candidates"] == [FULL[i] for i in order]


def test_a_judge_sent_with_the_form_s_fields_only_keeps_the_rest(gui):
    _set(gui, judge=FULL[2:])
    sent = {"provider": "fake", "model_id": "pub/other", "context_length": 8192, "thinking": False}
    new = {"provider": "rig", "model_id": "pub/new", "context_length": None, "thinking": False}
    assert gui.req("POST", "/api/judge-candidates", {"candidates": [sent, new]})[0] == 200
    assert gui.registry()["judge"]["candidates"] == [
        {"provider": "fake", "model_id": "pub/other", "name": "third", "context_length": 8192},
        {"provider": "rig", "model_id": "pub/new"}]


def test_the_table_of_answers_gets_every_row_without_the_long_texts(gui, monkeypatch):
    """The page filters and sorts what it holds, so a list that stops at 500 would answer wrongly."""
    from crucibleforge import config
    rows = [{"bench_run_id": "r", "case_id": f"c{i:03}", "category": "math", "grade": "pass", "prompt": "p" * 900,
             "response": "long answer"} for i in range(620)]
    monkeypatch.setattr(config, "load_transcripts", lambda label: list(rows))
    out = gui.req("GET", "/api/rows?model=alpha&slim=1")[2]
    assert out["n"] == len(out["rows"]) == 620
    assert "response" not in out["rows"][0] and len(out["rows"][0]["prompt"]) == 400
    one = gui.req("GET", "/api/rows?model=alpha&case=c007")[2]["rows"]
    assert [(r["case_id"], r["response"], r["bench_run_id"]) for r in one] == [("c007", "long answer", "r")]


def test_every_test_names_the_judge_a_run_of_it_uses(gui):
    listed = {p["name"]: p["judge"] for p in gui.req("GET", "/api/state")[2]["profiles"]}
    for name in ("bench45", "bench"):
        assert listed[name] == profiles.profile_judge(profiles.load_profile(name, {}))
    assert listed["bench"]["model_id"] != listed["bench45"]["model_id"]


def test_a_job_says_whether_it_was_stopped(gui, monkeypatch):
    from crucibleforge import preflight, report, runner
    started = threading.Event()

    def run_models(cfg, entries, cases, **kw):
        started.set()
        assert runner.STOP.wait(10)
        return {"alpha": {"failed": True, "error": "stopped by user", "stopped": True}}      # as the real one answers
    monkeypatch.setattr(preflight, "check_link_health", lambda *a, **k: None)
    monkeypatch.setattr(runner, "run_models", run_models)
    monkeypatch.setattr(report, "generate", lambda *a, **k: "")
    runner.STOP.clear()
    assert gui.req("POST", "/api/run", {"models": ["alpha"], "profile": "bench", "smoke": True})[0] == 200
    assert started.wait(10) and gui.req("GET", "/api/log")[2]["job"]["stopped"] is False
    assert gui.req("POST", "/api/stop", {})[2]["job"]["stopped"] is True
    srv.JOB.thread.join(10)
    runner.STOP.clear()
    job = gui.req("GET", "/api/state")[2]["job"]
    assert job["stopped"] is True and job["running"] is False and job["error"] is None


@pytest.mark.parametrize("path", ["/", "/static/app.js", "/static/style.css", "/static/ui-theme/ui-theme.js", "/static/ui-theme/ui-theme.css", "/static/ui-theme/parts/ui-tables.js", "/static/ui-theme/parts/ui-tables.css", "/static/ui-theme/icons.svg"])
def test_the_files_are_served_under_the_policy(gui, path):
    code, head, body = gui.req("GET", path)
    assert code == 200 and body
    assert "script-src" not in head["Content-Security-Policy"] and "default-src 'self'" in head["Content-Security-Policy"]


@pytest.mark.parametrize("path", ["/static/ui-theme/files.json", "/static/ui-theme/../app.js", "/static/ui-theme/parts/core.md",
                                  "/static/other/app.css", "/static/ui-theme/", "/static/ui-theme/../../server.py", "/static/ui-theme/parts/files.json", "/static/ui-theme/parts/../files.json"])
def test_nothing_else_is_served_from_the_copy(gui, path):
    assert gui.req("GET", path)[0] == 404 or path.endswith("app.js")      # that one is the page's own script, by its name


# ------------------------------------------------------------------ the page's part
def test_every_file_of_the_copy_the_page_names_is_there():
    named = re.findall(r'(?:src|href)="/static/ui-theme/([^"]+)"', HTML)
    assert named[0] == "ui-theme.js"                                                              # the script first: no flash
    core = [n for n in named if not n.startswith("parts/")]
    assert set(core) == set(MANIFEST["files"]) - {"icons.svg"} and all((SHARED / n).is_file() for n in named + ["icons.svg"])     # the script reads the icons
    # every file the copy holds of the parts it took is on the page, or the table lacks a piece without a word
    assert {n for n in named if n.startswith("parts/")} == {f"parts/{f.name}" for f in (SHARED / "parts").iterdir() if f.suffix in (".js", ".css")}
    assert HTML.index("ui-theme.js") < HTML.index("style.css") < HTML.index("ui-theme/ui-theme.css")


def test_the_page_offers_the_themes_of_the_manifest():
    given = dict(re.findall(r'data-([\w-]+)="([^"]*)"', re.search(r"<script src=\"/static/ui-theme/[^>]+>", HTML).group(0)))
    want = MANIFEST["settings"]
    assert given == {"themes": ",".join(want["themes"]), "default": want["default"], "default-dark": want["default_dark"],
                     "default-light": want["default_light"], "storage-key": want["storage_key"]}
    assert '"data-ui-theme-picker"' in JS


def test_the_page_holds_no_script_and_loads_nothing_from_elsewhere():
    """default-src 'self' refuses inline script and handlers; a page that relies on one fails without a word."""
    assert not re.search(r"<script(?![^>]*\ssrc=)", HTML) and not re.search(r"\son[a-z]+=", HTML)
    assert not re.findall(r'(?:src|href)="(?:https?:)?//', HTML) and "url(http" not in CSS and "@import" not in CSS


def test_every_part_the_script_looks_up_is_on_the_page():
    ids = set(re.findall(r'\sid="([\w-]+)"', HTML))
    assert len(ids) == len(re.findall(r'\sid="([\w-]+)"', HTML)), "an id is used twice"
    wanted = set(re.findall(r'\$\("#([\w-]+)"\)', JS)) - set(re.findall(r'\bid: "([\w-]+)"', JS))
    assert wanted and wanted <= ids, sorted(wanted - ids)
    refs = {i for v in re.findall(r'(?:aria-labelledby|aria-controls|aria-describedby|for)="([^"]+)"', HTML) for i in v.split()}
    assert refs <= ids | {"ask-title", "dlg-title"}, sorted(refs - ids)       # those two come with their dialog


@pytest.mark.parametrize("route", ["/api/state", "/api/log", "/api/cases", "/api/rows", "/api/pairwise", "/api/report",
                                   "/api/report.json", "/api/discover", "/api/run", "/api/judge", "/api/stop",
                                   "/api/providers", "/api/providers/test", "/api/models", "/api/models/update"])
def test_every_feature_of_the_server_is_still_on_the_page(route):
    assert re.search(re.escape(route) + r"[\"'`?]", JS + HTML), route


def test_a_plain_start_runs_the_short_test():
    """bench45 asks about seven times as much: which one is chosen when the page opens is the owner's call."""
    assert 'const FIRST_TEST = "bench";' in JS and "pick.profile = firstTest().name" in JS


def test_grading_without_a_chosen_model_is_refused_on_the_page():
    """The server takes an empty list for every stored model, and a judge can cost money."""
    grade = JS[JS.index('$("#judgeonly")'):JS.index('$("#pairwisebtn")')]
    assert grade.index("if (!sel.models.length) throw") < grade.index('api("/api/judge"')


def test_the_settings_search_knows_the_words_of_the_forms():
    """The search reads the rows; these words are only in the dialogs that the rows open."""
    finds = dict(re.findall(r'(\w+): "([^"]+)"', JS[JS.index("const FIND = {"):JS.index("const flash")]))
    assert {"headers", "concurrency", "key"} <= set(finds["server"].split())
    assert {"price", "context", "tags"} <= set(finds["model"].split())
    assert all(f'"data-find": FIND.{k}' in JS for k in finds)


def test_escape_is_caught_before_the_browser_closes_a_changed_form():
    """A second Escape cannot be refused in the cancel event, and what was typed was lost."""
    assert re.search(r'd\.onkeydown = e => \{ if \(e\.key !== "Escape".*e\.preventDefault\(\)', JS)


def test_the_log_follows_unless_the_reader_scrolled_up():
    """Measured when new lines come, a closed log always reads as scrolled up."""
    poll = JS[JS.index("async function pollLog"):JS.index("// ---", JS.index("async function pollLog"))]
    assert "toEnd()" in poll and "scrollHeight" not in poll
    assert '$("#activity").addEventListener("toggle"' in JS


def test_the_phone_bar_says_how_much_and_who_grades():
    bar = JS[JS.index('$("#planshort")'):JS.index('$("#gradejudge")')]
    assert "size" in bar and "Judge: " in bar


def test_every_category_has_a_plain_name():
    assert not [c for c in CATEGORIES if not re.search(rf"\b{re.escape(c)}: \"", JS)]


# ------------------------------------------------------------------ colours
def _tokens(theme):
    """A theme's colours, with what the shared layer says for every theme under them."""
    css = re.sub(r"/\*.*?\*/", "", (SHARED / "ui-theme.css").read_text(encoding="utf-8"), flags=re.S)
    t = {}
    for name in (":root", "[data-palette]", f'[data-palette="{theme}"]'):
        for block in re.findall(rf"^{re.escape(name)} \{{(.*?)^\}}", css, re.S | re.M):
            t.update((k, v.strip()) for k, v in re.findall(r"(--[\w-]+):\s*([^;]+);", block))
    def value(name):
        v = t[name]
        while m := re.fullmatch(r"var\((--[\w-]+)\)", v):
            v = t[m.group(1)]
        return v
    return value


def _ratio(a, b):
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + .05) / (y + .05)


def test_the_page_has_no_colour_of_its_own():
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b(?=[;, )])", CSS) and not re.search(r"\b(?:rgb|hsl|oklch)a?\(", CSS)
    assert not re.search(r"#[0-9a-fA-F]{6}\b", JS) and not re.search(r"z-index: \d", CSS)
    known = set(re.findall(r"(--[\w-]+):", "".join((SHARED / n).read_text(encoding="utf-8") for n in ("ui-theme.css", "ui-theme-base.css"))))
    own = set(re.findall(r"(--[\w-]+):", CSS))
    assert not own & known, "a name of ThemeForge is given another value here"
    assert set(re.findall(r"var\((--[\w-]+)", CSS)) <= known | own


@pytest.mark.parametrize("theme", MANIFEST["settings"]["themes"])
def test_the_text_can_be_read_on_every_surface(theme):
    t = _tokens(theme)
    grounds = ("--surface-0", "--surface-2", "--surface-3", "--surface-sunken")
    pairs = [(c, g, 4.5) for c in ("--text-primary", "--text-secondary", "--text-tertiary", "--text-link", "--success-text", "--warning-text", "--danger-text") for g in grounds]
    pairs += [("--on-accent", "--accent", 4.5)]
    pairs += [(c, g, 3) for c in ("--focus-ring", "--border-strong") for g in ("--surface-0", "--surface-2")]     # edges of controls and the focus ring
    low = [f"{a} on {b}: {_ratio(t(a), t(b)):.2f}" for a, b, least in pairs if _ratio(t(a), t(b)) < least]
    assert not low
