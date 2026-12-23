# 0010: Spec-row evidence moves to the `f6eeac7` re-pin records; what supports the 350 µW power bound

- **Status**: **proposed** in PR #526; in force once that PR merges. It sets
  no spec value, moves no bound, and changes no row's ratification status.
- **Date**: 2026-12-23
- **Decided by**: Doctor agent, PR #526 (issue #240), answering the EE-key
  reviews of that PR: findings F1 and F4 at `0940a032`, then F1 and F2 at
  `b2bebbdf`. This is not an operator ruling. The
  operator's 2026-12-06 ruling on #240 (option (a)) covers how the report
  verifies stored evidence offline, not this record.
- **Related**: #240 (the re-pin), [0003](0003-target-spec-ratification.md)
  section (b) (the power derivation), [0009](0009-per-figure-passive-scope.md)
  (power does not respond to RZ or CC), `sg13g2-opamp` DR-0015 (sibling
  precedent for an evidence change), `sg13g2-opamp`
  `sim/open-loop-ac/records/20260910-221601-22feaba.csv` (the twin's
  supply-current grid, source of the ×1.2 spread),
  [`sim/README.md`](../../sim/README.md#pdk-re-pin-re-runs-issue-240) (the
  re-run log), [`sim/report/selection.json`](../../sim/report/selection.json)

## Context

PR #526 changes the records that 11 rows of `spec/target-spec.md` section 2
cite, from the open_pdks `c6d73a3` set to its `f6eeac7` counterparts. Six of
those rows are ratified. `CLAUDE.md` sends spec changes through a decision
record, and the review found none.

The review also found that the Quiescent power row's ratification arithmetic
does not close on the nominal current the selected record reports. A second
review asked which bench condition the measured figure depends on, and why
this design's spread is so much smaller than the twin's.

## Decision

### (a) The evidence re-base

Each row cites the `f6eeac7` record of the same experiment:

| Rows | `c6d73a3` record | `f6eeac7` record |
|---|---|---|
| DC gain, GBW, phase margin | `gain-gbw-pm` `20261010-161514-0127eb7` | `20261018-215225-119ceb4` |
| Slew rate, output swing, quiescent power | `slew-swing-power` `20261010-161852-0127eb7` | `20261018-215237-119ceb4` |
| Input-referred noise | `noise` `20261010-163507-0127eb7` | `20261018-215228-119ceb4` |
| Input-referred offset | `offset-mc` `20261010-185141-e4be1ac` | `20261102-180605-ce516ce` |
| CMRR, systematic | `cmrr` `20261010-163601-0127eb7` | `20261018-215233-119ceb4` |
| CMRR, mismatch | `cmrr-mc` `20261010-202454-e4be1ac` | `20261018-185100-2cee40d` |
| PSRR, systematic | `psrr` `20261010-163854-0127eb7` | `20261018-215235-119ceb4` |
| PSRR, mismatch | `psrr-mc` `20261011-145434-286b06c` | `20261102-164715-66ddda7` |
| Input common-mode range | `input-common-mode` `20261010-164310-0127eb7` | `20261102-223808-79ec73a` |

The old records stay committed and unedited.

`sg13g2-opamp` DR-0015 is the closest precedent and reaches the opposite
result: it grades the affected rows `UNVERIFIED`. There the design netlist
changed, so the old records described a different circuit. Here both records
of every pair carry the same DUT hash (`33b58dac…`), only the PDK build
changed, and every row has a new measurement on the new build. No graded worst
value, binding corner or pass count moved, so the rows keep their verdicts.

### (b) Quiescent power: the measured grid supports the bound

[0003](0003-target-spec-ratification.md) section (b) derived the 350 µW bound
before any PVT measurement existed, from a local DC operating-point check and
the `sg13g2-opamp` twin's ×1.2 corner-current spread. That formula depends on
which nominal current it starts from:

| Basis | Nominal current | Spread | Worst case at 3.63 V |
|---|---|---|---|
| 0003, local DC check | 80.70 µA | ×1.2 (twin) | 351.5 µW |
| Same formula, 45-point grid nominal | 82.93 µA | ×1.2 (twin) | 361.2 µW |
| Measured, 45-point grid | 82.93 µA | ×1.033 (measured) | **310.98 µW** (85.67 µA, FF / −40 °C) |

The second line is above the bound, so the ×1.2 formula no longer supports
350 µW. The measurement replaces it as the row's basis: 45/45 points pass and
the worst is 11% below the bound. From 82.93 µA, the bound allows a spread of
up to ×1.163 at the 3.63 V rail.

**The bound stays at ≤ 350 µW.** Raising it to fit the 361.2 µW estimate would
relax a ratified bound without a measured need. Tightening it toward the
measurement is a separate decision for the operator, not proposed here.

The re-pin did not move the grid nominal. The `c6d73a3` grid record also
reports 82.93 µA and 273.66 µW at typical / 27 °C / 3.30 V. The value that
moved is the separate local control, 266.3 to 273.7 µW. Its ngspice version
changed along with the PDK build, so the cause is not separated.

#### What the grid measures, and the bias condition

The bench drives the `ibias` pin from an ideal 10 µA source, and the measured
supply current includes that branch. The bias devices mirror the reference
1 : 1 : 6 (MB1, M5 and M7 at W = 6, 6 and 36 µm, all L = 2 µm). The supply
current is the reference plus the tail and output-branch currents, so the
drawn total is 8 × 10 µA = 80 µA and the total follows the reference.

