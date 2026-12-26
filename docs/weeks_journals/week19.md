# Week 19 — Manuscript and reproducibility

**Scheduled interval**  Mar 1 – Mar 7, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can the reported equations, figures and numerical comparisons be traced to archived outputs?

## Implementation

[report.py](../../software/report.py) draws the [research manuscript](../reports/contact-control.pdf), [M2 revision study](../reports/m2-refinement.pdf) and [verification supplement](../reports/verification.pdf) from the saved results. The [data manifest](../reports/data.sha256) identifies the input files. Rendering is optional and uses the environment in the [report instructions](../reports/README.md).

[study_report.py](../../software/study_report.py) renders the [eight-page research draft](../reports/grasp-study-draft.pdf) after checking the historical files and [30 new exports](../reports/studies.sha256). The [methods supplement](../reports/grasp-study.md) gives the scoring rules and describes unsuccessful checks and corrections.

## Verification

The [single-command check](../../software/verify.py) validates data digests, relative document links and the 20 scheduled intervals, including the December to January boundary. Its [negative controls](../../software/tests/test_integrity.py) use disposable copies. The [continuous verification workflow](../../.github/workflows/verify.yml) runs the same standard checks in a clean Linux checkout.

The report generator checks 33 input digests before rendering. The [archive](../reports/archive/7017d21/) retains the original 22 digests and both earlier PDFs. Check mode compares the three previous PDFs byte for byte in the reference environment. The data audits remain available without ReportLab.

```sh
python3 software/verify.py --full
python3 software/check_results.py
python3 software/check_reconstruction.py
python3 software/check_refinement.py
python3 software/report.py --check
python3 software/study_report.py --check
```

## Remaining work

A physical manuscript will require a documented sample of actual attempts, including invalid recordings, hardware limitations and uncertainty.
