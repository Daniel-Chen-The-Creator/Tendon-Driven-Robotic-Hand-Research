# Control and measurement checks

All records in these checks are synthetic. The starting point is [revision 4b4907d](https://github.com/Daniel-Chen-The-Creator/Tendon-Driven-Robotic-Hand-Research/tree/4b4907d338cddca14267371d4743d5d1f31228b5). The original [33 exports](data.sha256) and [30 study files](studies.sha256) retain their published digests.

## Trial evidence

The [trial audit](../../software/bench/trials.py) checks the controller state throughout the unsupported interval. A valid trial must have continuous HOLD or a latched terminal FAULT. An observed failure remains in the denominator. Contradictory records stop analysis for reconciliation.

| Synthetic trace | Previous result | Revised result |
|---|---|---|
| All 501 frames in HOLD, peak 100 ADC counts | Accepted | Accepted |
| All 501 frames in OPEN | Scored as a success | Rejected |
| Unrecognized state | Scored as a success | Rejected |
| STOP followed by a truncated row, claimed synchronization failure | Excluded | Review required |
| Peak of 999 counts at 10.02 s after a 10 s interval with a peak of 100 | Peak 999 | Peak 100 |

The window includes the sample at zero and the final unsupported sample at the reported duration. Post-trial samples remain in the original recording. Six new [regression tests](../../software/tests/test_bench.py) also cover fault persistence, trial identity, the exact endpoint and missing frames. The full 24-test bench suite passed. A software check cannot determine the position of an object from a state label.

Run `python3 software/run.py --test-only --sanitize` from the repository root. The [trial protocol](../bench/study.md) specifies independent evidence of displacement.
