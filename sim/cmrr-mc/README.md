# sim/cmrr-mc — mismatch-aware CMRR (issue #61; DR-3 residual (e3))

The systematic CMRR record (`sim/cmrr/`) measures perfectly matched devices, so
its worst DC plateau (95.42 dB) is an optimistic upper bound. This experiment
adds the mismatch-inclusive statistic: a `klt sim` `monte_carlo` request over
the five MOS process corners, N = 300 per corner, seed 45, at 27 °C / 3.30 V /
VCM = VDD/2 — the same axes and seed as `sim/offset-mc/`, so the two
statistics describe the same device draws.

That five-corner record's open_pdks `f6eeac7` re-pin counterpart
([`20261018-185100-2cee40d`](records/20261018-185100-2cee40d.md), issue #240;
byte-identical `samples.csv` and tables to the `c6d73a3` record
[`20261010-202454-e4be1ac`](records/20261010-202454-e4be1ac.md)) is the one
the characterization report selects. A second, 45-point grid record
([`20261115-185812-3ece683`](records/20261115-185812-3ece683.md): the same
mismatch draws extended to T −40 / 27 / 125 °C × VDD 2.97 / 3.30 / 3.63 V =
45 points × N = 300 = 13 500 samples, same seed 45, typical passives) is
committed beside it but **not** selected — committed, append-only, not
selected. The three reasons are recorded in `sim/README.md` (the
"`cmrr-mc --grid full`" note at the end of that file) and codified in
`sim/report/test_report.py`.

It measures; it judges nothing. Bounds are proposed in
[`spec/decision-records/0006-cmrr-psrr-bounds.md`](../../spec/decision-records/0006-cmrr-psrr-bounds.md).

## Why one deck per sample

