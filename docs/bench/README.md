# Bench preparation and data acquisition

The hand is unassembled. The two Classic Nano sketches have passed target compilation. No board has been programmed or tested. No voltage, pulse interval, sensor response or grasp outcome has been measured. The [physical study design](study.md) remains prospective.

## Offline rehearsal

From the repository root, use Python 3.9 or later. These commands require no connected equipment. The destination must be new. Local captures, videos and derived bench records belong under the ignored `bench-data/` directory.

```sh
python3 software/bench_tools.py demo bench-data/rehearsal
python3 software/bench_tools.py inspect bench-data/rehearsal/index-validation-1
python3 software/bench_tools.py plan bench-data/planned-study
```

The [generator](../../software/bench/demo.py) creates 20 synthetic F1 streams of 800 frames each. It passes the data through the same decoder and reference-load analysis used for the passive logger. Inspect `analysis/index.svg` for the raw and smoothed response and `analysis/diagnostics.csv` for repeatability. The artificial loads and signals exercise the software. Exclude this directory from any physical analysis.

## Hardware and isolation

| Component | Role and verification before use |
|---|---|
| Classic Nano A000005 | Confirm the exact board and pinout. The logger needs A6 in addition to A0–A3. |
| Five installed force-sensitive resistors | Record the part and serial or inventory ID, cap, backing, adhesive, active contact area, excitation, ADC reference and measured divider resistance for each channel. |
| PCA9685 breakout | Confirm the address, logic level, output polarity and pull resistors against the installed board. Inspect its output on an oscilloscope with actuators disconnected. |
| Six positional servos | Channel 0 rotates the thumb. Channels 1–5 flex the fingers. Verify each part individually, starting with one mechanically isolated unit. |
| Power and protection | Independent switched, fused and current-limited actuator supply, rated wiring and connectors, verified physical disconnect, fixture guards and catch tray. |
| Measurement | Reference loads with known uncertainty, a repeatable loading fixture, scope, current and temperature monitoring, alignment jig and a camera with an in-plane length reference. |

