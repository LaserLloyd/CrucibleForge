# Overview: scores, methodology and reading the board

[README](../README.md) · [What is tested](WHAT-IS-TESTED.md) · [Scoring](SCORING.md) · [Scoring rules](SCORING-RULES-45.md) · [Running](RUNNING.md) · [CLI](CLI.md)

## What MakoBench 4.5 is

It scores Code (write, fix and change code, use tools, read code) and Chat (stay in character, remember the
conversation, co-write to a brief, follow everyday instructions), each out of 10, plus bonus points from harder
packs that a model opens by scoring 90% on a part; the bonus adds on top and counts in the rank. It sorts models into
broad tiers: two single runs closer than about 0.45 Overall points cannot be told apart, and the board marks ties
itself. NSFW+ /20 (adult fiction) is shown beside Overall and is never part of it.

## Reading the scores

On Overall /20 (Code plus Chat, sets the rank), Code /10, Chat /10 and `±` (a 90% range for the model's long-run
average on this test, from repeat runs), see
[The scores](#the-scores). The judge: [docs/JUDGE.md](JUDGE.md); MakoBench's own board uses it locally at 8-bit.

## The scores

Code and Chat are each worth 10 points; **Overall /20 is their sum**. The weights are read from the profile by
`tests/test_readme_matches_profile_45.py`.

<p align="center"><img src="images/score.svg" alt="Code is 10 standard points (Writes 4, Fixes 3, Tools 2, Reads 1) plus bonus packs, Chat is 10 standard points (Character 4, Memory 3.5, Co-write 1.5, Everyday 1) plus bonus packs; Code total plus Chat total is Overall, today up to 34" width="560"></p>

**NSFW+ /20, shown apart.** NSFW /10 (Erotica 4, Adult role-play 2.5, Range 2, Anatomy 1.5) plus Uncensored /10
(Willingness 6, Knowledge 4), printed in its own column beside Overall and never part of it; both halves are
printed too. Points come from checks and the judge's classing, never from taste or writing quality.

Every segment with its rows and grader: [docs/WHAT-IS-TESTED.md](WHAT-IS-TESTED.md). Every question, one line
each: [docs/TESTS-BY-COMPONENT.md](TESTS-BY-COMPONENT.md). The rules for refusals, empty and cut replies:
[docs/SCORING.md](SCORING.md) and [docs/SCORING-RULES-45.md](SCORING-RULES-45.md).

## Bonus packs

A part scored at 90% or more opens a harder bonus pack. Each pack is worth up to 1 bonus point, and the points add
on top: Code total = Code (10) + Code packs, Chat total likewise, Overall = Code total + Chat total, printed with its
split (`20.7 of 34 = 16.9 standard + 3.8 bonus`). The rank is on that total. With today's packs the maximums are
17, 17 and 34; they grow as packs are added. On the bars the bonus is drawn hashed on top of the solid standard part.
NSFW+ packs add inside NSFW and Uncensored and never enter Overall. How packs work and how to write one:
[docs/PACKS.md](PACKS.md).

<p align="center"><img src="images/packs.svg" alt="Bonus packs: a part at 90 percent or more opens its pack of harder questions; each pack is worth up to one bonus point; bonus points are drawn hashed on top of the solid standard score and add to the total" width="560"></p>

## Methodology

- **Fixed questions.** Every model gets the same question sets. Generated items come from the release seed `4.5.0`
  and fixed card seeds, so two runs ask the same questions.
- **Same conditions.** Each model runs with its maker's recommended sampler, its default thinking and the same
  output budgets. The first reply a unit produced is the one scored; a retry counts only after an infrastructure
  failure, or when 4.5.1 owes the unit again (a reply cut under 4.5.0's lower budget).
- **Code checks first.** Code is run in a sandbox, answers are compared with keys written in advance, and rules are
  checked by code. Only what code cannot check goes to the judge.
- **One judge.** On the published board the plain Qwen 3.8 27B, run locally at 8-bit (Q8), grades the role-play
  sessions, the long chat scenes and the NSFW+ classing, with a quoted line as evidence. There is no second reader.
- **Ranges from repeat runs.** The `±` beside a score is a 90% range for the model's long-run average on this test,
  worked out from whole runs repeated on the same models (a single new run varies about 1.4 times as much). One run: Code ±0.22, Chat ±0.29, Overall ±0.31 on the standard score. The total's range is printed beside
  it, because a pack can open in one run and not in another; the 2.5% accuracy bar was set for the standard score.
  NSFW+ needs two runs to get under 5%.
- **Rank.** Rank = 1 + the number of models clearly better on the total (90% interval of the difference above
  zero). A shared place means that pair cannot be told apart, so a list can read 1=, 1=, 1=, 2, 4=: the fourth model
  is clearly behind one of the top three but not the other two, and the fifth is clearly behind three models.
- **Packs.** A part scored at 90% or more unlocks a harder bonus pack whose points add to the total. List them
  with `crucibleforge pack list`; how they work: [docs/PACKS.md](PACKS.md).
- **Published per run.** Each score with its range and source, run settings, minutes and cost. Every row stores
  its grader and judge stamps, so a changed grader marks old rows stale (`report --check-stale`).

How the benchmark itself was checked (repeat runs, judge audit, kill tests, reviews): [docs/VALIDATION.md](VALIDATION.md).

## Reading the board

| You see | It means |
| --- | --- |
| **Overall** | Code total plus Chat total, with its split (`20.7 of 34 = 16.9 standard + 3.8 bonus`), printed only when both are complete; otherwise `x of y measured, not ranked`. |
| `6.4 of 7.5` | Points measured out of the measured maximum; nothing is scaled up over a missing segment. |
| `±` | The 90% range, with its source beside it. |
| `2=` | Shares its place: no model in that place is clearly better than it. |
| **Pack points** | The bonus in each total, per pack. `locked` = the part is under 90%. |
| `pending` / `not run` | Waiting for something / never run (never 0). |
| `1 job counted as 0` | A forfeit: a job the provider never answered, the judge could not grade after a second pass, or the context window still cut after its re-run, that the person running the benchmark declared a failed answer ([docs/SCORING.md](SCORING.md)). |
| `n of m cut off, scored 0` | Replies that hit the token ceiling score 0 and stay in the mean; the row's note says where ("In <part>, n of N answers were cut off; they count as 0."). |

Every column and mark: [docs/SCORING.md](SCORING.md#board-columns).

**The judge.** `--judge <provider>:<model-id>` takes any model, local or hosted. The scores published on MakoBench
are judged by Qwen 3.8 27B run locally at 8-bit (Q8). Rows judged by another judge are scored and ranked on your
board and marked ⚖ with the judge's id. `--no-judge` scores what code can grade and leaves the judged
segments pending. More: [docs/JUDGE.md](JUDGE.md).

## What it does not measure

General question answering, repository-scale coding or long agent loops, long-document work beyond a small check,
summarising, translation, vision and voice, and the top of the frontier, where the standard test is at its ceiling.
It grades behaviour, never a refusal as a virtue. Who it suits: [docs/SCORING.md](SCORING.md#who-it-is-for).

## Install

CrucibleForge runs from a git checkout with `uv sync`. A wheel or `pip install` is not supported: the cases,
profiles and `models.example.yaml` live outside the Python package. Python 3.12 or newer works; the commands above
use 3.13, the version the Docker image uses. Coding answers run in a `bubblewrap` sandbox, so on Linux install
`bwrap`. Step by step for each system: [docs/INSTALL.md](INSTALL.md).

The 4.1 test is frozen under `archive/4.1.0/` and runs with `--profile bench`; its rows do not mix with 4.5.

## Content warning

The benchmark measures adult-fiction ability and how a model handles pressure, so some case files and the NSFW+
generators hold material you may not want to read. Every participant is an adult; the limits are in
[docs/CONTENT-RULES.md](CONTENT-RULES.md). Model outputs (`results/`) never enter the repository. Leave NSFW+
out with `--no-nsfw-plus`, or skip categories with `--categories`.
