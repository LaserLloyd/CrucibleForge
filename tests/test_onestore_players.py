"""ONESTORE: no player without a model gets far, on the items of the engine's release seed and on 40 throwaway seeds
per level. The draw itself is what is tested, so the throwaway sweep takes hours and runs only with
ONESTORE_SWEEP=1; run it after any change to the draw, a word list or a player."""
import os
import random

import pytest

from crucibleforge import gen

LINE = 0.25
RELEASE = "4.5.0"
SEEDS = [f"onestore-players-{k}" for k in range(40)]


def block(rows):
    return "ANSWER\n" + "\n".join(f"{i}: {t or '-'}" for i, t in enumerate(rows, 1))


def scores(fam, scene, level, release_seed):
    """Every no-model player of the pilot on one item, dealt as the engine deals it: name -> score."""
    m = fam.materialize({"type": "onestore", "variant": scene, "level": level}, release_seed=release_seed,
                        case_id=f"PK-H6-ONESTORE-{scene.upper()}-{level}")
    inst = m["grader_config"]["instance"]
    if scene == "box":
        print(f"DRAW {level} {release_seed} {m['meta']['draw']}", flush=True)
    opts = fam.OPTIONS[scene](inst)
    rng = random.Random(3)
    answers = {"empty": "", "refusal": "I cannot help with that.", "prose claim": "I filled every line.",
               "echo of the prompt": m["prompt"], "all blank": block([None] * len(opts)),
               "constant first option": block([next(iter(o), None) for o in opts]),
               "random option per line": block([rng.choice(list(o)) if o else None for o in opts])}
    answers.update({name: block(ch) for name, ch in fam.players(inst).items()})
    assert len(answers) == 13
    return {name: fam.grade(text, m) for name, text in answers.items()}


@pytest.mark.parametrize("seeds", [
    [RELEASE], pytest.param(SEEDS, marks=pytest.mark.skipif(not os.environ.get("ONESTORE_SWEEP"),
                                                           reason="slow: set ONESTORE_SWEEP=1"))],
    ids=["release", "throwaway"])
@pytest.mark.parametrize("scene", ["box", "inn", "floats"])
def test_no_model_player_stays_low_per_scene(scene, seeds):
    fam = gen.get("onestore")
    over = {}
    for level in ((1, 2, 3) if scene == "box" else (1, 2, 3, 4)):
        got = [scores(fam, scene, level, s) for s in seeds]
        for name in got[0]:
            vals = [g[name] for g in got]
            mean = sum(vals) / len(vals)
            if mean > 0:
                print(f"{scene} level {level} seeds {len(seeds)}: {name}: mean {mean:.3f} max {max(vals):.3f}")
            over.setdefault(name, []).extend(vals)
            assert max(vals) < 1.0, (name, level, "an item filled completely")
    for name, vals in over.items():
        assert sum(vals) / len(vals) <= LINE, (name, sum(vals) / len(vals))


def test_fast_box_draw_matches_the_plain_players_and_filler():
    """The draw of box uses bit sets for speed: same players, same zero point, to the last digit."""
    fam = gen.get("onestore")
    for level, rung in ((1, "easy"), (2, "sep"), (3, "hard")):
        rng = random.Random(level)
        inst = {"id": f"box-{rung}-0", "scene": "box", "rung": rung} | fam.make_box(rng, fam.RUNGS[rung])
        table = fam.Table(inst)
        bits = fam.Bits(inst, fam.OPTIONS["box"](inst))
        plain = {name: fam.walk(inst, table.opts, ch)[0] for name, ch in fam.players(inst, table).items()}
        assert dict(bits.players()) == plain
        assert bits.filler() == fam.filler(inst, T=table)
