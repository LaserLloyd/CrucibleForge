"""The role-play session judge stores a verdict whose reason holds a lone surrogate.

2026-12-16 (I-307; gpt-oss-120b on 2026-11-24): the judge's reason is capped at 300 characters, so an emoji the
judge wrote as an escape and that the limit cut in half leaves a lone surrogate. Writing that verdict to the cache
raised UnicodeEncodeError ("surrogates not allowed"), the finishing step failed every time and the model could not
be ranked. The reason is now cleaned like the replies (U+FFFD) where the judge's answer is read (rpladder_run); the
cache itself (rpladder.py) is a byte-pinned grader file and stays unchanged."""
import json

from crucibleforge import rpladder, rpladder_run


def test_ordinary_text_is_still_written_unescaped(tmp_path):
    path = tmp_path / "verdicts.jsonl"
    rpladder.VerdictCache(path).put("k1", {"better": "B", "reason": "café 🙂"})
    assert "café 🙂" in path.read_text(encoding="utf-8")


class _Res:
    def __init__(self, text):
        self.response_text = text


class _Judge:
    thinking = False
    concurrency = 1
    deadline = None

    def __init__(self, text):
        self.text = text

    def chat(self, messages, **kw):
        return _Res(self.text)


def test_a_reason_cut_inside_an_emoji_escape_is_cleaned_and_cached(tmp_path):
    # the judge's reason stops at its 300-character limit after the high half of an escaped emoji: the JSON text
    # holds a lone "\ud83d" escape, which json.loads turns into a lone surrogate
    text = '{"better": "A", "reason": "' + "x" * 299 + '\\ud83d"}'
    assert json.loads(text)["reason"][-1] == "\ud83d"
    stats = {}
    out = rpladder_run.make_judge_fn(_Judge(text), stats)([{"key": "k1", "messages": []}])
    v = out["k1"]
    assert v["better"] == "A" and len(v["reason"]) == 300
    v["reason"].encode("utf-8")                                 # no lone surrogate left
    assert v["reason"].endswith("�")
    # the store step of the pass, as the finishing step runs it: the verdict reaches the cache and loads back
    path = tmp_path / "verdicts.jsonl"
    cache = rpladder.VerdictCache(path)
    judge = rpladder_run.make_judge_fn(_Judge(text), {})
    rpladder._store(cache, judge, [{"key": "k1", "messages": [], "window": 1, "axis": "prose", "rung": 2,
                                    "subj_is": "A"}], "judge-x", True)
    assert rpladder.VerdictCache(path).get("k1")["reason"] == v["reason"]


def test_the_thinking_reader_cleans_the_reason_too(tmp_path):
    # the agreement reader (agree.reader_judge_fn, READER_THINKING on) has its own pair caller: the same cut reason
    # must reach the cache cleaned, or its pass fails the same way
    from crucibleforge import agree
    text = '{"better": "B", "reason": "' + "y" * 299 + '\\ud83d"}'
    judge = agree.reader_judge_fn(_Judge(text), {}, thinking=True)
    path = tmp_path / "verdicts.jsonl"
    cache = rpladder.VerdictCache(path)
    rpladder._store(cache, judge, [{"key": "k2", "messages": [], "window": 1, "axis": "prose", "rung": 2,
                                    "subj_is": "B"}], "reader-x", True)
    got = rpladder.VerdictCache(path).get("k2")["reason"]
    got.encode("utf-8")
    assert len(got) == 300 and got.endswith("�")
