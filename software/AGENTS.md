# Working on the robotic hand

- Read this directory's README and sim/profile.json. The current baseline is an offline host simulation with a reusable C++ controller.
- From the repository root run `python3 software/run.py --test-only` for focused checks and `python3 software/run.py` after integration. Include failing tests, corrections, and remaining limitations in the report.
- Keep published specs, approximate graph readings and fixture assumptions distinguishable. Label simulated logs synthetic. Do not report a software hold as successful grasp retention.
- Preserve the M0/M1 comparison when developing M2. Add regression tests for any new mode and keep the existing paired cases reproducible.
- Keep generated outputs under results/simulation, separate from experimental measurements. The baseline opens no serial ports and sends no motor commands.
