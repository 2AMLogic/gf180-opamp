# `sim/slew-swing-power/` — slew rate / output swing / quiescent power

Spec-row evidence for three ratified rows of `spec/target-spec.md` §2 —
**slew rate** (≥ 10 V/µs), **output swing** (≥ 2.3 Vpp, stretch ≥ 2.6 Vpp)
and **quiescent power** (≤ 350 µW at the worst corner) — measured on the
**committed sized schematic** across the full ratified grid (issue #44;
tracker #7 item 5). It is the large-signal / DC sibling of
[`../gain-gbw-pm/`](../gain-gbw-pm/README.md) and follows its layout:
`testbench/`, a `run_*.py` driver on `sim/harness.py`, `records/`,
`netlist-snapshots/`, a no-simulator unit-test file.

The bounds are the ratified ones; this experiment never edits them. A row
that misses is a *result* — recorded as measured, with its binding corner,
and handed to its own design issue (as #42 did for phase margin), not
resized here.

## What is measured

- **Device under test**: `design/netlist/opamp_two_stage.spice`, included
  as-is (through the same `subckt_from_export()` conversion the sibling
  experiment and `design/check_dc_op.py` use) and instantiated as
  `Xdut vdd 0 vinp vinn vout ibias opamp_two_stage`. **No testbench declares
  a transistor**; `test_slew_swing_power.py` guards that, and that each
  bench has exactly one `Xdut`, includes the design-derived DUT, and is a
  circuit body (no `.lib`/`.temp`/`.control`/`.end` — `klt sim` adds those).
- **Bias**: 10 µA driven *into* `ibias` (the polarity `check_dc_op.py`
  uses). Input common mode tracks VDD/2 (`Vdd` and `Vcm` are altered
  together by `klt sim`).
- **Grid (45 points)**: MOS process `typical, ff, ss, fs, sf` × temperature
  −40, 27, 125 °C × supply 2.97, 3.30, 3.63 V. As in the sibling, every MOS
  corner is paired with the same `res_typical` / `mimcap_typical` sections:
  **no independent RZ / CC corner coverage is claimed** (this matters most for
  slew, which scales with `Itail / CC`).
- **One `klt sim` request per figure, each carrying all 45 points** (3
  requests: `power`, `slew`, `swing`), because the three figures need
  different analyses. Where they run is `klt`'s decision (`--backend`, the
  request's `backend`, `$KLT_SIM_BACKEND` — the Spot batch fleet on a dispatch
  worker). The driver never hand-loops `ngspice` over a grid and never falls
  back to a local grid when a batch submit fails: that figure is recorded
  `NOT RUN` with the error.

## Figures and criteria

### Quiescent power (`testbench/tb_power.spice`)

Unity-gain follower at VCM, **no load of any kind** on `vout`. Power is
`−i(Vdd) × VDD` at `Ibias = 10 µA`, read at the first point of a one-step DC
sweep of `Ibias` (the `.op`-equivalent form every `klt` runner supports;
there is no `.meas op`). `Ibias` is drawn through `Vdd`, so this is the
*total* supply current including the bias reference branch. The target-spec
binding-corner prediction is FF / 125 °C / 3.63 V.

### Slew rate (`testbench/tb_slew.spice`)

Unity-gain follower (`vinn = vout`), `CL = 2 pF` [DR-1], input step of
**1.0 Vpp (±0.5 V about VCM)** — far above the ~`Itail/gm1` slewing onset so
the edges are slew-limited — one rising edge (1 µs) and one falling edge
(3 µs) in a single transient. Per edge:

- the levels are the *settled* output just before the edge (low level before
  the rising edge, high level before the falling edge); each must equal the
  input there to within 20 mV, otherwise the output never followed the step
  and the point is **invalid** (never a fast slew of a wrong swing);
- slope = `0.6 × (vhi − vlo) / (t80 − t20)` between the first 20 % and 80 %
  crossings, linearly interpolated.

The reported figure is the **slower of the two edges**.

**Binding corner vs the spec's prediction.** `spec/target-spec.md` §2
predicts the slew row binds at **SS / −40 °C / low VDD** (lowest tail-current
headroom). The measured worst point is **ss / 125 °C / 2.97 V** (14.51 V/µs in
record `20261009-142137-1dab1db`): the process and supply match, the
temperature does not. Over the grid the slew spans only 14.51–15.31 V/µs and tracks the
quiescent current (which is lowest at 125 °C, see the power column), as
expected for `Itail / CC` with CC held at typical; the −40 °C headroom effect
the prediction anticipated is not the limiting one at this sizing. This is a
note on the prediction only — the ratified bound and the spec are unchanged,
and the row passes at all 45 points either way. (The power row has the
analogous mismatch: predicted FF / 125 °C / 3.63 V, measured worst
ff / −40 °C / 3.63 V.) The step is a fixed
±0.5 V about VCM (not a fraction of VDD) so the pulse source is a plain
`pulse(...)` in series with the altered DC `Vcm`; its levels stay within the
input common-mode range at the 2.97 V / −40 °C corners (checked by the
settled-level validity test at all 45 points).

**Batch-fleet timing (why 5 ns sampling and a two-node `.save`).** Two earlier
45-point slew submissions (records `20261009-114727-1dab1db`,
`20261009-121017-1dab1db`) were `NOT RUN`: every point hit the per-point
timeout. Probing the fleet with sub-grids of the same deck showed the per-point
runtime growing steeply with the number of points in the job (3 points: 0.6 s
each; 6: 8 s; 15 at 0.5 ns sampling: > 120 s, i.e. timeout; 15 at 5 ns
sampling: 37 s), while single points run in 0.3 s locally -- a fleet-side
scaling problem outside this repo, filed as `2AMLogic/klayout-tools#2970`; the third submission (record `20261009-142137-1dab1db`) is the complete one.
The driver therefore samples the output every 5 ns (1000 rows instead of
10000; ngspice's internal step is bounded by the same interval, and the
20-80 % window of a >= 10 V/us edge still holds >= 5 samples, interpolated
linearly) and saves only `v(vinp)` and `v(vout)`.

### Output swing (`testbench/tb_swing.spice`)

**Configuration.** Inverting unity gain: `vinp` held at VCM, signal through
`Rg` = 1 MΩ to `vinn`, `Rf` = 1 MΩ from `vout` to `vinn` (ideal gain −1), no
`CL`. Input common mode stays pinned at VCM for the whole sweep, so the
follower's *input* common-mode limits never clip the result: what limits the
output is the output stage, which is what the spec row is about. (The 1 MΩ
feedback network draws ≲ 1 µA from `vout` at the rails against ~80 µA
quiescent.) `Vin` is swept 0 → 3.63 V in 5 mV steps — a fixed range covering
every grid supply.

**Criterion** (the swing edge, walking outward from VCM in each direction, is
the **first** of):

1. *gain collapse*: the incremental closed-loop gain `|dvout/dvin|` falls to
   `1/√2` (−3 dB) of its mid-range value (which must be −1 ± 0.05, else the
   point is invalid); or
2. *output devices leave saturation*: M6 (PMOS common-source gain device,
   limits the upper edge) or M7 (NMOS current sink, limits the lower edge)
   reaches `|Vds| < |Vdsat|`. `Vds` and `Vdsat` of both are saved in the
   rawfile through a `.save` card in the testbench (plain `.meas`/`save all`
   do not expose device internals, and `expr` measurements are not available
   on the fleet runner).

Swing = `vout(upper edge) − vout(lower edge)`, in Vpp; an edge interpolated
linearly between sweep points. A sweep that ends before either condition
occurs makes the point invalid (the swing is never reported as a lower
bound). Both devices must be saturated at the VCM operating point.

**Committed swing data (re-derivable verdict).** Each point's
`corners/<rid>/swing/<point>.dat` holds every sweep sample at full
precision: `vin_v vout_v` **and** the four vectors the edges are decided on,
`m6_vds_v m6_vdsat_v m7_vds_v m7_vdsat_v` (ngspice
`@m.xdut.xm6/xm7.m0[vds|vdsat]`), plus a `# vcm_v=` header line.
`rederive_swing(<file>)` in the driver re-runs the extraction from that file
alone; before writing a record the driver re-reads every swing `.dat` it just
wrote and requires the re-derived swing, both edge levels and the binding
criterion (gain / M6 / M7) to match the in-memory result exactly, and states
the count in the record. Records before `20261009-142137-1dab1db` inclusive
saved only `vin_v vout_v`, so their swing verdict cannot be re-derived from
committed data (their saturation-bound edges depend on vectors that were not
kept); the swing row's evidence is therefore the later swing-only record
listed in "Records" below, and those earlier records are left unedited.

**Why this criterion — check against `spec/decision-records/0002-performance-target-bounds.md`
section (b).** (The issue text says "section (c)"; in the committed record the
swing bound is §(b), "Output swing", and §(c) is the list of rows left
`[TBD]`.) DR-2 §(b) defines the row by *output-device headroom*: the stage is
a PMOS common-source device over an NMOS current sink, and
`swing ≈ VDD − (Vov,PMOS + Vov,NMOS)` — i.e. the swing is the range over
which **both output devices stay saturated** — then sets the ≥ 2.3 Vpp target
slightly below that estimate to leave margin for the first stage's own output
headroom. Criterion (2) is exactly that definition, measured instead of
estimated. Criterion (1) additionally ends the swing if the *loop* loses gain
before an output device does (e.g. the first stage's output node, feeding
M6's gate, running out of headroom — the effect DR-2 says its two-device model
omits). A pure gain criterion alone would be wrong for this row: the output
stage has huge W/L, so the loop keeps ≫ 3 dB of gain with M6/M7 well into
triode, and a −3 dB-only swing sits within millivolts of the rails — it
overstates the DR-2 quantity. That variant (and a ±-threshold sensitivity) is
reported in each record's "criterion sensitivity" table for transparency, but
the verdict is judged **only** at the primary criterion above.

The swing is measured with the output unloaded (no resistive load is
specified in `spec/target-spec.md`); a load current would reduce it.

## Controls and cross-checks

- *Cross-checks*: ngspice-native `.meas` values (supply current; pre-edge
  output levels; output extrema) must agree with the rawfile extraction; a
  disagreement blocks the record.
- *Controls* (single local units at the nominal point, recorded apart from
  the grid): `ibias-half` (5 µA) must lower both power (< 0.75×) and slew
  (< 0.8×) — slew really tracks the tail current and power really tracks the
  bias; `ibias-zero` must not pass slew or swing and must draw < 0.1× the
  nominal power. A failed control makes the driver exit non-zero.
- *Unit tests* (`test_slew_swing_power.py`, no simulator): synthetic
  ramps/clips with analytically known slopes and clip levels; the slower edge
  is reported; an output that never settles, is clipped or is stuck is
  invalid; a swing sweep that ends before collapse is invalid; verdict
  direction (power is an upper bound) and binding corner; the ratified
  numbers; the source guards; the swing data file round-trips the M6/M7
  vectors bit-exactly and re-derives the same swing / edges / cause, while a
  `vin_v vout_v`-only file cannot re-derive a verdict; a figure outside
  `--figures` is never a pass.

## Running

```sh
python3 sim/slew-swing-power/run_slew_swing_power.py            # 3 x 45-point grids + controls + record
python3 sim/slew-swing-power/run_slew_swing_power.py --smoke    # one nominal point per figure, local, no record
python3 sim/slew-swing-power/test_slew_swing_power.py           # unit tests, no simulator
```

Cold-start prerequisites are the sibling's: `klt`, `ngspice`, the pinned
gf180mcu PDK (`ciel enable --pdk-family gf180mcu -l gf180mcu_fd_pr f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`)
and `numpy` / `matplotlib`. The driver imports
`../gain-gbw-pm/run_gain_gbw_pm.py` for the shared DUT normalisation, source
guards and `klt` invocation/retry, so there is one copy of those, not two.
Useful flags: `--backend local` (force a backend), `--batch-submit-retries N`,
`--batch-runner-version-check warn`, `--strict` (exit 1 on a spec miss),
`--figures swing` (or any comma-separated subset of `power,slew,swing`: one
request per chosen figure, a record that judges only those rows and states
the others as "not measured in this record").

Each run mints a new append-only record id and writes only new files:

```
records/<rid>.md, records/<rid>-plots/*.png
netlist-snapshots/<rid>.spice            DUT + testbenches + klt requests + nominal decks
corners/<rid>/<figure>/<process>_<T>c_<vdd>v.{log,cir,dat}, klt-report.json
corners/<rid>/controls/*
```

Records are evidence: the claim line states which rows were measured and
their pass/fail against the ratified bounds with the worst-case corner per
figure.

## Passive-corner side study (`--passive-corners`, issue #97)

The 45-point grid pairs every MOS corner with `res_typical` / `mimcap_typical`.
`--passive-corners` is an opt-in side study that measures slew, swing and
quiescent power across independent RZ (`res_typical/ff/ss`) x CC
(`mimcap_typical/ff/ss`) sections at the three binding points the gain study
used (fs / 125 C / 2.97 V, ss / 125 C / 2.97 V, typical / 27 C / 3.30 V). Since
DR-0009 (issue #322) each figure sweeps only the passive axes it responds to,
the rest held at `typical`: slew RZ x CC (27 cells at this scope), swing RZ
only (9), power neither (3), 39 of the uniform 3x3's 81. One `klt sim`
corner-matrix request per figure (batch fleet on
dispatch workers; a refused submit is reported and no record is written, never
a local grid). The slew number is a transient measurement, not the analytic
1/CC scaling in the gain study. Each cell's generated deck is checked to load
the PDK sections its name encodes. The record is titled `# slew/swing/power
passive-corner study` and is never selected by `sim/report` (`STUDY_TITLES`);
it is judged against, and changes, no ratified bound. The section-pairing
helpers live in `sim/passive_corners.py`, shared with the gain driver.

### Full-envelope mode (`--passive-corners --passive-scope full`, issue #150)

`--passive-scope limited` (the default) is the three-point study above and is
unchanged. `--passive-scope full` crosses all 5 MOS corners x 3 temperatures x
3 supplies (the 45-point grid), each figure over the independent RZ x CC axes it
responds to (DR-0009): slew 405 cells, swing 135,
power 45, 585 of the uniform 3x3's 1215 (630 saved). One `klt sim` corner-matrix
request per figure (no `exclude`; the process axis carries the MOS x RZ x CC
names). The runner requires exactly each figure's expected keys (405 / 135 / 45;
missing, duplicated and unexpected
cells are errors), checks every generated deck against the sections its name
encodes, and writes no record unless every requested figure is complete. The
sweep is deterministic (no Monte Carlo seeds) and is not partitioned: each
figure is one request; use `--figures` to submit a subset explicitly. Records
carry a `**Scope**: full` line and the same tables, so the same extractor in
`sim/report` ingests them under the separate supplementary key
`slew-swing-power-passive-corners-full`. Fleet use needs
`--batch-runner-version-check warn` while the fleet runner is older than the
client (as for the other fleet studies).

## Records

| Record | Rows judged | Result | Notes |
|---|---|---|---|
| [`20261009-114727-1dab1db`](records/20261009-114727-1dab1db.md), [`20261009-121017-1dab1db`](records/20261009-121017-1dab1db.md) | power, swing | power and swing PASS 45/45; slew NOT RUN | fleet per-point timeouts on the slew grid (see "Batch-fleet timing"); kept as history, not selected |
| [`20261009-142137-1dab1db`](records/20261009-142137-1dab1db.md) | power, slew, swing | all PASS 45/45 | formerly selected for power and slew. Its swing data holds `vin_v vout_v` only, so its swing verdict cannot be re-derived from committed files |
| [`20261009-143715-4d5aa43`](records/20261009-143715-4d5aa43.md) | swing (`--figures swing`, one 45-point fleet request) | swing PASS 45/45, worst 2.465 Vpp at ss / 125 C / 2.97 V; stretch ≥ 2.6 Vpp at 35/45; every edge bound by M6 (upper) / M7 (lower) leaving saturation | formerly selected for swing. Its `swing/*.dat` files carry the M6/M7 Vds/Vdsat vectors; 45/45 points re-derive exactly |
| [`20261010-094234-fe6599f`](records/20261010-094234-fe6599f.md) | side study (`--passive-corners`, issue #97), not judged by the report | power, slew, swing PASS 27/27 RZ x CC cells; worst slew 13.4 V/us, swing 2.465 Vpp (both ss / 125 C / 2.97 V), power 273.7 uW | measured, not analytic; never selected by `sim/report` |
| [`20261010-161852-0127eb7`](records/20261010-161852-0127eb7.md) | power, slew, swing (issue #42 retune, RZ 11.23 kOhm / CC 0.578 pF) | all PASS 45/45; worst slew 15.50 V/us (ss / 125 C / 2.97 V), swing 2.465 Vpp (ss / 125 C / 2.97 V), power 310.98 uW (ff / -40 C / 3.63 V); swing re-derives 45/45 from committed files | selected for power, slew and swing until 2026-12-07 (`c6d73a3` models); the three older records above measure the pre-retune design |
| [`20261018-215237-119ceb4`](records/20261018-215237-119ceb4.md) | power, slew, swing (revised design, open_pdks `f6eeac7` models, issue #240) | all PASS 45/45; every value in the 45-point table equals `20261010-161852-0127eb7` | **selected for power, slew and swing**. Its `.dat` files are tracked under `corners/20261018-142357-91dab49/` (`*__r-typical__c-typical_*`), and swing re-derives 45/45 from them; its decks and logs are in the artifact store |
| [`20261010-162823-0127eb7`](records/20261010-162823-0127eb7.md) | side study (`--passive-corners`), revised design | power, slew, swing PASS 27/27 RZ x CC cells; worst slew 14.25 V/us (ss / 125 C / 2.97 V, RZ best, CC worst) | measured; never selected by `sim/report` as a graded row |
| [`20261011-052206-c635487`](records/20261011-052206-c635487.md) | side study, `--passive-corners --passive-scope full` (issue #150), 405 cells per figure | power, slew, swing PASS 405/405; worst slew 14.25 V/us (ss / 125 C / 2.97 V, RZ best, CC worst), swing 2.465 Vpp (ss / 125 C / 2.97 V, RZ best, CC typical), power 311 uW (ff / -40 C / 3.63 V, RZ best, CC typical) | measured on the current DUT; three fleet requests (power `klt-sim-70fee84bf182`, slew `klt-sim-a81d6211aa85`, swing in the record); supplementary key `slew-swing-power-passive-corners-full`, never graded |

`sim/report/selection.json` names the record for each row.
