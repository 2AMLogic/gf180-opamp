# gf180-opamp

A two-stage Miller-compensated operational amplifier on GF180MCU on
[GlobalFoundries GF180MCU](https://github.com/google/gf180mcu-pdk), a 180 nm open CMOS PDK — designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the
open-source xschem + ngspice flow.

**Status: schematic-level characterization, below T1.** The 3.3 V gm/ID
device-characterization study is committed
([`sim/gm-id-characterization/`](sim/gm-id-characterization/README.md)), the
topology is decided ([DR-0001](spec/decision-records/0001-topology-and-cl.md)),
and a gm/ID-sized schematic of that topology exists in
[`design/`](design/README.md). The target spec is **partially ratified**
([DR-0003](spec/decision-records/0003-target-spec-ratification.md)): the
ratified rows are design-to targets, five rows are held open, and nothing is
ratified as met. Target ratification, measurement availability and measured
compliance are three different things, as of the committed records named
below:

- **Measured against a ratified bound (45-point PVT grid, schematic level):**
  after the Miller-compensation retune of [#42](https://github.com/2AMLogic/gf180-opamp/issues/42)
  (RZ 2.11 kOhm -> 11.23 kOhm, CC 0.619 pF -> 0.578 pF), DC gain, GBW and
  phase margin all pass at 45/45 points (worst 93.79 dB and 11.910 MHz, both at
  SS / 125 C / 2.97 V, and 71.99 degrees at FS / 125 C / 2.97 V; record
  [`20261010-161514-0127eb7`](sim/gain-gbw-pm/records/20261010-161514-0127eb7.md));
  slew rate, output swing and quiescent power also pass at 45/45 points
  (worst 15.50 V/us at SS / 125 C / 2.97 V, 2.46 Vpp at SS / 125 C / 2.97 V,
  and 310.98 uW at FF / -40 C / 3.63 V; record
  [`20261010-161852-0127eb7`](sim/slew-swing-power/records/20261010-161852-0127eb7.md)).
  Before the retune, PM passed at only 15/45 points (worst 57.34 degrees) and
  GBW worst was 10.42 MHz (records `20261010-020141-1e51d1c`,
  `20261009-142137-1dab1db`, kept unchanged). These PASS verdicts cover the
  MOS / temperature / supply grid only, with passives at typical.
- **Measured, bound still open (no verdict):** input-referred noise
  ([`20261010-163507-0127eb7`](sim/noise/records/20261010-163507-0127eb7.md),
  45 points), input offset mismatch Monte Carlo
  ([`20261010-185141-e4be1ac`](sim/offset-mc/records/20261010-185141-e4be1ac.md),
  45-point PVT grid x 300 samples per point; worst |mean| + 3 sigma 15.458 mV
  at typical / 27 C / 3.30 V), CMRR
  ([`20261010-163601-0127eb7`](sim/cmrr/records/20261010-163601-0127eb7.md))
  and PSRR
  ([`20261010-163854-0127eb7`](sim/psrr/records/20261010-163854-0127eb7.md)),
  both systematic-only (matched devices, 45 points); the characterization
  report also lists the CMRR mismatch Monte Carlo record
  ([`20261010-202454-e4be1ac`](sim/cmrr-mc/records/20261010-202454-e4be1ac.md),
  five corners x 300 samples at 27 C / 3.30 V -- the selected record's
  population; the experiment also holds a committed 45-point grid record
  that the report does not select) and the PSRR mismatch
  Monte Carlo record
  ([`20261011-145434-286b06c`](sim/psrr-mc/records/20261011-145434-286b06c.md),
  the same five corners x 300 samples at 27 C / 3.30 V) beside them as
  separate, ungraded information. Their numeric bounds are
  not ratified.
- **Layout evidence.** The [full core](layout/opamp_two_stage/README.md) is
  placed and routed in 88.98 x 25.48 µm (0.002267 mm², measured, not a ratified
  area). It passes the curated DRC deck, matches the schematic netlist under LVS
  and passes the ERC supply check. On the PDK's own DRC deck only density rules
  report, because the core has no fill.
  [Results](layout/opamp_two_stage/results.json)
- **Post-layout verification.** The six ratified rows re-run against the
  netlist `klt pex` extracts from that layout
  ([`sim/post-layout/`](sim/post-layout/README.md)) all still meet their
  bounds at their binding corners: gain 93.43 dB, GBW 11.699 MHz, phase
  margin 69.60°, slew 15.17 V/µs, swing 2.462 Vpp, power 294.70 µW. The
  largest shift from the schematic is power, −5.24 %, and it is a device
  representation effect (an `nf` card is not its fingers to the simulator),
  not a parasitic; the record separates the two. The signoff record renders
  9 of 11 T1 items met.

The selected 45-point records use typical passives; they do not sweep RZ/CC.
Two 27-cell passive-corner screening studies on the retuned design (RZ and CC
each at the PDK typical/ff/ss sections, at FS / 125 C / 2.97 V, SS / 125 C /
2.97 V and typical / 27 C / 3.30 V) cover only those three points:
gain/GBW/PM
([`20261010-161720-0127eb7`](sim/gain-gbw-pm/records/20261010-161720-0127eb7.md))
and slew, swing and power
([`20261010-162823-0127eb7`](sim/slew-swing-power/records/20261010-162823-0127eb7.md)).
Issue #150 adds the FULL-envelope studies (`--passive-scope full`): all 5 MOS
corners x 3 temperatures x 3 supplies x 9 independent RZ x CC combinations =
405 cells per figure, on the same design. Gain/GBW/PM
([`20261011-042113-c635487`](sim/gain-gbw-pm/records/20261011-042113-c635487.md))
shows PM >= 60 degrees at 405/405 cells (worst 64.47 degrees, FS / 125 C /
2.97 V, RZ ff, CC ff) and GBW >= 10 MHz at 405/405 cells (worst 10.726 MHz,
SS / 125 C / 2.97 V, RZ ff, CC ss); slew, swing and power
([`20261011-052206-c635487`](sim/slew-swing-power/records/20261011-052206-c635487.md))
pass 405/405 per row (worst slew 14.25 V/us, swing 2.465 Vpp, power 311 uW).
The full studies are supplementary evidence (not graded rows); DC gain is not
measured by the passive study. Issue #155 adds a PSRR full-envelope study
([`20261011-102729-6612014`](sim/psrr/records/20261011-102729-6612014.md),
405 cells per figure, measured, no pass or fail verdict); issue #173
integrates it into the characterization report as supplementary, ungraded
evidence. The remaining figures (noise, offset, CMRR, input common mode)
remain at typical passives only. The `klt signoff` verdict of
record ([`manifests/`](manifests/README.md)) is still below T1; no T1 claim
is made. The 5 V device flavors remain surveyed but not characterized, and
the 5 V stretch row stays unopened.

**Built agent-native.** Every specification, decision record, testbench, and
line of documentation here is produced by AI agents working from a ratified
spec and an append-only evidence trail — not human-authored work that agents
merely assisted with. Verification is the product: every claim traces to a
recorded result under PVT corners. Where the agents hit friction with the
open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction is
filed as a public issue against the tool itself, so the fix benefits everyone
using this PDK, not just this repo.

## Why this block, on this PDK

The three-foundry op-amp twin on GF180MCU (see sg13g2-opamp for the
program). GF180 adds one honest wrinkle the other twins lack: the PDK's
5 V-tolerant device flavors. The primary spec is 3.3 V — same as this repo's
sibling canaries and their ratified specs — with the 5 V analog rail carried
as an explicitly-labelled stretch row, in line with how the Chipalooza
Challenge #5 work across the gf180 canaries treats that rail: scoped in
only by a decision record, never silently.

The block is also deliberate bench infrastructure: LDO error amplifiers,
ADC drivers, and filter stages across the gf180 canaries embed op-amps that
have never been standalone-characterized on this PDK.

## Target specification (RATIFIED, partial)

Same row structure as the twins, at 3.3 V primary (5 V flavor as a labelled
stretch row pending a decision record). Targets are design-to bounds ratified
by [DR-0003](spec/decision-records/0003-target-spec-ratification.md); rows
whose evidence was missing at ratification stay `[TBD]`.

The full per-row table, with per-row value tags, status and binding corners,
lives in [`spec/target-spec.md`](spec/target-spec.md) — the noise, offset,
CMRR, PSRR and area rows are still `[TBD]` (open bounds), although noise,
offset, CMRR and PSRR now have committed measurements (see the status above).
See
[`spec/porting-plan.md`](spec/porting-plan.md) for what carries over from
this block's nearest same-PDK siblings (`gf180-bandgap`, `gf180-ldo`) and
`sg13g2-bandgap`'s amp-characterization testbench shape, and the
[gap-to-T1 tracker](https://github.com/2AMLogic/gf180-opamp/issues/7) for the
block's current distance from the klayout-tools T1 ("sim-validated")
design-evidence tier.

## Reproducing the results

Every recorded result comes from a committed testbench under `sim/<experiment>/testbench/`
driven by one `sim/<experiment>/run_*.py`. Prerequisites (ngspice, xschem 3.4.7, the
pinned `klt`, and the gf180mcu PDK at the open_pdks revision pinned in
`sim/harness.py`) are listed in [`sim/README.md`](sim/README.md).

```bash
sim/selftest.sh                      # fast check: no records written, one local nominal point per bench
sim/characterize.sh                  # full PVT grids; appends new records, then rebuilds the report
python3 sim/report/characterization_report.py --check   # committed report + evidence sidecar current
python3 manifests/t1_attest.py --check                  # T1 items 1/2/9/10 inventories and layout citations current
env -u KLT_TIERS_DOC klt signoff --manifest manifests/gf180-opamp.json \
                                --format json   # see manifests/README.md
```

The two `--check` commands above are also the Loom preflight gate (`buildGate` in `.loom/config.json`).

Post-layout evidence: `python3 sim/post-layout/run_pex.py` (see
[`sim/post-layout/README.md`](sim/post-layout/README.md) for its two klt builds).

Multi-corner and Monte Carlo grids go through `klt sim` (never hand-looped `ngspice`).
The experiments `sim/characterize.sh` does not drive (for example `sim/cmrr-mc/`) document
their own commands in their READMEs. The testbench inventory behind signoff T1 item 9 is
[`manifests/attest/testbench-inventory.json`](manifests/attest/testbench-inventory.json).

## License

Apache-2.0.
