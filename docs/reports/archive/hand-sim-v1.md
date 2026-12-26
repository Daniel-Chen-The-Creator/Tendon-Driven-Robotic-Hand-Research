# HandSim v1 verification record

The initial acceptance run established the M0/M1 synthetic reference before contact maintenance was introduced. The [current verification supplement](../verification.pdf) covers the subsequent comparison and revision studies.

## Source and integration

The original package contained 27 regular files, including the manifest. All 26 listed entries passed their integrity checks. Extraction checked paths, file types, duplicate entries, declared sizes and CRCs. The package SHA-256 was `200e6f04c90422cbfea0c42e2b8389eb75d58b78b9e58e1e573b79cf21bc3950`.

The supplied research inventory matched 15 files at the [handoff commit](https://github.com/Daniel-Chen-The-Creator/Tendon-Driven-Robotic-Hand-Research/tree/daf8b2563dc2f45da856cac492ef86a14754efda). The simulation sources already matched the handoff. The [integrated baseline](https://github.com/Daniel-Chen-The-Creator/Tendon-Driven-Robotic-Hand-Research/tree/97b06916d6477fa0730989781a24d0e32ce9b1bc/software) includes the subsequent corrections.

## Regression evidence

The supplied implementation passed its seven C++ and 13 Python tests. Expanded tests applied to that implementation identified five affected Python test methods, with 21 failed assertions and one unexpected exception across their cases. These counts describe a historical negative control.

| Failure class | Correction |
|---|---|
| Partial or oversized requests | The adapter validates the complete, canonical line before advancing any channel. |
| Incomplete or malformed replies | The host checks the exact echo, field count, state, fault and command range. |
| Unresponsive child process | Bounded reply and process-exit waits terminate a stalled process. |
| Inconsistent recorded telemetry | The validator replays shaft motion and sensing, checks channel alignment and verifies final release. |

The corrected baseline passed nine C++ and 20 Python tests. Later versions extend those checks. The [current tests](../../../software/tests/) retain coverage of the baseline behavior.

## Reference outputs

The 40 whole-hand cycles contain 200 finger summaries and 130,000 samples. Every finger contributed 500 samples in the common [1.40, 11.40) s HOLD window. All 200 ended open. In the first M1 cycle, thumb through little finger confirmed contact at 660, 720, 600, 780 and 860 ms.

The [raw traces](../../../results/simulation/traces.csv), [summaries](../../../results/simulation/summary.csv), [index-finger curves](../../../results/simulation/index.svg) and [original replay](../../../results/simulation/replay.html) matched their supplied counterparts byte for byte. Additional checks compared 6,500 replay readings and 2,904 plotted points across eight series with the recorded data. The [reference digests](../../../software/tests/baseline.json) remain fixed.

The host simulation opens no serial ports. Neither contact confirmation nor remaining in the HOLD state establishes object retention or measured force.