The [Nano pinout](https://docs.arduino.cc/resources/pinouts/A000005-full-pinout.pdf) reserves A4 and A5 for the I²C bus in this design. The [breakout pin guide](https://learn.adafruit.com/16-channel-pwm-servo-driver/pinouts) distinguishes logic VCC from the V+ rail and describes the active-low output-enable input. The cited breakout pulls OE low by default. During reset the microcontroller may leave OE undriven. An independent physical actuator disconnect is essential.

| Classic Nano | Connection | Function |
|---|---|---|
| A0, A1, A2, A3, A6 | Thumb, index, middle, ring, little finger divider nodes | Channels in F1 order |
| A4, A5 | PCA9685 SDA, SCL | Logic bus, default address `0x40` on an unmodified reference board |
| D7 | PCA9685 OE | High requests disabled outputs after initialization |
| D2 | Normally open hold switch to ground | Input with internal pull-up. The operator must release the switch before arming. |
| Logic supply, GND | VCC and common signal ground | Confirm compatibility with the actual breakout. |
| Independent actuator supply | Physical disconnect and protected V+ distribution | Route motor current outside the Nano, USB rail and sensor wiring. |

**Keep actuator power isolated during wiring, reset, firmware changes, serial reconnection and passive capture.** Secure the fixture, remove tendons, keep people clear of the mechanism and test the disconnect before any powered mechanical trial. Do not route motor current through a USB port or the Nano. Select protective devices and supply capacity from verified component ratings and measured demand. See the [driver power guide](https://learn.adafruit.com/16-channel-pwm-servo-driver/hooking-it-up) and the actual actuator specification. The [TowerPro MG90S reference](https://towerpro.com.tw/product/mg90s-3/) gives performance data at stated test conditions. Those data do not establish safe endpoints for an individual unit.

### Sensor divider

For a rising signal, connect the FSR between the verified excitation rail and its analog input, and the measuring resistor between that input and ground. Repeat for each sensor. The nominal relationship is `Vnode = Vexc × Rm / (Rfsr + Rm)`. Check the ADC input range and worst-case current with the actual resistor tolerance, excitation and smallest loaded area. Interlink specifies a current density below 1 mA per square centimetre of applied load area in the [FSR 400 integration guide](https://www.interlinkelectronics.com/downloads/integration-guides/fsr-400-series-integration-guide.pdf). The simulation's 10 kΩ divider is a modeling assumption. Establish the installed operating range independently.

## Compile without uploading

The reproducibility build used Arduino CLI 1.6.1, `arduino:avr@1.8.8` and the bundled Wire library. The two programs are separate sketches. Loading one replaces the other. The commands below compile only, with the AVR core already installed.

The [native integration tests](../../software/tests/test_firmware.py) execute both sketch loops against an in-memory [pin, serial and I²C interface](../../software/tests/nano/). They check the F1 stream directly with the Python decoder, verify the distributed disabled configuration and exercise error paths on a temporary dummy register bank. These checks cannot measure electrical timing or actuator behavior.

```sh
arduino-cli compile --fqbn arduino:avr:nano:cpu=atmega328 --warnings all software/firmware/bench_logger
arduino-cli compile --fqbn arduino:avr:nano:cpu=atmega328 --warnings all software/firmware/servo_check
```

## Passive FSR capture

The [logger](../../software/firmware/bench_logger/bench_logger.ino) reads each of five inputs twice after multiplexer selection and retains the second conversion. The frame timestamp precedes the scan. There is one frame per nominal 20 ms and no burst catch-up. Inputs are sequential. The sketch sends at 115200 baud, 8N1, without a command parser or servo output.

```text
F1,sequence,millis,thumb,index,middle,ring,pinky,sum8
```

Fields are canonical unsigned decimal integers. The final field is the sum of ASCII bytes through the last digit of the pinky field, modulo 256. The comma preceding the sum is excluded. LF and CRLF are accepted. Frame checks also cover sequence continuity, 32-bit rollover, a 20–25 ms sampling interval, 10-bit range, and complete lines. The checksum detects some transport errors. Archive the original bytes and manifest separately.

With an isolated passive logger and its port explicitly identified, replace the angle-bracket placeholders before running the capture command.

```sh
python3 software/bench_tools.py capture bench-data/session-A/record-01 \
  --port '<verified logger port>' --samples 3000 --session session-A \
  --mount mount-A --revision '<board revision>'
python3 software/bench_tools.py inspect bench-data/session-A/record-01
```

The [POSIX reader](../../software/bench/capture.py) opens only the named device and issues no writes. Opening a serial device can reset a board. Run this command only against the isolated F1 logger. The alternative `--stream FILE` treats a file as synthetic. A missing, corrupt, delayed or partial frame ends the attempt and retains received bytes, accepted rows and an error record. A five-second idle interval ends a live read. An incomplete attempt cannot enter calibration. A new attempt requires a new directory.

Each record contains `frames.bin`, `samples.csv` and `capture.json`. The manifest includes SHA-256 hashes, provenance, session, mount, hardware revision and rail counts. Inspection replays the binary stream and compares all columns. `sample_index` is the zero-based row number. `index` is the index finger.

## Installed-sensor characterization

1. With the fixture fixed, record unloaded baselines, ascending known loads, held plateaus, descending loads and a return to zero. Preserve settling periods in the raw record. Use the same contact cap, location and off-axis constraint throughout. Choose durations and settling criteria in the pilot.
2. Copy [segments.csv](segments.csv) beside the capture directories. Each row identifies one steady interval. Use a relative `capture` directory, a `finger` from the F1 order, a `partition`, a positive repeat number, `up` or `down`, the independently applied load in N, `first` inclusive, `stop` exclusive and a traceable `standard_id`. Keep the load standard's certificate and uncertainty with the session record.
3. Use zero and at least two positive levels. Each sweep includes the entire ascending list followed by its reverse, including distinct top and bottom plateaus. Supply at least two `fit` sweeps and one independent `validation` sweep on the same mount. An additional `remount` sweep on a second mount estimates placement sensitivity. Use at least 50 retained samples per segment, with longer observations for creep. Segments cannot overlap. Use a single standard and hardware revision per sheet.
4. Run the command below on the assigned sheet. Confirm the response direction, distribution, saturation, hysteresis, drift, reference uncertainty and held-out error before selecting any working range. Repeat after changes to the sensor stack, wiring or load applicator.

```sh
python3 software/bench_tools.py calibrate bench-data/session-A/segments.csv bench-data/session-A/analysis
```

For a single-finger pilot use `--finger index` and a sheet containing only that finger. The [analysis code](../../software/bench/calibrate.py) rejects mixed provenance, incomplete sweeps, nonmonotonic medians, clipping under load and reused intervals. It produces the following outputs.

| File | Interpretation |
|---|---|
| `segments.csv` | Segment median, standard deviation, extrema and mean of final ten samples minus mean of first ten. |
| `response.csv` | Median of fit-segment medians at each reference level, directional medians and between-segment standard deviation. |
| `diagnostics.csv` | Maximum zero-load standard deviation, absolute drift, matched loading–unloading gap and held-out or remount RMSE in ADC counts. An absent remount result stays empty. |
| One SVG per finger | Raw counts and a half-weight moving average reset per segment, plus directional medians over the known loads. |
| `manifest.json` | Input sheet and output hashes with the source classification. |

Normalization uses the difference from the fitted zero divided by the fitted span. Values outside [0, 1] remain visible. The program compares ADC responses at known loads. It neither inverts unknown signals into newtons nor certifies sensor accuracy.

## Single-servo diagnostic

The [diagnostic](../../software/firmware/servo_check/servo_check.ino) ships with `enabled=false` and no endpoint values. It cannot arm in this configuration. Only a reviewed commissioning copy may carry verified limits for the identified actuator and channel. The virtual closure range in the simulator has no mapping to physical pulse endpoints.

- Verify the supply disconnect, harness isolation, guard and switch while unpowered. Connect no motors for the logic test. Check the driver clock, period, polarity, startup, shutdown and actual waveform on a scope. The prescale of 121 assumes a nominal 25 MHz clock. See the [PCA9685 register specification](https://www.nxp.com/docs/en/data-sheet/PCA9685.pdf).
- Obtain a conservative rest and allowed interval from independent characterization of the specific unit. Verify the waveform without the servo connected. Record actual values in [servo-log.csv](servo-log.csv). The diagnostic supplies no automatic sweep and cannot discover mechanical limits.
- In an enabled commissioning build the program checks the configured range, disables all 16 channels on initialization, reads back registers and accepts single bytes with line endings disabled. The hold switch must first be released. A fresh `A` while pressed requests rest. A `+` or `-` changes one driver tick with at least 150 ms between changes. A period serves as a heartbeat. Releasing the switch, 800 ms of inactivity while armed, a range violation, an unknown byte such as `X`, queued input or a detected bus failure latches the output off. A reset requires a new logic check with actuator power isolated.
- Test single-byte behavior, timing, release and all failure paths with the scope before a supervised, isolated one-servo trial. The [software gate](../../software/firmware/servo_check/gate.h) does not detect a stalled processor, broken OE wire or all supply faults. OE removes the requested signal only. The physical disconnect must remove actuator energy independently.

Stop on unexpected motion, overheating, binding, supply instability, loss of monitoring or a failed interlock. The diagnostic covers a single isolated actuator. System integration still needs verified release behavior, device-specific limits, synchronized telemetry, fault handling and supervised pilot tests before the [formal study](study.md).
