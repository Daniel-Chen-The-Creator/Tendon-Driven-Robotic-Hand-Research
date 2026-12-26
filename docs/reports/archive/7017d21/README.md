# Original contact-control reports

This directory preserves the files as published in [commit 7017d21](https://github.com/Daniel-Chen-The-Creator/Tendon-Driven-Robotic-Hand-Research/tree/7017d211d0d2bdf8836d970b3ce58befe26ffeff/docs/reports).

- [Original manuscript](contact-control.pdf)
- [Original verification supplement](verification.pdf)
- [Original data manifest](data.sha256)

The manuscript reports 398 returns in 400 disturbed intervals on the reconstructed placements. The [current study](../../m2-refinement.pdf) retains those results and adds a separate M2R comparison.

Verify the original 22 exports from the repository root.

```sh
shasum -a 256 -c docs/reports/archive/7017d21/data.sha256
```
