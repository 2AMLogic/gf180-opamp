# 0012: Input-referred offset row — a consumer-derived random 3σ limit (DR-3 residual (e2))

- **Status**: **proposed — not ratified.** This record derives one numeric
  limit for the input-referred offset row that [0003](0003-target-spec-ratification.md)
  left `[TBD]` as residual (e2), and reports the measured gap against it. It
  changes no other row, bound, tag or condition, it relaxes nothing that is
  ratified, and it judges nothing: the measured comparison of §5 is evidence,
  not a verdict. Under the ratification-via-PR policy
  ([2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357)), applied
  by [0003](0003-target-spec-ratification.md), [0005](0005-input-common-mode-range-row.md)
  and [0006](0006-cmrr-psrr-bounds.md), the ratification act is the
  operator's approval of the PR that carries this record, after its two
  non-author spec reviews. Until that act the limit binds nothing and the
  spec cells that carry it read *proposed*. The line will still read
  `proposed` after the merge, because no automation rewrites a merged
  record. A later reader should treat this record as ratified only on
  finding the operator's explicit approval on
  [PR #602](https://github.com/2AMLogic/gf180-opamp/pull/602), the carrying
  PR. The merge is not that approval: a merged copy of this record without
  it is still a proposal.
- **Date**: 2026-12-24. **Build base**: `3b613316` (`origin/main`).
- **Decided by**: Builder agent, issue #62. The operator's ruling of
  2026-12-23 ([comment](https://github.com/2AMLogic/gf180-opamp/issues/62#issuecomment-8016445982),
  attended `/fleet:decide` round `20261223-r49`, `r49-q52`, option a)
  opened this record for the offset row alone while noise input A6 is
  pending; that ruling ratified nothing. Ratification is the operator's
  approval of the carrying PR.
- **Related**: #62 (this record's issue; `Part of`, it stays open for the
  noise row); #545 (closed; PR #547); #7 and #242 (T1 tracker; items 5 and 6
  wait on this row); [0002](0002-performance-target-bounds.md) (the
  `3σ, mismatch MC N≥300 + process corners` basis);
  [0003](0003-target-spec-ratification.md) (residual (e2));
  [0005](0005-input-common-mode-range-row.md) (input common-mode range);
  [0007](0007-noise-offset-requirement-basis.md) §§1, 3.3, 4, 5, 7 (the
  derivation rules, the consumer questions and the opening conditions);
  the reviewed working proposal
  [`spec/dr0007-offset-proposal.md`](../dr0007-offset-proposal.md) (PR #548),
  whose derivation and checklist this record carries into the numbered
  series; the Stage 0 offset
  [note](../../sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md)
  (PR #525) and the DR-0007
  [finding note](../../sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md)
  (PR #547).

## 1. Three things kept apart

The separation [0007 §1](0007-noise-offset-requirement-basis.md) requires.

| Step | What it is | State in this record |
|---|---|---|
| **Design-to requirement** | A limit derived from a consumer allocation by an explicit, unit-carrying transfer argument | **Derived and proposed** (§3): input-referred random 3σ ≤ 0.5319 mV. |
| **Ratification** | Independent approval of the limit | **Not yet given** (§7): the operator's approval of the carrying PR. |
| **Measured compliance** | PASS/FAIL of committed evidence against a ratified limit | **No verdict is issued.** Against the proposed limit the committed design is measured **not met** at the grid's conditions (§5); at the consumers' operating points it is **unknown** (§5.3). |

## 2. Why this record may open ([0007 §7](0007-noise-offset-requirement-basis.md))

The consumer answers are the pinned records the finding note §8 cites. Their
currency was re-checked at build time: at `gf180-bandgap` main head
`e2942cb80b7d` the answers file (blob `d5e239f5…`) and the error budget
(blob `c3e107ad…`) are identical to the pinned `0cb910b138bf` versions, and
at `gf180-ldo` main head `fbcff74f118c` DR-0045 (blob `2956991e…`) is
identical to the pinned `7d037302f2d2` version. No consumer figure changed,
so nothing was re-derived.

| §7 condition | State at build time | Source |
|---|---|---|
| Q1–Q3, `gf180-ldo` | Answered. Q1: **no amplifier offset ceiling is allocated**; the ±36 mV (3σ) output window is regulator-only. Q2: 1/β = 1.5, amplifier-input VCM = 1.20 V. Q3: output noise not budgeted | [DR-0045](https://github.com/2AMLogic/gf180-ldo/blob/7d037302f2d2e07d2890b6741b46275a0af899e1/spec/decision-records/DR-0045-error-amp-slot-offset-divider-noise-answers.md) at `7d037302f2d2` (issue #790, PR #794) |
| Q4, `gf180-bandgap` | Answered for the **untrimmed** budget: input-referred random offset 0.5319 mV (3σ), σ = 0.1773 mV, equal to 8.58 mV (3σ) at VREF through 16.13 V/V; both historical DUT. The trimmed budget is not budgeted | [answers](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/amplifier-allocation-answers.md) and [error budget](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/bandgap_error_budget.md) §2.2, §2.4, §2.7b at `0cb910b138bf` (issue #528, PR #534) |
| Q5, `gf180-bandgap` | Band known: 0.1–10 Hz at VREF. **Threshold pending** (operator ruling A6); amplifier share and frequency-dependent transfer not stated | answers file Q5; `spec/tbd-row-evidence.md` Row 2 still reads "threshold TBD" at main head `e2942cb80b7d` |
| Q6, `gf180-bandgap` | Answered at the nominal point only: 0.704787 V and 0.704621 V (mean 0.704704 V) at tt / 27 °C / 3.30 V, historical DUT; unreported over −40…125 °C and 2.97–3.63 V | answers file Q6 |
| Stage 0 output committed | Committed for offset ([Stage 0 note](../../sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md), PR #525, `01d307cf`) and for noise ([finding note](../../sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md) §1.2, PR #547, `87b47b5d`) | — |
| Stage 1/2 execution approved | No approval exists, none is requested, and this record relies on no such run | [0007 §5](0007-noise-offset-requirement-basis.md) |

Q5 is the one condition not met. The operator's ruling of 2026-12-23
answers it for this record: the numeric record may open for the offset row
alone while A6 is pending. The noise row is therefore not touched (§8).

## 3. Derivation ([0007 §4](0007-noise-offset-requirement-basis.md), applied as written)

Rules 1, 3 and 4, applied before any measured value in §5 is consulted.

### 3.1 Limit (rule 1: `Vos,max = A_off / G_off`)

| Quantity | Value | Units and kind | Source |
|---|---|---|---|
| `A_off` — the amplifier's allocation | 8.58 mV (3σ) | volts **at VREF**; random; a 3σ line of the untrimmed budget (±2 % of 1.20 V = ±24 mV at VREF, 3σ), built by the consumer as 0.5319 mV × 16.13 V/V | answers file Q4; error budget §2.2, §2.7b |
| `G_off` — transfer to the system node | 16.13 V/V (DC) | V at VREF per V of amplifier input offset: the DC series-offset sensitivity `dVref/dVos`, **mean** over 81 PVT corners (16.02–16.21); historical DUT | answers file Q4; error budget §2.4 |
| `Vos,max = A_off / G_off` | 8.58 mV / 16.13 V/V = **0.5319 mV** | volts **at the amplifier input**; random; 3σ — the figure the consumer states input-referred | — |

**Proposed limit: input-referred random offset 3σ ≤ 0.5319 mV, i.e.
σ ≤ 0.1773 mV**, for the untrimmed budget at the consumer's stated
conditions (2.97–3.63 V, −40…125 °C). Its premise is the consumer's own
statement that its Q4 line binds any amplifier in the slot, including a
replacement (working proposal §2.1, §2.4).

**Statistic compared against it.** The basis [0002](0002-performance-target-bounds.md)
ratified, `3σ, mismatch MC N≥300 + process corners`, taken per point:
random 3σ is 3 × the sample σ (n − 1) of the input-referred mismatch offset,
the spread alone, which is the form the consumer's allocation takes.

### 3.2 Transfer choice (working proposal §2.2)

`A_off` and `G_off` are not independent here. The consumer's 8.58 mV line
is its 0.5319 mV figure multiplied by the 81-corner **mean** sensitivity, so
dividing by the same mean returns exactly the input-referred figure the
consumer states and declares binding on every amplifier in its slot.
Dividing by the largest corner sensitivity instead gives 8.58 mV / 16.21 V/V
= 0.5293 mV, 0.5 % tighter. The consumer does not apply that standard to its
own amplifier, and it states the slot's allocation input-referred, so this
record keeps the stated 0.5319 mV and mints no figure the consumer does not
publish. If the consumer restates its line as a per-corner ceiling at VREF,
the limit becomes `A_off` over the worst-corner DC transfer of the current
core, which is unmeasured.

### 3.3 Combination rule

The consumer's budget is itself a 3σ figure, so its random contributors —
amplifier 8.58 mV, core mirror 6.06 mV, cascode < 0.02 mV, resistor 3.92 mV
and PNP 2.06 mV at VREF — combine **in RSS at a common 3σ** (11.42 mV), and
the deterministic +2.00 mV systematic reserve is added **linearly after**
the RSS (13.42 mV in total against the 24.0 mV target; error budget §2.7b,
quoted, not re-derived). This block's random term therefore combines in
quadrature with the consumer's other lines, never linearly.

### 3.4 What rules 3 and 4 leave unset

- **One allocation exists and is used alone** (rule 3). It is averaged with
  no other figure, and no looser reading is picked (Alternatives considered).
- **The `gf180-ldo` slot stays unset** (rule 4): the consumer allocates no
  ceiling, and its 2.33 mV random 3σ and 0.61 mV systematic worst-corner
  figures describe its in-tree amplifier.
- **The trimmed budget stays unset** (rule 4): the consumer does not budget it.
- **The systematic term stays unset.** The consumer's Q4 table also carries
  a +2.00 mV systematic reserve at VREF (0.124 mV input-referred through the
  same 16.13 V/V), which it labels an unverified placeholder. This record
  deliberately does not adopt it as a limit. The block's mismatch-off
  readings are reported beside it in §5.2.
- **No measured value of this block enters this section.** A measured maximum
  plus a margin is not a derivation ([0007 §1](0007-noise-offset-requirement-basis.md)).

## 4. What the limit covers

- **Random 3σ only.** It is the mismatch spread. The systematic offset and
  the temperature drift of the point mean are **not part of the limit and
  are reported separately** (§5.2, and the generated characterization
  report's derived drift view).
- **Conditions.** The consumer's: 2.97–3.63 V and −40…125 °C, the grid's
  five MOS corners with typical passives.
- **Input common mode.** The limit covers 1.20 V ≤ VCM ≤ 2.70 V, the
  range of this block's input-common-mode row
  ([0005](0005-input-common-mode-range-row.md), itself proposed). The range
  is stated here as numbers: a later change to that row does not move this
  limit's scope without a record.
- **Evidence coverage (a gap against item 5, not a narrowing of the
  limit).** The committed evidence holds VCM = VDD/2 (1.485–1.815 V).
  Input-referred mismatch depends on the operating point, so **compliance
  elsewhere in the range is unknown**. Offset with mismatch on at the LDO's
  1.20 V is unmeasured and is an obligation of the row.
- **Below the range.** The bandgap's ≈ 0.705 V (nominal point only,
  historical DUT) is outside this limit's scope and **unsupported as
  drawn** — this block has no valid operating point there (§5.3). The
  limit adopts that slot's allocation, but meeting it here would not show
  that the block fits the slot.
- **Not a yield claim.** 3σ at N = 300 is a statistic; tails beyond 3σ are
  not demonstrated.

## 5. Measured comparison (evidence; not a verdict)

### 5.1 At the grid's conditions

| Quantity | Value | Where |
|---|---|---|
| Worst random 3σ over the 45 points | **14.839 mV** (σ 4.946 mV, the grid's worst σ) at typical / 27 °C / 3.30 V, VCM 1.65 V, N = 300 | Stage 0 note §3, §5; finding note §2.1 |
| Proposed limit | 0.5319 mV input-referred random 3σ | §3 |
| **Ratio, random 3σ to random 3σ** | **27.9×** (14.839 / 0.5319 = 27.90) | — |
| Linear statistic, kept apart | abs(mean) + 3σ = **15.458 mV** at the same point (mean −0.619 mV); 29.1×, not like-for-like | Stage 0 note §5 |
| Against the two readings set aside (§3.2 and Alternatives considered) | 28.0× against 0.5293 mV; 11.6× against 1.282 mV | working proposal §3.1 |

Against every reading of §3 the measured statistic is more than ten times
the limit, so the choice between readings does not decide whether the
committed design reaches it.

### 5.2 What the evidence does and does not cover

- **Grid.** 5 MOS corners × −40 / 27 / 125 °C × 2.97 / 3.30 / 3.63 V = 45
  points; mismatch Monte Carlo N = 300 per point (13 500 units, all valid),
  base seed 45; unity-gain follower at DC, `Ibias` = 10 µA; VCM = VDD/2;
  typical passives. σ spans 4.286–4.946 mV over the grid.
- **Systematic offset, reported separately.** With mismatch switched off the
  grid record's deterministic control gives −0.003 mV at typical / 27 °C /
  3.30 V ([grid record](../../sim/offset-mc/records/20261010-185141-e4be1ac.md),
  Controls). The matched-device ICMR sweep puts the mid-supply follower
  error between −0.035 and +0.015 mV over the 45 points and −0.014 mV at
  nominal; the two nominal readings differ by 11 µV and the records do not
  isolate why (working proposal §3.2). A dedicated systematic sweep over
  the 45 points has not been run.
- **Drift, reported separately.** The generated report derives a drift view
  from the point means, each with a standard error of σ/√300; it flags 2 of
  the 30 corner-and-supply segment drifts as resolved at its
  2-standard-error threshold, and notes that a few chance flags are expected
  for zero true drift ([characterization report](../../sim/reports/characterization-report.md)).
  No drift is part of the limit.
- **Not a tail-yield demonstration.** A single-point σ carries a relative
  standard error of about 4.1 %, the worst of 45 noisy estimates is biased
  high, and N = 300 cannot check the tails.

### 5.3 At the consumers' operating points: unknown

- **LDO, VCM = 1.20 V** (inside the limit's scope, §4). Valid with mismatch off: the explicit 1.20 V sample
  passes at all 45 PVT points, 15 mV above the common lower edge of 1.185 V,
  with a smallest device margin of +11.1 mV (XM5, ss / −40 °C / 2.97 V;
  [ICMR record](../../sim/input-common-mode/records/20261102-223808-79ec73a.md)).
  **Offset with mismatch on at 1.20 V is unmeasured**, and that margin is of
  the same order as this block's mismatch σ.
- **Bandgap, VCM ≈ 0.7047 V (Q6).** The consumer's nominal point only, on
  its earlier core. It **falls below every passing interval** of the same
  ICMR sweep (lowest passing sample 0.925 V at ff / 125 °C / 2.97 V). This
  block has no valid operating point there as drawn, and the 16.13 V/V
  transfer was measured on the consumer's earlier core, so no measured
  comparison at this operating point exists.
- **Scale at the system node, conditional twice over.** Through the
  historical-DUT gain, 14.839 mV × 16.13 V/V = 239 mV at VREF against the
  ±24 mV untrimmed window (10.0×). It rests on a gain measured on another
  core and on a VCM that is not the consumer's; it is not a verdict.

## 6. Reachability and route ([0007 §4](0007-noise-offset-requirement-basis.md) rule 5)

Rule 5: a limit the committed design does not reach is said so and routed;
it is not loosened. **The committed design does not reach this limit**:
27.9× on the like-for-like statistic at the grid's conditions (§5.1).
Whether a resize of this topology could reach it is **not established**; no
closure study exists for this block.

By arithmetic only: mismatch σ follows the Pelgrom area law, σ ∝ 1/√(W·L),
so at unchanged `gm` ratios a 27.9× reduction needs 27.9² ≈ 780× the matched
gate area. The consumer's amplifier, whose budget line this limit adopts,
draws a 1800 µm² input pair and an 871.2 µm² mirror load (error budget
§2.2); this block draws
3.6 µm² and 6 µm² ([`design/opamp_sizing.md`](../../design/opamp_sizing.md)
§5), 500× and 145× less. That is scaling, not a measurement, and it does not
say what such area would cost the other rows of the spec.

**Route** (working proposal §3.4). On 2026-12-24 the operator ruled
([comment](https://github.com/2AMLogic/gf180-opamp/pull/602#issuecomment-8035296898)):
keep the bandgap's offset allocation as the target and plan a separate
closure study, with the measured 27.9× gap stated plainly. That ruling sets
direction only. It ratifies nothing and authorizes no simulation.

1. **A closure study toward a superseding sizing record in this
   repository**, chosen by that ruling. At the scale above it cannot open as a plain
   resize proposal: it would first establish whether enlarging the matched
   groups can close the gap with the ratified rows held, and become a
   technique record (trim, chopping, auto-zeroing or a consumer-side
   correction) if sizing cannot.
2. **Consumer renegotiation on the `gf180-bandgap` tracker**, not chosen:
   the allocation is kept as the target. A later operator decision could
   reopen it.

Either route needs the transfer on the consumer's current core and a common mode at
which this block can operate. **The study and any simulation are outside
this record**: nothing here authorizes a `klt sim` run, a fleet submission
or spend.

Sibling precedent: `sky130-opamp`
[DR-009](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-009-offset-target.md)
(status *proposed*) keeps its bandgap's stated allocation as the target,
not lowered to the measurement, and reports the row as measured, not met;
[DR-011](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-011-offset-closure-sizing-feasibility.md)
(status *proposed*) is the closure study that found sizing alone
insufficient there and routed the gap to a technique study. Both are
measurements on another PDK, supply and sizing: they set the pattern — keep
the limit, measure the lever, route — not a number for this block.

## 7. Ratification

- **What ratifies the limit:** the operator's approval of the PR carrying
  this record ([0007 §1](0007-noise-offset-requirement-basis.md)), after
  both non-author spec reviews — the [EE key](../../ratification/ee-key/SKILL.md)
  for technical soundness and the [market key](../../ratification/market-key/SKILL.md)
  for competitiveness — and Judge review. The Builder ratifies nothing.
- **What ratification would do:** make ≤ 0.5319 mV input-referred random
  3σ this block's ratified design-to limit for the offset row. It would
  **not** ratify the row as met — the gap of §5.1 stands — and it would not
  make the block compatible with either consumer: compliance at the
  consumers' operating points stays unknown until measured.
- **Decided by the 2026-12-24 ruling (§6), as direction only:** the stated
  bandgap allocation is kept as the target, and the rule-5 route is a
  separate closure study.
- **Reserved for the operator, not decided here:** the ratification itself;
  whether measured compliance at the consumer VCMs must precede it or is
  recorded as unknown; and the A6 disposition that gates the noise row.

## 8. The noise row is not opened

The noise row stays `[TBD]` (residual (e1)). Its one consumer-named band
(0.1–10 Hz at VREF) is known and integrated, but Q5's threshold awaits
ruling A6 and the amplifier's share and frequency-dependent transfer are not
stated, so [0007 §4](0007-noise-offset-requirement-basis.md) rules 2 and 4
yield no limit. The operator's ruling of 2026-12-23 scopes this record to
the offset row.

## Alternatives considered

- **1.282 mV, the budget table's closing headroom.** Holding the consumer's
  other four random lines and its systematic reserve fixed, everything left
  under the 24.0 mV target is √((24.0 − 2.00)² − 7.51²) = 20.68 mV at VREF,
  or 1.282 mV input-referred (working proposal §2.4). Rejected: it is this
  block's arithmetic on the consumer's table, not an allocation. The
  consumer posted 8.58 mV and declared it binding; the margin belongs to the
  consumer, and awarding it to the amplifier would be this block making the
  consumer's allocation decision (rule 3, rule 5).
- **0.5293 mV, the worst-corner transfer.** Not minted: the consumer states
  the allocation input-referred and built its line with the mean transfer
  (§3.2). The difference is in the tightening direction.
- **The LDO's 2.33 mV or 0.61 mV, or an average of the two consumers'
  figures.** Rejected: the LDO allocates no ceiling, rule 3 forbids
  averaging, and rule 4 keeps an unset allocation unset.
- **The systematic component alone** (the `sg13g2-opamp` pattern). Rejected:
  this block holds a dedicated mismatch-off measurement at one point only,
  and a consumer-derived random allocation does exist, so the pattern does
  not fit.
- **A limit at or above the measured maximum, or any measured maximum plus a
  margin.** Rejected: [0007 §1](0007-noise-offset-requirement-basis.md)
  bars it, and no target here is set from measured performance.
- **Loosening the limit so the row passes.** Rejected: rule 5 routes an
  unreachable limit; the measured figure is never the reason to move it.
- **Waiting for Stage 1 (offset at 1.20 V) before opening.** Not required:
  the operator's ruling opened the record, and it relies on no such run. It
  records compliance at the consumer VCMs as unknown instead (§5.3).

## Consequences

- `spec/target-spec.md` §2, offset row: the Target, Statistical-basis and
  Status cells carry the limit as `[DR-12] — proposed, not ratified`; the
  `[DR-n]` legend gains the `[DR-12]` exception. The noise row and every
  other row are unchanged.
- The Consumers section's two Offset entries state what each consumer
  allocates and where this block stands: the bandgap slot **not met** at the
  grid's conditions and unknown at its own VCM; the LDO slot unknown.
- The generated characterization report classifies the row
  `proposed-not-graded`: no verdict, and the selected record's figures are
  listed as information only, never as a worst value beside the proposed
  bound (the rule the DR-5 and DR-6 rows already follow).
- `manifests/gf180-opamp.json` keeps the row a declared gap of item 5
  ("no ratified 3-sigma bound"). Dropping the gap needs the signoff runner to
  grade the limit, which is a `klt sim` run and is not authorized here. T1
  items 5 and 6 are not satisfied for this row by this record.
- The working proposal stays as the reviewed pre-opening draft; this record
  supersedes none of its figures.
- Issue #62 stays open for the noise row, the ratification and any approved
  follow-up.

## Sources

This repository at `3b613316`:

- [0002](0002-performance-target-bounds.md) §(a); [0003](0003-target-spec-ratification.md)
  residual (e2); [0005](0005-input-common-mode-range-row.md);
  [0007](0007-noise-offset-requirement-basis.md) §§1, 3.3, 4, 5, 7;
  [`spec/target-spec.md`](../target-spec.md) §2 and its Consumers section;
  [`spec/dr0007-offset-proposal.md`](../dr0007-offset-proposal.md) §§2–5.
- Stage 0 offset note
  `sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md` with its
  two tables; grid record `sim/offset-mc/records/20261010-185141-e4be1ac.md`;
  re-mint at the current pin `sim/offset-mc/records/20261102-180605-ce516ce.md`.
- DR-0007 finding note
  `sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md` (§2 offset
  statistics, transfer and operating point; §3.1 options; §3.3 sibling
  precedents; §5 unresolved inputs).
- ICMR record `sim/input-common-mode/records/20261102-223808-79ec73a.md`;
  [`design/opamp_sizing.md`](../../design/opamp_sizing.md) §5.

Consumers, read-only:

- `gf180-bandgap`
  [amplifier allocation answers, Q4–Q6](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/amplifier-allocation-answers.md)
  and [error budget](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/bandgap_error_budget.md)
  §2.2–2.4, §2.7b, at `0cb910b138bf` (issue #528, PR #534); for A6,
  `spec/tbd-row-evidence.md` Row 2 and the README output-noise row at main
  head `e2942cb80b7d`.
- `gf180-ldo` [DR-0045, Q1–Q3](https://github.com/2AMLogic/gf180-ldo/blob/7d037302f2d2e07d2890b6741b46275a0af899e1/spec/decision-records/DR-0045-error-amp-slot-offset-divider-noise-answers.md)
  at `7d037302f2d2` (issue #790, PR #794).

Sibling amplifier block, read-only: `sky130-opamp` DR-009 and DR-011 at
`0ae91577ef65` (links in §6).
