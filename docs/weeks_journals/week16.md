# Week 16 — Trial reconciliation and missing outcomes

**Scheduled interval**  Feb 8 – Feb 14, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can unobserved physical outcomes be distinguished from valid signal failures?

## Implementation

[check_reconstruction.py](../../software/check_reconstruction.py) checks that the trial and sample tables match the randomized schedule. A new trial cannot silently replace an omitted ID. The [trial table](../../results/simulation/reconstruction/trials.csv) leaves measured force, object displacement, retention and video fields blank.

The [physical trial audit](../../software/bench/trials.py) separates missing slots, invalid recordings and valid outcomes. Its [tests](../../software/tests/test_bench.py) reject broken replacement links, duplicate identities and changes to frozen inputs. A valid failed attempt cannot be replaced.

## Verification

Six additional [trial accounting tests](../../software/tests/test_bench.py) used temporary synthetic recordings. All-OPEN traces, unknown states and a STOP followed by a damaged row now stop analysis. A valid terminal fault still counts as a failed trial. A peak of 999 counts recorded 20 ms after a 10 s trial left the in-window peak unchanged. The [audit report](../reports/optimization.md#trial-evidence) defines the observation window.

The [interval table](../../results/simulation/reconstruction/intervals.csv) records every opportunity. A missing return has a zero return flag and a blank onset. An immediate return has onset zero. The audit retains both missed M2 intervals in the 400-interval denominator.

```sh
python3 software/check_reconstruction.py
python3 software/run.py --test-only
```

## Remaining work

Physical collection and video reconciliation are pending. The absence of a measurement cannot be recoded as a successful or failed grasp.
