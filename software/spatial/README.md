# Articulated hand model

This optional experiment tests whether a planar control comparison transfers to a freely rotating block. It uses a new, deliberately simplified geometry. There are no dimensions derived from the native SOLIDWORKS files. The mechanical design credit on the [project page](../../README.md) applies to the original hardware.

## Geometry and loading

The [fixture](../../results/simulation/spatial/fixture.xml) has five digits, three hinges per digit and a block with three translations and three rotations. The nominal pose places four parallel fingers opposite a thumb with fixed opposition. Each digit moves in its own flexion plane. The block couples the digits. The static palm contacts the block below the grasp. The collision masks omit finger self-contact. A sampled palm load of at least 1 mN is reported as palm contact.

The [model generator](model.py) uses three straight capsules per digit. Each [fixed tendon](https://mujoco.readthedocs.io/en/3.3.7/XMLreference.html#tendon-fixed) has excursion equal to the sum of joint angle times moment arm. The arms are 6, 4.5 and 3 mm, scaled by 1.4 at the thumb. A position actuator supplies nonnegative tension up to 36 N. The 600-unit command maps to 8.4 mm of excursion at the thumb and 6.0 mm at each other digit. This maps a normalized command to an idealized actuator and omits shaft inertia, backlash and cable routing. These values are simulation inputs only.

Springs return the joints. Stiffness is 0.08 N m/rad and damping is 0.006 N m s/rad. Each hinge has a modeled range from −0.03 to 1.40 rad. The [soft constraints](https://mujoco.readthedocs.io/en/3.3.7/computation/index.html#constraint-model) can allow small excursions outside the limits. The greatest sampled excess was 6 mrad. The solver uses gravity of 9.80665 m/s², an elliptic contact cone and implicitfast integration. The floor of the grasp is the static palm.

The initial centre height is 77 mm. The block height and depth are 80 and 90 mm. Width, friction, mass and lateral offsets are listed in the [design](../../results/simulation/spatial/design.json). A positioning weld holds the block until 1.40 s. Half the trials receive a downward 0.70 N force from 3.20 to 3.40 s. All apply the release command at 11.40 s unless a fault terminates the trial. The weld stays off after release.

## Sampling and scoring

At each 20 ms boundary, support and external loads are updated. [Forward dynamics](https://mujoco.readthedocs.io/en/3.3.7/APIreference/APIfunctions.html#mj-forward) refreshes the contact solution at the current posture. The sum of normal forces on the three links of each digit enters the original synthetic resistance curve. This lumped observation omits the location dependence of a physical sensor. A load outside the upper interpolation domain sends −1 to the native program and causes a sensor fault.

The [native bridge](bridge.cpp) accepts consecutive S1 frames over local process pipes. It applies the existing controller to all five inputs and returns states, faults, commands and filter diagnostics. The first fault stops integration before any newly computed command is applied. A blank displacement outcome denotes an incomplete cycle. The combined qualification count requires a complete cycle with release and a maximum sampled centre drop at most 5 mm during unsupported HOLD. The 20 mm planar catch is absent. The 3D test records actual contact with the palm proxy. The studies differ in geometry, modeled actuation, sensing and event sampling.

[Trial records](../../results/simulation/spatial/trials.csv) include incomplete cases. [Group means](../../results/simulation/spatial/summary.csv) for travel and force include only complete cycles. [Resolution pairs](../../results/simulation/spatial/resolution.csv) retain cases with differing fault status. The [sampling diagnostic](../../results/simulation/spatial/sampling.csv) records a development case with jitter phase 2 and marker seed 125. The prior cached contact state and the refreshed state use identical initial conditions. These two runs are separate from the main grid.

## Verification

Run these commands from the repository root. The first command builds a C++ reader, replays all controller inputs and validates the archive with ordinary Python. It requires no physics package.

```sh
python3 software/spatial_study.py --audit
```

For full reintegration, use a separate Python 3.11 environment and the [pinned packages](../requirements-spatial.txt). No renderer or graphics window is required. Exact regeneration was tested on the original platform. Contact dynamics can differ with numerical libraries and architecture.

```sh
python3.11 -m venv .venv-spatial
.venv-spatial/bin/python -m pip install -r software/requirements-spatial.txt
PYTHONPATH=software .venv-spatial/bin/python -m spatial.physics_tests
.venv-spatial/bin/python software/spatial_study.py --check --workers 4
```

The solver tests check free fall, static palm reaction, weld release, tendon excursions, torque and tension limits. [Standard regression tests](../tests/test_spatial.py) also reject malformed frames, invalid geometry, changed loads, inconsistent angles and missing releases. Both test paths are offline after dependency installation.

## Early overload study

The [transient comparison](../transients.py) keeps the controller at 20 ms and varies the mechanical step from 500 to 15.625 µs. Two complete grids supply the original histories. Four finer runs per configuration stop at 1.88 s or the first fault. The bridge accepts this shortened cycle only with `--transient`. An early record cannot establish ten-second retention.

```sh
python3 software/transients.py --audit
.venv-spatial/bin/python software/transients.py --check --workers 4
```

The [profile table](../../results/simulation/transients/profiles.csv) lists each observed peak. Read the mask after the leading b from left to right in descending order of step size. A one means that at least one digit triggered an overload.
