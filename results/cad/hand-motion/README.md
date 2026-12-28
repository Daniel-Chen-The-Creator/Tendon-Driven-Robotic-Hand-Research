# Five-finger motion and interference in CAD

**Can the fingers close together, and can the thumb reach the index finger?** All five digits flexed together in the tested rigid assembly. The closest thumb and index pad surfaces in the pinch attempt remained 54.193 mm apart. At the base of the thumb, a further 0.01° of opposition from 62.83° to 62.84° changed the interference result.

The checks on 2026-12-28 covered rigid geometry in Onshape. No physical hardware was tested. The MuJoCo study in this repository uses separate, simplified geometry.

## Assembly and method

The mechanical design comes from [JulianLee-07/Robotic-Hand](https://github.com/JulianLee-07/Robotic-Hand/tree/637a7d38df73d9b951980cfc9f2856b0dc0b58e2/cad). This analysis covers the palm, the wrist and three components per digit. It excludes the servo assembly. The data files below contain measurements only.

The reconstructed Onshape assembly fixes the palm, fastens the wrist to it and uses 15 revolute mates. The thumb base rotates about a concentric axis. The other 14 mates represent flexion about axes inferred from the original assembly constraints and stop surfaces. Assembly corrections aligned the wrist and middle finger, located flexion axes at the theoretical stop intersections and seated the thumb segments against the cable hole rims. The solid shapes were unchanged.

Named positions set all 15 angles in the top-level assembly. A separate readback captured the solved angles. Each interference check included all 17 instances. Positive angles flex the fingers toward the palm or rotate the thumb into opposition. Each digit completed two cycles from zero through intermediate and deep flexion and back. After each return, all 15 axes read 0° at the displayed precision.

| Digit | Joint order | Half step (°) | Deep step (°) | Single-digit checks with overlap |
|---|---|---|---|---|
| Thumb | CMC / MCP / IP | 31 / 12.5 / 25 | 62 / 25 / 50 | 3 of 35, all in separate CMC tests |
| Index | MCP / PIP / DIP | 12.5 / 25 / 25 | 25 / 50 / 50 | 0 of 10 |
| Middle | MCP / PIP / DIP | 12.5 / 25 / 25 | 25 / 50 / 50 | 0 of 10 |
| Ring | MCP / PIP / DIP | 12.5 / 25 / 25 | 25 / 50 / 50 | 0 of 10 |
| Little | MCP / PIP / DIP | 12.5 / 25 / 25 | 25 / 50 / 50 | 0 of 10 |

CMC denotes the thumb base and MCP the knuckle. PIP and DIP are the proximal and distal interphalangeal joints. The thumb has one interphalangeal joint (IP).

## Where motion stopped

With the other 14 angles at zero, the thumb base overlapped the palm wall at 63°, 62.9° and 62.84°. Returning to 62°, 62.8° and 62.83° respectively cleared each overlap. Records 71–80 in [checks.csv](checks.csv) preserve the search order. The estimated base clearance at 62.83° is only about 0.00052 mm. These sampled boundaries provide no allowance for manufacturing variation or joint play.

In the partial grip, the smallest distal segment to palm distance was 26.601 mm at the little finger. Adjacent long fingers came within 5.148 mm near their bases. The pinch attempt used an index finger at 25° / 50° / 50° and a thumb at 62.83° / 25° / 50°. The other three fingers stayed open. The pad separation suggests reviewing thumb placement and axis orientation alongside the local wall clearance.

## Data and checks

| File | Coverage | How to read it |
|---|---|---|
| [checks.csv](checks.csv) | 103 angle readbacks after the seating correction, including repeats | The original log starts this stage at record 14. Records 1–13 cover earlier setup and are excluded. Of 85 full checks, 82 were clear and three found the same pair. The other 18 rows contain angle readbacks only. Blank pose names denote temporary tests. |
| [poses.csv](poses.csv) | 10 saved poses | Each pose was applied again after reopening the workspace. All 10 passed the separate 17-instance checks. The final pose was Home. |
| [clearances.csv](clearances.csv) | 42 distances from three STEP exports | Each part row compares two complete solids. Each digit row includes all three components of each digit, including the thumb base. Values are in millimetres. The pinch measurement also agreed with the Onshape face measurement to 0.001 mm. |
| [sweep.csv](sweep.csv) | 66 additional poses computed locally | Samples 0–62 interpolate all joint angles from Home to the partial grip. Samples 63–65 hold 14 angles fixed and increase thumb opposition to 62.5°, 62.8° and 62.83°. |

The local sweep used rigid transforms of the exported Home solids. Transformed centroids agreed with the separate grip and pinch exports within 0.001 mm. Of 8,976 pair checks, bounding boxes separated 7,359. Open CASCADE solid intersections or reuse at equivalent relative poses accounted for the other 1,617. No sampled pair produced positive intersection volume on this path. Repeating the solid calculations requires the original geometry and assembly setup.

The test angles were commanded independently. The results cover discrete samples only. Rated travel, tendon coupling, spring return, friction, printed fit, torque and physical grasp force remain unverified.
