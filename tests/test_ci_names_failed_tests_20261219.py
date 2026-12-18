"""On GitHub Actions the suite names every failed test in an annotation (tests/conftest.py): a job's log needs a
signed-in reader, its annotations do not, so the release gate can say which test failed."""
from __future__ import annotations

import types

import conftest


def _rep(nodeid, message):
    crash = types.SimpleNamespace(message=message)
    return types.SimpleNamespace(nodeid=nodeid, longrepr=types.SimpleNamespace(reprcrash=crash))


class _Reporter:
    def __init__(self, stats):
        self.stats, self.lines = stats, []

    def write_line(self, line):
        self.lines.append(line)


def test_a_failed_test_is_named_with_its_message():
    lines = conftest.gh_failure_annotations([_rep("tests/test_a.py::test_x[1, 2]", "assert 0.5 == 1.0\n  50% off")])
    assert lines == ["::error title=FAILED tests/test_a.py%3A%3Atest_x[1%2C 2]::assert 0.5 == 1.0 50%25 off"]


def test_a_report_with_no_crash_entry_still_names_the_test():
    rep = types.SimpleNamespace(nodeid="tests/test_b.py::test_y", longrepr="worker crashed")
    assert conftest.gh_failure_annotations([rep]) == ["::error title=FAILED tests/test_b.py%3A%3Atest_y::worker crashed"]


def test_more_failures_than_the_limit_are_counted():
    lines = conftest.gh_failure_annotations([_rep(f"t::n{i}", "boom") for i in range(13)], limit=10)
    assert len(lines) == 11 and lines[-1].endswith("3 more failed test(s) not listed here")


def test_the_summary_writes_annotations_only_on_github_actions(monkeypatch):
    stats = {"failed": [_rep("t::a", "boom")], "error": [_rep("t::b", "setup broke")]}
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    quiet = _Reporter(stats)
    conftest.pytest_terminal_summary(quiet, 1, None)
    assert quiet.lines == []
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    loud = _Reporter(stats)
    conftest.pytest_terminal_summary(loud, 1, None)
    assert [ln.split("::")[1] for ln in loud.lines] == ["error title=FAILED t%3A%3Aa", "error title=FAILED t%3A%3Ab"]
