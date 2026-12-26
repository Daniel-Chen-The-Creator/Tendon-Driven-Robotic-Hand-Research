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

## Contact at the travel limit

In the original stress model, the Python reference rejected the first reading taken at maximum closure. The C++ controller accepts up to three. A common [Python approach model](../../software/sim/approach.py) now serves the gain sweep, tuning runs, uncertainty study and planar simulation. The [independent auditor](../../software/check_studies.py) checks timing and the contact anchor directly from the trace.

With 60 zero readings followed by three readings of 310 counts, the request first reaches 600 at 1.18 s. The controller reads the three qualifying samples at 1.20, 1.22 and 1.24 s. It enters HOLD at 1.26 s. A missing third confirmation invokes NO_CONTACT at 1.24 s and cannot be repaired by a later reading.

The [boundary tests](../../software/tests/test_approach.py) enumerate all 32 sequences of 299 and 300 counts over the five critical ticks for M1, M2, M2R and M2P. All 128 combinations agreed on contact or fault timing. The unchanged C++ implementation serves as the reference. The first M1 fixture retained confirmation times of 660, 720, 600, 780 and 860 ms in digit order. M2 retained 400 of 400 recoveries on the original disturbed grid.

## Reproducibility

The [verification command](../../software/verify.py) checks the two original manifests against fixed digests and then checks every listed file. It rejects a repeated path, an altered manifest, a changed data file or a path outside the simulation directory. The [negative controls](../../software/tests/test_integrity.py) use temporary synthetic files.

The [workflow](../../.github/workflows/verify.yml) runs with read-only repository access. A standard run also compiles the native controller, executes the host and viewer tests and checks all 20 journal periods against the October 26, 2026 start. The optional full run rescores saved traces. File hashes establish byte identity. The separate numerical checks test the interpretation of those bytes.

The generated exports in `results/simulation` are marked with the [Linguist generated attribute](https://github.com/github-linguist/linguist/blob/main/docs/overrides.md#generated-code). Source templates, simulation code, firmware and tests retain their ordinary language classifications.
