# 0010: Spec-row evidence moves to the `f6eeac7` re-pin records; what supports the 350 µW power bound

- **Status**: **proposed** in PR #526; in force once that PR merges. It sets
  no spec value, moves no bound, and changes no row's ratification status.
- **Date**: 2026-12-23
- **Decided by**: Doctor agent, PR #526 (issue #240), answering findings F1
  and F4 of the EE-key review of that PR. This is not an operator ruling. The
  operator's 2026-12-06 ruling on #240 (option (a)) covers how the report
  verifies stored evidence offline, not this record.
- **Related**: #240 (the re-pin), [0003](0003-target-spec-ratification.md)
  section (b) (the power derivation), [0009](0009-per-figure-passive-scope.md)
  (power does not respond to RZ or CC), `sg13g2-opamp` DR-0015 (sibling
  precedent for an evidence change),
  [`sim/README.md`](../../sim/README.md#pdk-re-pin-re-runs-issue-240) (the
  re-run log), [`sim/report/selection.json`](../../sim/report/selection.json)

## Context

PR #526 changes the records that 11 rows of `spec/target-spec.md` section 2
cite, from the open_pdks `c6d73a3` set to its `f6eeac7` counterparts. Six of
those rows are ratified. `CLAUDE.md` sends spec changes through a decision
record, and the review found none.

The review also found that the Quiescent power row's ratification arithmetic
does not close on the nominal current the selected record reports.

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

Limits of the measured basis: it is schematic-level and does not sample device
mismatch. Passives are typical, which [0009](0009-per-figure-passive-scope.md)
shows does not affect power.

## Alternatives considered

- **Keep the reasoning in `sim/README.md` only.** Rejected: that log records
  runs, and a reader of the spec row would not find why its basis changed.
- **Edit the arithmetic in 0003.** Rejected: 0003 records what was known at
  ratification. It gets an appended pointer to this record instead.
- **Grade the rows `UNVERIFIED`, as DR-0015 does.** Rejected for the reason in
  (a): the circuit is unchanged and the new measurements exist.

## Consequences

- `spec/target-spec.md` states the measured basis in the Quiescent power row
  and keeps the 0003 derivation, labelled historical.
- A later change that raises quiescent current is judged against 350 µW by
  measurement. The ×1.2 estimate is not evidence for or against it.
