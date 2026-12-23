# `sim/post-layout/` — post-layout verification of the core (`klt pex`, issue #279)

Signoff evidence for **T1 item 7** (post-layout verification): the six ratified rows of
`spec/target-spec.md` §2 re-run against the netlist `klt pex` extracts from the committed
core layout ([`layout/opamp_two_stage/`](../../layout/opamp_two_stage/README.md)), against
the schematic, at each row's measured binding corner. The signoff record cites the `klt pex`
envelope for item 7 ([`manifests/README.md`](../../manifests/README.md)). Selected record:
[`records/20261223-145432-a6530c6.md`](records/20261223-145432-a6530c6.md).

**Result.** `klt pex` status `pass`: all 24 delta rows (6 rows × 4 points) meet their
ratified bounds on the extracted netlist, and `body_bias.status` is `biased`. Every row
moves by less than 6 %:

| Row (ratified bound) | Binding corner | Schematic | Extracted | Delta |
|---|---|---:|---:|---:|
| Open-loop DC gain (≥ 60 dB) | ss / 125 °C / 2.97 V | 93.79 dB | 93.43 dB | −0.38 % |
| GBW into 2 pF (≥ 10 MHz) | ss / 125 °C / 2.97 V | 11.910 MHz | 11.699 MHz | −1.77 % |
| Phase margin (≥ 60°) | fs / 125 °C / 2.97 V | 71.99° | 69.60° | −2.39° (−3.3 %) |
| Slew rate (≥ 10 V/µs) | ss / 125 °C / 2.97 V | 15.50 V/µs | 15.17 V/µs | −2.14 % |
| Output swing (≥ 2.3 Vpp) | ss / 125 °C / 2.97 V | 2.465 Vpp | 2.462 Vpp | −3.3 mV |
| Quiescent power (≤ 350 µW) | ff / −40 °C / 3.63 V | 310.98 µW | 294.70 µW | −5.24 % |

The nominal point (typical / 27 °C / 3.30 V) is measured beside them as a reference.

**What the delta is made of** (the record's six-leg table). The layout extracts one card
per finger, and the `nf` card of a multi-finger schematic device is not the same device to
ngspice as its fingers at `nf = 12` and `nf = 24` (a single-device probe in the record:
+3.4 % and +1.6 % drain current at the same bias). That device representation is the whole
delta of the three DC rows (gain, swing, power) and 23 to 44 % of the GBW, phase-margin and
slew deltas. Of the rest, the extracted **capacitance** costs 1.2 to 1.6 % of GBW, 1.6 to
2.5° of phase margin and 1.5 % of slew (n2 carries 24.9 fF, 4.3 % of CC; the output 14.3 fF,
0.7 % of CL), and the extracted **resistance** gives 0.2 to 1.0 % of GBW and up to 0.3°
back. The drawn junction geometry moves nothing by more than 0.3 %. No parasitic moves a DC
row by more than 0.02 mV or 0.003 µW.

## What is measured

- **DUTs.** `klt pex` extracts the parasitic-annotated netlist of
  `layout/opamp_two_stage/gds/opamp_two_stage.gds` with the core's own deck settings
  (`--deck gf180mcu --pdk gf180mcuD --deck-option poly_res=1k --pins vdd,vss,vinp,vinn,vout,ibias`)
  and compares it with `design/netlist/opamp_two_stage.spice`, the committed export. The
  extraction is flat: 50 device cards (one per finger) where the schematic has 10.
- **Points.** The selected schematic records' binding corners — `ss / 125 °C / 2.97 V`
  (gain, GBW, slew, swing), `fs / 125 °C / 2.97 V` (phase margin), `ff / −40 °C / 3.63 V`
  (power) — plus the nominal point. VCM = VDD/2, typical passives, as those records.
- **Rows.** The six ratified rows only, each judged at each point against its ratified
  bound; the envelope's `delta[]` `status` is that verdict. The unratified rows (noise,
  offset, CMRR, PSRR; #62) and the input common-mode row are not re-run and are not claimed.

## How the benches are driven

The ratified-row figures are extracted in Python from the rawfiles (a plateau, a first
descending 0 dB crossing, 20–80 % slopes, saturation margins), not by single `.meas` cards,
and the committed benches `.include` two files. So `klt pex` runs in `--measure-command`
mode: `measure.py` is its harness.

1. `klt pex` extracts, then runs `measure.py` twice: on the schematic (`--reference-netlist`)
   and on the netlist it extracted. Each run prints one measurement document; `klt pex`
   computes every `delta[]` row itself.
2. `measure.py` stages the committed benches — `sim/gain-gbw-pm/testbench/` (gain, GBW,
   phase margin) and the three benches in `sim/slew-swing-power/testbench/` (slew, swing,
   power) — verbatim as the DUT of the netlist under test, guarded against the committed
   text. It rewrites only what this mode leaves to the harness: the two `.include` targets,
   the `Xdut` card's node order (the DUT is bound by **name**: the extracted subckt's pins
   are in the extraction's order, not the schematic's) and the swing bench's `.save` list
   (`vds`/`vdsat` of every finger of XM6 and XM7; a fingered device has left saturation
   when its first finger has). The schematic export enters through the wrapper
   normalisation every committed bench applies.
