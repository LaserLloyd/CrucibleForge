"""scripts/board_check.py: the board table's render against a full report on a scratch copy."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import board_check as BC  # noqa: E402

REPORT = {"generated": "2026-12-01T10:00:00+00:00",
          "model_stats": {"a": {"total": 12.5, "rank": 1}, "b": {"total": 9.0, "rank": 2}}}


def _write(d: Path, report: dict, stamp: str = "2026-12-01 10:00 UTC", md_extra: str = "") -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "report.json").write_text(json.dumps(report), encoding="utf-8")
    (d / "report.md").write_text(f"# Board\n\nGenerated {stamp}\n\n| a | 12.5 |\n{md_extra}", encoding="utf-8")
    (d / "report.html").write_text(f"<p>Generated {stamp}</p><td>12.5</td>", encoding="utf-8")
    (d / "failures.md").write_text("none\n", encoding="utf-8")


def _results(tmp_path: Path) -> Path:
    r = tmp_path / "results"
    r.mkdir()
    (r / "transcripts_a.jsonl").write_text("{}\n", encoding="utf-8")
    _write(r, {"generated": "old", "model_stats": {}})        # the board's own last report, must not be used
    return r


def _engine(render_report: dict, full_report: dict, fail: str | None = None, seen: list | None = None):
    """A stand-in engine: writes the render's and the full report's files where the real one would."""
    def run(argv, log):
        seen is not None and seen.append(argv)
        log.write_text("", encoding="utf-8")
        i = argv.index("--results")
        board = Path(argv[i + 1])
        rest = argv[i + 2:]
        name = "add" if rest[:2] == ["board", "add"] else "render" if rest[:2] == ["board", "render"] else "report"
        if name == fail:
            return 7
        if name == "add":
            return 0
        out = Path(rest[rest.index("--out") + 1]) if "--out" in rest else board
        if name == "render":
            _write(out, render_report, "2026-12-01 10:00 UTC")
        else:
            _write(out, full_report, "2026-12-02T03:04:05+09:00")
        return 0
    return run


def test_identical_apart_from_render_time(tmp_path):
    r = _results(tmp_path)
    full = {**REPORT, "generated": "2026-12-02T03:04:05+09:00"}
    for public in (True, False):
        res = BC.run_check(r, tmp_path / f"s{public}", public=public, profile=None,
                           runner=_engine(REPORT, full))
        assert res["ok"] is True, res
    assert json.loads((r / "report.json").read_text(encoding="utf-8"))["generated"] == "old"     # the source is untouched


def test_a_changed_number_is_named_by_its_field_path(tmp_path):
    r = _results(tmp_path)
    full = json.loads(json.dumps(REPORT))
    full["model_stats"]["b"]["total"] = 9.25
    full["model_stats"]["c"] = {"note": "some text"}
    res = BC.run_check(r, tmp_path / "s", public=True, profile="p", runner=_engine(REPORT, full))
    assert res["ok"] is False
    diffs = res["files"]["report.json"]["differences"]
    assert "/model_stats/b/total: render 9.0, full report 9.25" in diffs
    assert "/model_stats/c: render absent, full report present" in diffs
    assert not any("some text" in d for d in diffs)          # text is never printed


def test_a_changed_line_is_named_and_text_values_hidden(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _write(a, REPORT)
    _write(b, REPORT, "2027-01-01T00:00Z")
    (b / "report.md").write_text("# Board\n\nGenerated 2027-01-01T00:00Z\n\n| a | 12.0 |\n", encoding="utf-8")
    res = BC.compare(a, b)
    assert res["files"]["report.md"] == {"identical": False, "n_differences": 1, "differences": ["line 5"]}
    assert res["files"]["report.html"]["identical"] and res["files"]["failures.md"]["identical"]
    assert BC.json_diff({"x": "one"}, {"x": "two"}) == [("/x", "<text>", "<text>")]
    assert BC.json_diff({"x": 1}, {"x": 1.0}) == [("/x", "1", "1.0")]


def test_a_failed_step_is_reported_not_compared(tmp_path):
    r = _results(tmp_path)
    res = BC.run_check(r, tmp_path / "s", public=False, profile=None, runner=_engine(REPORT, REPORT, fail="render"))
    assert res["ok"] is None and res["failed_step"] == "render" and res["exit_code"] == 7


def test_private_check_ignores_the_copied_report_and_add_can_be_skipped(tmp_path):
    r = _results(tmp_path)
    seen: list = []

    def no_render_files(argv, log):        # a render that writes nothing must not pass with the copy's old files
        seen.append(argv)
        log.write_text("", encoding="utf-8")
        return 0
    res = BC.run_check(r, tmp_path / "s", public=False, profile="p", add=False, runner=no_render_files)
    assert res["ok"] is False
    assert res["files"]["report.json"]["missing"] == "render"
    assert [a[a.index("--results") + 2:a.index("--results") + 4] for a in seen] == [["board", "render"],
                                                                                   ["report", "--profile"]]


def test_main_exit_codes(tmp_path, monkeypatch):
    r = _results(tmp_path)
    monkeypatch.setattr(BC, "_run", _engine(REPORT, REPORT))
    monkeypatch.setattr(BC.run_check, "__kwdefaults__", {**BC.run_check.__kwdefaults__, "runner": BC._run})
    assert BC.main(["--results", str(r), "--public", "--scratch", str(tmp_path / "s1")]) == 0
    assert not (tmp_path / "s1").exists()                    # removed unless --keep
    other = {**REPORT, "model_stats": {"a": {"total": 1.0, "rank": 1}}}
    monkeypatch.setattr(BC.run_check, "__kwdefaults__", {**BC.run_check.__kwdefaults__,
                                                         "runner": _engine(REPORT, other)})
    assert BC.main(["--results", str(r), "--public", "--scratch", str(tmp_path / "s2"), "--keep"]) == 1
    assert (tmp_path / "s2" / "check" / "render" / "report.json").exists()
    monkeypatch.setattr(BC.run_check, "__kwdefaults__", {**BC.run_check.__kwdefaults__,
                                                         "runner": _engine(REPORT, REPORT, fail="add")})
    assert BC.main(["--results", str(r), "--public", "--scratch", str(tmp_path / "s3")]) == 2
    assert BC.main(["--results", str(tmp_path / "nowhere")]) == 2
