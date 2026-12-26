# Contact control in a tendon-driven robotic hand

All results in these reports come from a deterministic five-finger simulation. Physical grasp retention, object displacement and calibrated force remain unmeasured.

## Reports

| Document | Scope |
|---|---|
| [Contact recovery under bounded feedback](m2-refinement.pdf) | Four pages on SIM-058 and SIM-070, the effect of one additional command, controller selection and seven disturbance amplitudes. |
| [Bounded feedback for fingertip contact control](contact-control.pdf) | Nine-page manuscript on the model, the original M0/M1/M2 comparison, reconstruction and the M2R evaluation. |
| [Verification of the contact-control simulation](verification.pdf) | Three pages on reference hashes, protocol corrections, regression tests, the replay audit and clean builds. |
| [Reconstruction from synthetic traces](reconstruction.md) | Parameter identification from M0, prediction of withheld signals and the 120 original virtual trials. |
| [M2R methods and data](refinement.md) | Matched scenarios, analysis definitions, record formats and reproduction commands. |
| [Previous editions](archive/7017d21/) | The two original PDFs and 22-file data manifest from commit `7017d21`. |
| [HandSim v1 verification record](archive/hand-sim-v1.md) | Original package checks, baseline regressions and M0/M1 replication. |

## Reading the data

Download the [standalone replay](../../results/simulation/refinement/replay.html) and open it locally. The initial frame shows the first 413-count excursion of the ring finger. Select **SIM-070 · Middle** for the second case. **Show single-step diagnostic** adds a separate Python simulation that held the command unchanged at 3.60 s. The two diagnostic traces are excluded from every controller result.

| Question | Evidence |
|---|---|
| Which samples interrupted the two runs? | [Original and revised traces](../../results/simulation/refinement/case_traces.csv) and [single-step intervention](../../results/simulation/refinement/probe.csv) |
| How did the original controls compare? | [Scene contrasts](../../results/simulation/comparison/paired.csv), [M2 sensitivity](../../results/simulation/comparison/sensitivity.csv) and [original three-mode replay](../../results/simulation/comparison/replay.html) |
| Which results informed controller selection? | [Thirty settings](../../results/simulation/refinement/tuning.csv) and [paired placement differences](../../results/simulation/refinement/contrasts.csv) |
| Which intervals changed status? | [Gains and losses](../../results/simulation/refinement/changed_returns.csv) and [all 8,800 intervals](../../results/simulation/refinement/intervals.csv) |
| Where are the source records? | [Fixed grid](../../results/simulation/comparison), [reconstruction](../../results/simulation/reconstruction) and [revision study](../../results/simulation/refinement) |

## Reproducing the reports

Run from the repository root. The [simulation instructions](../../software/README.md) explain how to regenerate the datasets. The commands below audit the saved files before rendering.

```sh
python3 software/check_results.py
python3 software/check_reconstruction.py
python3 software/check_refinement.py
node --test software/tests/*.test.js
python3 -m pip install -r software/requirements-report.txt
python3 software/report.py
python3 software/report.py --check
```

The [report generator](../../software/report.py) checks all 33 files in the [SHA-256 manifest](data.sha256). A mismatch requires review of the affected numerical results. Check mode compares the three locally rendered PDFs with the saved editions. The reference build used ReportLab 4.4.10, Helvetica Neue and Menlo on macOS. Linux uses Liberation Sans and Liberation Mono. Font changes can affect wrapping and file bytes.

The [research handbook](../Solo_Five_Finger_Robotic_Hand_Academic_20_Week_Handbook.pdf) defines the project plan. The [weekly journal](../weeks_journals/) connects the scheduled milestones to the programs and evidence.