3. Each bench is one `klt sim` request naming exactly the four points (`corners.units`), on
   the batch fleet (`capacity_wait_s` 600, `runner_version_check: warn`, models staged).
   The figures come from the benches' own unmodified extraction code, cross-checked
   against ngspice's `.meas` cards as the drivers do. Nothing hand-loops `ngspice`.
4. A control: the schematic leg's 24 figures agree with the selected records' printed
   values to within 0.5 of their last digit, so the harness measures what the ratified rows
   were measured with.

## Why each row moves: the attribution legs

`delta[]` folds device representation and parasitics together (the envelope says so:
`model_mismatch.kind` is `count_only`). `run_pex.py` therefore measures four more netlists
with the same harness, outside `klt pex`:

| Leg | Netlist | Isolates |
|---|---|---|
| `schematic-fingers` | the schematic, every `nf=N` card split into N cards of `W/N` | the `nf` card against its fingers |
| `device-only` | `klt extract` of the core, no parasitics | the drawn junction geometry |
| `c-only` | `klt pex --extract-only --parasitic-variant drop-r:*` | the extracted capacitance |
| `r-only` | `… drop-c-ground:* drop-c-coupling` | the extracted resistance |

The record tabulates all six legs per point and row, the differences between them, the
per-net R and C the extraction adds, and the device correspondence (which extracted cards
are which schematic device's fingers).

## Files

| File | What it is |
|---|---|
| `evidence/opamp_two_stage.pex.klt.json` | the `klt pex` envelope the signoff manifest cites for item 7 |
| `evidence/opamp_two_stage.pex.spice` | the parasitic-annotated netlist `klt pex` extracted (the envelope's `netlist`) |
| `evidence/opamp_two_stage.{device-only,c-only,r-only}.spice` and `.klt.json` | the attribution netlists and the klt envelopes that made them |
| `evidence/opamp_two_stage.schematic-fingers.spice` | the finger-split schematic control |
| `evidence/results.json` | every leg's figures per point, the jobs, the R/C table, the device table, the decomposition, the `nf`-card probe |
| `records/<id>.md` | the narrative record; its per-corner decks, logs and traces are in the artifact store |
| `measure.py` | the `--measure-command` harness |
| `run_pex.py` | the driver: extraction variants, `klt pex`, attribution legs, controls, record |
| `test_post_layout.py` | offline tests: deck construction, finger mapping, the committed evidence |

`manifests/t1_attest.py` pins the citation: the envelope must pass on the committed GDS,
name the committed extracted netlist and schematic, carry a biased body, and come from the
pinned klt build. `manifests/test_t1_attest.py` breaks each of those in turn.

## Regenerate

Two klt builds take part. `klt` on PATH drives `klt pex` and `klt extract`: klt **0.8.0**,
the signoff pin, so the envelope is the pinned grader's own. The `klt sim` client that
submits to the fleet is a later release: 0.8.0 cannot collect a batch job from the current
fleet runner (it stops on the runner's integer `artifacts.raw_bytes`, a crash fixed after
0.8.0). From the repository root:

```bash
uv venv .venv-klt && uv venv .venv-sim
uv pip install --python .venv-klt/bin/python "klayout-tools==0.8.0" "klayout==0.30.12" "numpy==2.2.6"
uv pip install --python .venv-sim/bin/python "klayout-tools==0.10.0" "numpy==2.2.6"
export PATH="$PWD/.venv-klt/bin:$PATH"
export POST_LAYOUT_SIM_KLT_DIR="$PWD/.venv-sim/bin"
python3 sim/post-layout/run_pex.py
python3 sim/post-layout/run_pex.py --smoke
```

The first is the record: 24 fleet requests of 4 units, then the artifact store. The second
is the local check (the nominal point on three netlists, every bench). `--no-store` leaves
the record as a draft in the work tree for review; `--resume <id>` finishes it.
Needs `ngspice`, the pinned PDK (`sim/README.md`) and `$KLT_ARTIFACT_BROKER` (a fleet
worker). `python3 sim/post-layout/test_post_layout.py` needs no simulator.

## Limits

- **Extraction model** (`extraction.model` in the envelope): quasi-static, one
  frequency-independent R and C per net; capacitance to the substrate per net plus
  vertical-overlap coupling between nets; lateral (sidewall) coupling only for
  `--critical-net` nets, none declared here; resistance as one lumped star per net, not a
  distributed RC ladder. The record quotes the model verbatim.
- **Typical passives**, as the selected schematic records.
- **Four points**: the binding corners, so a row's post-layout worst case over the 45-point
  grid is not measured.
- **The envelope's `delta[]` is not a parasitic delta.** It carries the device
  representation; the record separates the two. A reader comparing post-layout numbers
  with the schematic records should read the six-leg table first.
- The corners ran on the fleet's runner and simulator (klt 0.10.0, ngspice 47), not on the
  submitting host's.

## Not done here

- The unratified rows post-layout (noise, offset, CMRR, PSRR) and the 45-point post-layout
  grid: neither is required for item 7 as ratified, and the mismatch rows are Monte Carlo
  campaigns.
- `sim/report/characterization_report.py` does not ingest this record; its post-layout line
  points here.
