# `sim/buck-load-gbw-pm/` — this op-amp into gf180-buck's compensation load: Stage A probe, Stage B PVT batch

Evidence for issue #295 under `spec/decision-records/0008-buck-compensation-load-gbw-pm-row.md`
§4: **Stage A** (one corner: typical / 27 °C / 3.30 V, local) and **Stage B** (the 45-point
batch). Stage A: the
committed `opamp_two_stage` through the shared harness (`subckt_from_export()`
via `harness.load_dut_text`), the consumer's exact type-III network, VREF = FBN =
0.6 V, 10 µA bias. **It sets no GBW/PM row, relaxes nothing, and does not touch
the ratified 10 MHz / 2 pF row.** The Stage A driver uses no `klt sim` batch and no
fleet — it is a short sequential list of single local `ngspice -b` units. Stage B,
the 45-point batch approved on 2026-12-20, is `run_stage_b.py` (below): one batch
request, the same decks and analysis at every point.

## 1.50 V re-run (`--vcm 1.5`)

After the consumer raised its error-amplifier common mode (gf180-buck#131 /
PR #132, DR 0008: VREF = FBN = 1.50 V, Rbot 5 kΩ → 50 kΩ), `run_stage_a.py --vcm 1.5`
re-runs Stage A on `testbench/consumer_load_cm1p5.inc` (provenance sha inside) and adds a
static DC input sweep (`tb_sweep_follower.spice`, `tb_sweep_open.spice`) for the
consumer's below-ICMR output-behaviour question. The default (`--vcm 0.6`) still
reproduces the original record's case; records are append-only and a re-run mints a
new id. Still one corner, local, no fleet, no row.

## Stage B (`run_stage_b.py`): the 45-point PVT batch

**Use [record `20270101-193055-113250f`](records/20270101-193055-113250f.md).**
It supersedes [`20261222-203555-16ec880`](records/20261222-203555-16ec880.md),
whose nominal table in §3 repeated the 0.1 Hz sample at every frequency. The
corrected table uses the same interpolation as the 45-point table. Both records
use the same batch job, snapshot, plots and artifact manifest.

DR-0008 §4 **Stage B**, approved by the operator ruling of 2026-12-20 on #295: the existing
45 points (typical/ff/ss/fs/sf × −40/27/125 °C × 2.97/3.30/3.63 V, typical passives) at the
consumer's 1.50 V common mode. It is ONE `klt sim` **deck-list** request on the batch fleet
(`batch.capacity_wait_s` = 600 s; a refused capacity launch is re-submitted at most twice;
the driver has no option to change the backend, the wait or that maximum): 452 units, each a
Stage A deck from `run_stage_a.py` with only the corner's `.lib` sections, `.temp` and
supply changed, so the Stage A method and analysis apply unchanged at every point
(`region_from_log`, `small_signal`, `isolation_verdict`, `classify_runs`: valid / finding /
bench fault). Per point: the three region checks, the small-signal bench at VC_bias with Lfb
∈ {1e8, 1e9, 1e10} H and the inadequate 1e4 H and at VC_bias ± 0.15 V, and one sweep of the
forced EA output into the load; plus one passive run (1/β and γ, so −γ/β = Gc_ideal) and the
consumer's averaged plant simulated from its own file. Every AC unit takes a second sweep
with the stimulus moved to `vbuck`: Gc_real = v(vc)/v(vbuck).

Quantities (numbers only; no row is opened, nothing is relaxed): (1) Gc_real/Gc_ideal in dB
and phase over 10 kHz–10 MHz; (2) Aol into the load and its |T| = 1 crossing; (3) the EA
output operating-point range and swing into the load (`tb_swing_load.spice`: the interval of
forced VC in which XM6 and XM7 stay on and saturated with the `check_dc_op` margin); (4) the
consumer-level fc, PM and GM — Gc_real inserted into the consumer's published plant
(`testbench/consumer_buck_avg.spice`, verbatim, pinned by sha256), by the consumer's own
`extract.py` definitions, reported against C4 (assumed) and once more with the modulator gain
its simulated 0.613 V ramp implies.

A unit that did not complete gives no result, even if it left a readable log or output: its
point is a bench fault. So is a swing sweep that is not the whole 0-to-VDD grid at 10 mV. The
files stay in the evidence.

The section 4 stop rules are applied after collection and reported in the record: an invalid
point, a failed integrity check (deck bytes vs `deck_sha256`, every unit reported and
completed, a batch job named in the report, the worker's PDK stamp against the pin, the
fleet's nominal Aol against the retained Stage A trace, the passive −γ/β against −Zf/Zi, the
simulated plant against its closed form, the ideal-op-amp loop against the consumer's own
published nominal point), wall time over twice the pre-submit estimate, a refused runner
gate. A job that returns no unit at all writes no record. The per-unit logs and rawfiles go
to the artifact store (issue #271); the record, snapshot, plots and manifest are committed,
append-only. The model library is the worker's own `$PDK_ROOT` tree, checked by its SOURCES
stamp (klt's `sources-sha256` scheme, the `open_pdks` token against the pin, and klt's own
comparison); `--smoke` runs the nominal point's units locally and must reproduce the Stage A
record before anything is submitted.

`--collected DIR --collected-note TEXT` writes the record from a run this driver already
collected (the `--keep-work` directory of an earlier invocation) instead of submitting again:
for when further submits are refused and DR-0008's two-re-submit limit is spent. Nothing is
re-simulated. The driver checks the original request and unit count and compares every
collected deck byte for byte. It also checks the staged DUT, `consumer_load.inc` and
`design.ngspice` beside the request and beside each deck that includes them. The record
states the job, the two file times of the kept directory and the note.

`--recompute RECORD` regenerates a report from an existing Stage B manifest. Restore
the manifest's files under `sim/build/buck-load-gbw-pm-RECORD/`, stripping the
`sim/buck-load-gbw-pm/corners/RECORD/` prefix so that `klt-report.json` and `units/`
sit directly under that directory. The original run's scratch directory already has
this layout. The driver checks every file's name, size and SHA-256, compares the request
and netlist snapshot, and repeats the analysis, integrity checks and stop rules. It
takes the client tool versions and request-to-collection time from the original record.
It writes only a new Markdown record and references the original evidence. This step
uses the pinned PDK and runs offline without submitting a job or uploading files.

## Files

- `testbench/consumer_load.inc` — the consumer network (`gf180-buck`
  `design/netlists/compensator.spice`, sha recorded in the file) and the
  PWM-comparator input approximation. The runner guards the values against
  DR-0008 §2.1; a changed consumer netlist reopens the DR, it is not followed.
- `testbench/tb_region.spice` — closure-independent region check (`VC` forced).
- `testbench/tb_ac.spice` — DC-closed / AC-open small-signal bench
  (`Lfb` + `Vset` servo; technique of `sim/gain-gbw-pm/README.md`).
- `testbench/tb_beta.spice` — 1/β(f) from the passive network alone.
- `run_stage_a.py` — driver; `--smoke` runs only the region check and writes nothing.
- `test_stage_a.py` — no-simulator self-test (plateau/crossing extraction,
  region verdict, bench-fault vs finding classification, isolation rules, guards).
- `testbench/tb_swing_load.spice` — Stage B quantity 3: the forced-VC sweep into the load.
- `testbench/consumer_buck_avg.spice` — gf180-buck's averaged plant, verbatim, pinned by sha256.
- `run_stage_b.py` — Stage B driver (452-unit batch request); `--dry-run` validates,
  `--smoke` runs the nominal point locally, the default submits and records.
- `test_stage_b.py` — no-simulator self-test (decks, request, consumer plant and its
  ruler, swing, a whole synthetic run, stop rules, integrity checks, `main()`).
- `records/<id>.md`, `corners/<id>/`, `netlist-snapshots/<id>.spice` — append-only
  evidence; a re-run mints a new id and never overwrites.

## Run

```bash
python3 sim/buck-load-gbw-pm/test_stage_a.py      # no simulator
python3 sim/buck-load-gbw-pm/test_stage_b.py      # no simulator
python3 sim/buck-load-gbw-pm/run_stage_a.py       # needs ngspice + the pinned gf180mcu PDK; mints a record
python3 sim/buck-load-gbw-pm/run_stage_b.py --smoke     # nominal point, local: needs klt, ngspice, the PDK
python3 sim/buck-load-gbw-pm/run_stage_b.py --dry-run   # renders + validates the 452-unit request; submits nothing
python3 sim/buck-load-gbw-pm/run_stage_b.py       # the batch: klt with the fleet, the artifact broker; mints a record
python3 sim/buck-load-gbw-pm/run_stage_b.py --collected DIR --collected-note "why"   # record a run already collected
python3 sim/buck-load-gbw-pm/run_stage_b.py --recompute RECORD   # reanalyse restored evidence
```

Exit 0 for a valid result or a finding; 1 for a bench fault (fix and re-run under
the same approval); 2 if `ngspice` is missing.

## Classification (DR-0008 §4)

A result is a **finding** only when the closure-independent region check itself
shows XM1/XM2/XM5 not on and saturated at VCM = 0.6 V; Stage B is then not run.
All three region checks must have measurements. A failed run or missing device
value at the nominal `VC_bias` or either offset (±0.15 V) is a **bench fault**.
The record identifies the affected VC and the cause. With complete measurements,
the nominal point supplies the physical region verdict. Servo non-convergence,
a failed `Lfb` isolation study or plateau check, or a small-signal bench region
the region check does not reproduce is likewise a **bench fault**. The nominal
`VC_bias` is an assumption (C3).

`test_stage_a.py` replays all three retained `corners/<id>/region_*.log` files of both
records through the simulator-free half of the runner (`region_from_log`,
`classify_runs`, `exit_code`), intact and with evidence removed, so the
finding / valid / bench-fault verdicts and the exit code are checked without a
simulator.