The grid therefore measures how far the two mirror outputs depart from their
drawn ratio over process, temperature and supply. Its 45 points run from 80.55
to 85.67 µA, which is 0.7% to 7.1% above the drawn 80 µA. The ×1.033 spread
is not a spread of the reference, which the bench holds exact.

The committed `ibias` sweep measures what a reference error costs, at the
power-binding point FF / −40 °C / 3.63 V
([record `20261011-141530-cb03235`](../../sim/ibias-cl-sensitivity/records/20261011-141530-cb03235.md)):

| `ibias` | Supply current | Power | Against ≤ 350 µW |
|---|---|---|---|
| 9 µA | 77.22 µA | 280.30 µW | below |
| 10 µA | 85.67 µA | 310.98 µW | below |
| 11 µA | 94.11 µA | 341.62 µW | below |
| 12 µA | 102.54 µA | 372.24 µW | above |

Interpolated between the last two rows, the bound is reached at 11.27 µA, a
reference 12.7% high. That record ran on `c6d73a3` and has no `f6eeac7`
counterpart. Its 10 µA point equals the selected grid's worst point to the
printed digits.

No spec row sets a tolerance on the reference, and this block has no reference
of its own ([`design/opamp_sizing.md`](../../design/opamp_sizing.md) §4).
Setting a tolerance is a separate decision and is not made here.

#### Why the twin's ×1.2 did not carry over

The twin's 99.9 to 119.7 µA is also total supply current under an ideal 10 µA
reference, so its spread is mirror error as well and the two designs compare
like for like:

| | `sg13g2-opamp` | This design |
|---|---|---|
| Bias mirror length, rail | 0.52 µm, 1.2 V | 2 µm, 3.3 V |
| Drawn total | 74.2 µA | 80.0 µA |
| Measured nominal | 109.70 µA | 82.93 µA |
| Excess over drawn, nominal | 35.5 µA (48%) | 2.93 µA (3.7%) |
| Lowest and highest point | 99.85 and 119.66 µA | 80.55 and 85.67 µA |
| Highest over lowest | ×1.198 | ×1.064 |
| Highest over nominal | ×1.091 | ×1.033 |
| −40 °C to 125 °C (typical MOS, nominal supply) | −10.7% | −5.0% |
| Minimum to maximum supply (typical MOS, −40 °C) | +6.3% | +0.5% |
| Highest point | SS / −40 °C / 1.32 V | FF / −40 °C / 3.63 V |

The twin's column is from its supply-current grid and its
`design/opamp_sizing.md` at `c9a0fd5`. This design's is from record
`20261018-215237-119ceb4`.

Two things account for the gap:

1. **The ratio was applied to a different base.** ×1.2 is the twin's highest
   point over its lowest, and 0003 multiplied this design's nominal by it. The
   matching ratio is highest over nominal: ×1.091 for the twin, ×1.033 here.
2. **Only the mirror excess can move, and it is much smaller here.** With an
   ideal reference the drawn total is fixed. What varies is how far the
   mirror outputs depart from their drawn ratio. At nominal that excess is
   48% of the drawn total in the twin and 3.7% here. The twin's mirror is
   0.52 µm long on a 1.2 V rail, and this one is 2 µm long on a 3.3 V rail.
   The supply axis shows the difference most directly: +6.3% against +0.5%.

Both designs draw the most current at −40 °C, and in both the current falls
as temperature rises at every corner and supply. Leakage therefore does not
set the worst case. The predicted binding corner, FF / 125 °C / 3.63 V on
"leakage + fastest devices", was right about process and supply and wrong
about temperature. The spec row's Binding-corner cell now gives the measured
corner beside the prediction, in the form the twin's row uses.

Not established: which device property makes the excess fall with
temperature, and how the excess divides between the two mirror outputs. The
grid keeps power, supply current and output voltage per point, not per-device
currents. A regenerable local check (`design/check_dc_op.py`, not a record)
on the pinned PDK puts the nominal excess in the output sink: M7 carries
62.97 µA against a drawn 60 µA, and the tail M5 carries 9.95 µA. Output
conductance across M7's drain-voltage difference accounts for about 0.7 µA of
that 2.97 µA (0.90 µS × 0.78 V). The other 2.3 µA is not attributed. The
operating-point printout in `design/opamp_sizing.md` §7 predates the re-pin
and shows 60.75 µA.

#### Limits of the measured basis

It is schematic-level, it does not sample device mismatch, and it holds the
reference at exactly 10 µA. Passives are typical, which
[0009](0009-per-figure-passive-scope.md) shows does not affect power.

## Alternatives considered

- **Keep the reasoning in `sim/README.md` only.** Rejected: that log records
  runs, and a reader of the spec row would not find why its basis changed.
- **Edit the arithmetic in 0003.** Rejected: 0003 records what was known at
  ratification. It gets an appended pointer to this record instead.
- **Grade the rows `UNVERIFIED`, as DR-0015 does.** Rejected for the reason in
  (a): the circuit is unchanged and the new measurements exist.

## Consequences

- `spec/target-spec.md` states the measured basis in the Quiescent power row
  and keeps the 0003 derivation, labelled historical. The row also states the
  bias condition of its numbers and gives the measured binding corner beside
  the predicted one.
- The 350 µW bound is shown at a 10 µA reference only. The committed sweep
  passes at 11 µA and exceeds the bound at 12 µA at the binding point, so a
  consumer's reference tolerance matters to this row and no row states one.
- A later change that raises quiescent current is judged against 350 µW by
  measurement. The ×1.2 estimate is not evidence for or against it.
