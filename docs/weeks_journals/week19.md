# Week 19 — Manuscript and reproducibility

**Scheduled interval**  Mar 1 – Mar 7, 2027

**Scope**  Scheduled milestone with software evidence

## Research question

Can the reported equations, figures and numerical comparisons be traced to archived outputs?

## Implementation

[report.py](../../software/report.py) draws the [research manuscript](../reports/contact-control.pdf) and [verification supplement](../reports/verification.pdf) from the saved study. The [data manifest](../reports/data.sha256) identifies the input files. Rendering is optional and uses the environment in the [report instructions](../reports/README.md).

## Verification

The report generator checks all 22 input digests before rendering. Its check mode compares the PDF bytes in the reference environment. The data audits remain available without ReportLab.

```sh
python3 software/check_results.py
python3 software/check_reconstruction.py
python3 software/report.py --check
```

## Remaining work

A physical manuscript will require a documented sample of actual attempts, including invalid recordings, hardware limitations and uncertainty.
