"""The best answers of the two packs served from a stored bank (shorttape, leastpatch) are not in this repository.

A bank (named in each family's module) holds what serving and grading need: the task and the
proven minimum of every job. The answers that prove a minimum can be reached ("witnesses") are in one private file per
family, ``<family>.json``, in the folder that ``$CRUCIBLEFORGE_PACK_WITNESSES`` names:

    {"items": {<the bank's key>: {"case_id": ..., "release_seed": ..., <private item fields>, "jobs": [{...}, ...]}}}

Only ``reference()``, ``mutants()`` and the build tools read it. Serving a task and grading a reply never do.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import GeneratorError

ENV = "CRUCIBLEFORGE_PACK_WITNESSES"


def available() -> bool:
    return bool(os.environ.get(ENV, "").strip())


def path(family: str) -> Path:
    """The family's private file (it may not exist yet). GeneratorError when the variable is not set."""
    if not available():
        raise GeneratorError(f"{family}: the best answers are not part of the public files; set {ENV} to the folder "
                             f"that holds {family}.json (tasks are served and replies graded without it)")
    return Path(os.environ[ENV].strip()) / f"{family}.json"


def read(family: str) -> dict:
    """{bank key: private part}; {} when the file does not exist yet."""
    p = path(family)
    if not p.exists():
        return {}
    try:
        items = json.loads(p.read_text(encoding="utf-8"))["items"]
        if not all(isinstance(v, dict) and isinstance(v["jobs"], list) for v in items.values()):
            raise TypeError("not a table of items")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise GeneratorError(f"{family}: {family}.json in ${ENV} is not readable ({type(e).__name__})") from None
    return items


def split(item: dict, public: tuple, public_job: tuple) -> tuple[dict, dict]:
    """(what the repository stores, what the private file stores) of one whole item."""
    kept = {k: v for k, v in item.items() if k in public}
    kept["jobs"] = [{k: v for k, v in j.items() if k in public_job} for j in item["jobs"]]
    private = {"case_id": item["case_id"], "release_seed": item["release_seed"],
               **{k: v for k, v in item.items() if k not in public and k != "jobs"}}
    private["jobs"] = [{k: v for k, v in j.items() if k not in public_job} for j in item["jobs"]]
    return kept, private


def whole(family: str, key: str, item: dict) -> dict:
    """A stored item with its private part put back."""
    got = read(family).get(key)
    if got is None:
        raise GeneratorError(f"{family}: no best answers for {item.get('case_id')} in ${ENV}")
    if (got.get("case_id"), got.get("release_seed")) != (item.get("case_id"), item.get("release_seed")):
        raise GeneratorError(f"{family}: the best answers filed for {item.get('case_id')} are another item's")
    if len(got["jobs"]) != len(item["jobs"]):
        raise GeneratorError(f"{family}: the best answers for {item.get('case_id')} are for {len(got['jobs'])} jobs, "
                             f"the item has {len(item['jobs'])}")
    return {**{k: v for k, v in got.items() if k != "jobs"}, **item,
            "jobs": [{**p, **j} for p, j in zip(got["jobs"], item["jobs"])]}


def write(family: str, items: dict) -> None:
    """Replace the private file, readable by its owner only."""
    p = path(family)
    p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"items": items}, f, sort_keys=True, separators=(",", ":"))
    os.replace(tmp, p)
