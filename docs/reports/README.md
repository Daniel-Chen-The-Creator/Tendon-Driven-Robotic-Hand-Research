# Contact-control studies

[Research manuscript](contact-control.pdf) · [Verification supplement](verification.pdf) · [Interactive replay](../../results/simulation/comparison/replay.html)

The manuscript compares three controllers under matched conditions. It also examines the sensitivity of M2 to larger gap changes and estimates contact geometry from M0 traces. The supplement records baseline reproduction, controller timing, protocol corrections and validation. All numerical outcomes are synthetic.

## Evidence

| Section | Primary files |
|---|---|
| Methods, pp. 2–3 | [Model parameters](../../software/sim/profile.json), [controller](../../software/firmware/finger_controller.h), [gain sweep](../../results/simulation/comparison/gains.csv) |
| Paired outcomes, p. 4 | [Scene contrasts](../../results/simulation/comparison/paired.csv), [overall results](../../results/simulation/comparison/metrics.json) |
| Recovery and limits, pp. 5–6 | [Finger summaries](../../results/simulation/comparison/summary.csv), [amplitude sensitivity](../../results/simulation/comparison/sensitivity.csv) |
| Reconstruction, p. 7 | [Estimation method](../../software/RECONSTRUCTION.md), [validation](../../results/simulation/reconstruction/validation.csv), [intervals](../../results/simulation/reconstruction/intervals.csv) |
| Verification, pp. 1–2 | [Original summaries](../../results/simulation/summary.csv), [reference hashes](../../software/tests/baseline.json), [tests](../../software/tests) |

## Regeneration

Run from the repository root with the supplied results or regenerate them using the [simulation instructions](../../software/README.md) and [reconstruction instructions](../../software/RECONSTRUCTION.md). The report generator requires ReportLab. The simulation has no third-party Python dependencies.

```sh
python3 -m pip install -r software/requirements-report.txt
python3 software/check_results.py
python3 software/check_reconstruction.py
node --test software/tests/replay.test.js
python3 software/report.py
python3 software/report.py --check
```

The optional replay tests use Node.js with its built-in test runner. [The generator](../../software/report.py) checks the 22 files in the [data manifest](data.sha256) before writing either PDF. A change in those files requires review of the numerical interpretation. The reference PDFs use ReportLab 4.4.10 with Helvetica Neue and Menlo on macOS. Linux rendering uses Liberation Sans and Liberation Mono. Font changes affect line wrapping and file bytes. Check mode compares the locally rendered bytes with the saved PDFs in the same environment.