`sim/cmrr/run_cmrr.py` gets Ad and Acm from two requests (a differential and a
common-mode excitation). Under Monte Carlo both excitations of one sample must
see the same sampled devices, so here both run in ONE ngspice process: control
commands appended to the `.ac` analysis line run the differential sweep, an
`op`, `alter` the two AC sources to the common-mode drive, the second sweep and
a second `op`, then solve `vout = Ad·vd + Acm·vc` per frequency from the actual
input phasors of both sweeps (the systematic driver's solve) and print the
scalars into the log. Per-sample parity is checked, not assumed: the DC output
printed after each sweep carries the sampled offset and must agree to 1 µV.

`measurements[].expr` is not used: the batch fleet's runner (klt 0.5.0)
rejects any measurement without a `spice` card
(probes `20261009-233828-95dfc2a`, failed job; `20261009-234034-95dfc2a`,
3/3 valid distinct samples, `environment.monte_carlo` populated). The missing declarative path for this
statistic is filed as 2AMLogic/klayout-tools#3028.

## Statistics

Per grid point and frequency (DC plateau 0.1–1 Hz, 1 kHz, 10 kHz, 100 kHz,
1 MHz, and the differential unity-gain frequency f_u): mean, σ, skew,
empirical min / p1 / p5 of the per-sample CMRR (dB), and two 3σ figures:

- **linear 3σ**: `mean(Ad dB) − 20 log10(mean|Acm| + 3σ|Acm|)` — the figure the
  `sg13g2-opamp` twin ratified (its DR-0004). Acm is close to additive and
  zero-mean in the linear domain; the dB image is skewed (Acm can cancel).
- **dB 3σ**: `mean − 3σ` of the per-sample CMRR in dB (the issue's proposal),
  shown for comparison.

Temperature and supply are NOT sampled under mismatch (the stated population);
the systematic 45-point grid covers them for matched devices. `--grid full`
runs the 45-point T/VDD grid under mismatch (13 500 units).

## Controls (all in the record, blocking)

- **switch-off** (`sw_stat_mismatch = 0`): spread exactly zero and values equal
  to the committed systematic record `20261010-163601-0127eb7`.
- **process-only** (`vary: "process"`): recorded as measured; not a σ = 0
  control with this PDK deck (2AMLogic/klayout-tools#2937).
- **mirror-imbalance** (XM3 W −10 % in a DUT copy, same Monte Carlo): mean |Acm|
  must rise by > 3 standard errors and both 3σ figures must fall.
- per-sample: excitation within 1e-6 V, dm/cm parity, flat DC plateau, `op`
  near VCM; per-point: exactly N distinct samples; offset σ > 1 mV (mismatch
  visibly acts; klt's `family_mismatch` reports `active: null` for an
  `.include`d DUT, 2AMLogic/klayout-tools#2928).

## Running

```bash
python3 sim/cmrr-mc/test_cmrr_mc.py               # offline tests (+ 1 local unit)
python3 sim/cmrr-mc/run_cmrr_mc.py --smoke         # one local unit, no record
python3 sim/cmrr-mc/run_cmrr_mc.py --probe         # N=3 AC+MC probe (batch)
python3 sim/cmrr-mc/run_cmrr_mc.py --probe-seeds   # seed partition-invariance probe (batch, issue #140)
python3 sim/cmrr-mc/run_cmrr_mc.py --grid full --batch-runner-version-check warn \
        --batch-submit-retries 10                  # 45-point grid, chunked (see below)
python3 sim/cmrr-mc/run_cmrr_mc.py --batch-runner-version-check warn \
        --batch-submit-retries 10                  # full run + record (append-only)
```

On a dispatch worker the Monte Carlo requests go to the Spot batch fleet
(`$KLT_SIM_BACKEND=batch`); the job ids are in the record. If a submit fails
the driver stops and writes no record; it never falls back to a local grid.

## Chunked grid requests (issue #140)

The fleet kills a batch job at 3600 s. One 13 500-unit request for `--grid full`
ran 3698 s and timed out, so the driver never submits more than
`MAX_UNITS_PER_REQUEST = 1500` units in one `klt sim` request (`submit()` raises
before submitting if asked to; the largest size measured to finish is 1 500
units, 1 203 s wall, about 0.76 s/unit). `plan_chunks` partitions a grid
deterministically:

- `--grid nominal` (5 corners x 1 T x 1 VDD x N=300 = 1 500 units) stays ONE
  request tagged `grid`; its report file names and record layout are unchanged.
- `--grid full` becomes 15 sequential requests, one per (process corner,
  temperature), each with all three supplies (3 x 300 = 900 units, about 690 s
  at the measured rate), tagged `grid.<process>.<T>C`.
- Every chunk keeps `monte_carlo = {n: 300, seed: 45, vary: "mismatch"}`
  unchanged (no per-chunk seed or N offset) and adds
  `seed_scope: "point"` (`GRID_SEED_SCOPE`): the sample seeds key on the
  point's own identity, so any partition of the grid draws the same samples as
  one request would. This is measured, not assumed:
  `probes/20261115-112452-de61538.md` (`--probe-seeds --seed-scope point`, klt
  0.9.0 runner) shows 24/24 identical `(rndseed, mismatch_seed, process_seed)`
  triples and identical sampled offsets across partitions; the earlier
  `per_corner`-scope probe `probes/20261011-021056-395e2cd.md` shows the
  position-keyed default is NOT partition-stable (3/24 identical), which is why
  the grid requests select the scope explicitly.
- **Offset-population reconciliation**: point-scoped seeds differ from the
  `per_corner` population of the committed `nominal` record (2026-10-10) and of
  `sim/offset-mc/` (`20261009-072205-96bf3cc`). New runs therefore do NOT carry
  the same per-sample devices as those records, and `offset_mc_link`'s
  same-seed correspondence is expected to report 0 for them (the link stays
  information-only). The committed records are append-only evidence and are not
  edited; a new nominal record supersedes them for link purposes.
- The chunk reports are merged on the sample key (process, T, VDD,
  sample_index) before any validation; a missing or duplicated chunk, an
  overlapping point, or a missing/duplicate sample index is a blocking problem.
  Per-sample validity, population validity and the offset-sigma check then run on
  the merged population as before.
- Fail closed: if any chunk raises a `KltError` or fails validation the driver
  exits 2, names the chunk, and writes no record and no partial `samples.csv`;
  it never falls back to a local grid.
- The record lists one execution line per chunk (job id, instance, state, klt
  versions, wall), the units per chunk, and the longest chunk's wall as a
  fraction of 3600 s.

## Evidence layout (append-only)

```
records/<rid>.md                         statistics, controls, validation
corners/<rid>/samples.csv                one row per sample incl. all three seeds
corners/<rid>/klt-report.*.json          sanitised klt reports (grid + controls); chunked
                                         grids: klt-report.grid.<process>.<T>C.json per chunk
corners/<rid>/controls/*.csv             control samples
netlist-snapshots/<rid>.spice            DUT + testbench + requests
probes/<rid>.{md,json}                   capability probes
```

The characterization report selects the record for the CMRR row (issue #124):
`sim/report/characterization_report.py` re-derives every per-point linear and dB
3-sigma figure and the worst points from the record's tables, cross-checks them
against `corners/<record>/samples.csv`, and lists them beside (never merged with)
the systematic PVT figures. Temperature and supply are not sampled under
mismatch, and the row stays proposed, not graded.
