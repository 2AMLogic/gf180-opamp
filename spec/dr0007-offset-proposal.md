# DR-0007 working proposal: consumer-derived input-offset candidate and §7 readiness checklist (offset row, DR-3 residual (e2))

- **Status**: **working proposal — pending review and numeric ratification.**
  An unnumbered draft, kept outside the numbered decision-record index
  ([`README.md`](README.md)). It is not a decision record. It derives one
  candidate input-referred offset limit from a consumer allocation, reports
  the measured gap against it, and records what still blocks the numbered
  record under
  [DR-0007 §7](decision-records/0007-noise-offset-requirement-basis.md).
  It ratifies nothing and changes no row, bound, tag or condition of
  [`target-spec.md`](target-spec.md): the noise and offset rows stay
  `[TBD]` (DR-3 residuals (e1), (e2)). It authorizes no simulation, fleet
  submission, spend, circuit change or new measurement. Acceptance of the
  PR that carries it completes this draft's review. The numbered record
  needs its own independent reviews and operator approval (§5).
- **Date**: 2026-12-19. **Build base**: `87b47b5d` (`origin/main`).
- **Revised**: 2026-12-21, after the EE-key review of head `cea22ef6`. The
  premise and the transfer of the candidate are stated (§2.1, §2.2, §2.4),
  the sibling precedent and the DR-0007 §4 rule 5 reachability and routing
  are added (§2.4, §3.4), and one consumer input is added to the register
  (O7, §4.3). The candidate's value and every measured figure are
  unchanged.
- **Prepared by**: Builder agent, issue #62 — the preparation direction
  selected on 2026-12-19 (option a: a consumer-derived offset proposal with
  the measured gap, noise left pending; an auto-selection under `--yolo` at
  78 % confidence, not an operator ruling). That selection grants no numeric
  approval.
- **Related**: #62; #525 and #547 (Stage 0 evidence, merged); #545 (closed);
  #7 and #242 (T1 tracker; its items 5 and 6 wait on these rows);
  [DR-0002](decision-records/0002-performance-target-bounds.md) (the
  `3σ, mismatch MC N≥300 + process corners` basis);
  [DR-0003](decision-records/0003-target-spec-ratification.md) (residual
  (e2)); [DR-0005](decision-records/0005-input-common-mode-range-row.md)
  (input common-mode range).

## 1. Three things kept apart

The separation [DR-0007 §1](decision-records/0007-noise-offset-requirement-basis.md)
requires, and where this draft leaves the offset row:

| Step | What it is | State in this draft |
|---|---|---|
| **Design-to requirement** | A limit derived from a consumer allocation by an explicit, unit-carrying transfer argument | One **candidate** (§2). Derived, not ratified. |
| **Ratification** | Independent approval of the limit, carried by the numbered record | Not requested here (§5). |
| **Measured compliance** | PASS/FAIL of committed evidence against a ratified limit, FAILs disclosed | No verdict (§3): the gap is reported at the grid's own conditions; compliance at the consumer operating points is unknown. |

## 2. Candidate derivation

Source: [DR-0007 §4](decision-records/0007-noise-offset-requirement-basis.md),
rules 1, 3 and 4, applied before any measured value in §3 is consulted. The
consumer figures are quoted from the pinned consumer records listed under
Sources, read-only; nothing from a consumer is re-derived here, except the
one alternative reading that §2.4 sets out and labels as this draft's own
arithmetic.

### 2.1 The consumer inputs as answered

| Consumer | What it states for an amplifier in its slot | Status of the figure | This sibling's reuse status | Yields a candidate? |
|---|---|---|---|---|
| `gf180-bandgap` (Q4), untrimmed budget | Input-referred random offset **0.5319 mV (3σ)**, σ = 0.1773 mV; **8.58 mV (3σ) at VREF** through 16.13 V/V. Its answer adds: "Any amplifier in this slot must meet the Q4 input-offset allocation for the untrimmed budget" | The budget line of the consumer's **in-tree amplifier**: that amplifier's Pelgrom-scaled mismatch at its adopted sizing, not a share obtained by dividing the ±24 mV window (below). Budget in force, carried from a historical schematic; the gain was measured on the consumer's earlier core. Both **historical DUT** | `evaluate` | **Yes** (§2.2), on the consumer's statement that the line binds the slot (§2.4) |
| `gf180-bandgap`, trimmed ±0.5 % budget | **Not budgeted**: its error budget allocates the untrimmed ±2 % budget only | — | — | No |
| `gf180-ldo` (Q1, Q2) | **No amplifier offset ceiling is allocated.** 2.33 mV random 3σ (3.49 mV at VOUT) and 0.61 mV systematic worst corner (0.91 mV) are the *budgeted contribution of its in-tree amplifier*: committed but descriptive, not a ceiling. Its record adds that "a replacement amplifier must be judged against the ±36 mV window" | Descriptive | `kept` (it keeps its own amplifier) | No |

**The two consumers' figures are the same kind of number. What differs is
what each consumer says about its own.** Both are the predicted mismatch of
an in-tree amplifier, scaled by the Pelgrom area law from a measured pair
coefficient to that amplifier's drawn devices. The bandgap's error budget
§2.2 computes σ = √(0.1637² + 0.0681²) = 0.1773 mV for its `bandgap_amp` at
the sizing it adopted: input pair 300 µm / 6 µm (1800 µm²) and mirror load
33 µm / 26.4 µm (871.2 µm², referred to the input through `gm3/gm1` =
0.2829). It then multiplies 3σ = 0.5319 mV by 16.13 V/V to obtain the
8.58 mV line. So 0.5319 mV is that budget's input and 8.58 mV its output.
Neither was obtained by dividing the ±24 mV window among contributors.

The last column therefore rests on the consumers' own statements, not on a
difference between the figures. The bandgap's answer declares its line the
allocation any amplifier in the slot must meet. The LDO's DR-0045 declares
its figures "not a ceiling allocated to any amplifier occupying the slot"
and sends a replacement to its ±36 mV window instead. DR-0007 §4 rule 1
takes `A_off` from the consumer's amplifier allocation, so the first is an
input to the rule and the second is not. Q4 therefore covers a replacement
amplifier. O7 concerns a possible change to that allocation (§2.4, §4.3).

### 2.2 Derivation

DR-0007 §4 rule 1: `Vos,max = A_off / G_off`.

| Quantity | Value | Units and kind | Source |
|---|---|---|---|
| `A_off` — the amplifier's allocation | 8.58 mV (3σ) | Volts **at VREF**; random; a 3σ line of the untrimmed budget (±2 % of 1.20 V = ±24 mV at VREF, 3σ), built by the consumer as 0.5319 mV × 16.13 V/V (§2.1) | `gf180-bandgap` answers Q4; error budget §2.2, §2.7b |
| `G_off` — transfer to the system node | 16.13 V/V (DC) | V at VREF per V of amplifier input offset: the DC series-offset sensitivity `dVref/dVos`, **mean** over 81 PVT corners (16.02–16.21); **historical DUT**. The mean is used because the consumer built `A_off` with it (below) | answers Q4; error budget §2.4 |
| `Vos,max = A_off / G_off` | 8.58 mV / 16.13 V/V = **0.5319 mV** | Volts **at the amplifier input**; random; 3σ — the same figure the consumer states input-referred. The quotient undoes the consumer's own multiplication | — |

**Candidate, pending ratification: input-referred random offset 3σ ≤
0.5319 mV (σ ≤ 0.1773 mV)**, for the untrimmed budget at the consumer's
stated conditions (2.97–3.63 V, −40…125 °C).

- **Statistic compared against it**: the basis
  [DR-0002](decision-records/0002-performance-target-bounds.md) ratified —
  `3σ, mismatch MC N≥300 + process corners` — taken per point, where
  random 3σ is 3 × the sample σ (n − 1) of the input-referred mismatch
  offset: the spread alone, which is the form the consumer's allocation
  takes.
- **Why the mean transfer, and what the corner transfer gives.** `A_off`
  and `G_off` are not independent here. The consumer's 8.58 mV line is its
  0.5319 mV figure multiplied by the 81-corner **mean** sensitivity, so
  dividing by the same mean returns exactly the input-referred figure the
  consumer states and declares binding. Dividing by the largest corner
  sensitivity instead gives 8.58 mV / 16.21 V/V = **0.5293 mV**, 0.5 %
  tighter: the bound that would hold the amplifier's contribution to
  8.58 mV at VREF at every one of the consumer's 81 corners. The consumer's
  budget does not apply that standard to its own amplifier, whose
  0.5319 mV maps to 8.62 mV at 16.21 V/V, 0.04 mV over the line the budget
  tabulates. It also states the slot's allocation input-referred. This
  draft therefore keeps the stated 0.5319 mV and does not mint a figure
  the consumer does not publish. The difference is in the tightening
  direction. If the consumer restates its line as a per-corner ceiling at
  VREF, the limit becomes `A_off` over the worst-corner transfer of the
  current core, which is unmeasured (O2, O7).
- **Combination rule** (DR-0007 §4 rule 1). The consumer's budget is itself
  a 3σ figure, so its random contributors — amplifier, core mirror, core
  cascode, resistor and PNP mismatch — combine **in RSS at a common 3σ**
  (8.58, 6.06, < 0.02, 3.92 and 2.06 mV at VREF). The deterministic
  +2.00 mV systematic reserve at VREF is added **linearly after** the RSS.
  The consumer's table in force (§2.7b) quotes 11.42 mV for the random RSS
  and 13.42 mV in total against the 24.0 mV untrimmed target; both are
  quoted, not re-derived. This block's random term is therefore combined in
  quadrature with the consumer's other lines, never added linearly.
- **Not the analogy DR-0002 rejected.** DR-0002 refused to translate the
  bandgap's system-level `1.20 V ±2 %` accuracy row into an input-referred
  target ("the units and the topology it is set against are both
  incompatible") and ratified only the statistical basis. The candidate is
  neither: it is the consumer's own amplifier-level, input-referred
  allocation, already in the units of this block's statistic.

### 2.3 Why nothing else is a candidate

- **One consumer-stated allocation exists and is used alone.** It is not
  averaged with any other figure and no looser figure is picked (DR-0007
  §4 rule 3). Section 2.4 compares the residual calculated from the budget
  table alone with the margin in the consumer's combined accuracy record.
- **The LDO stays unset** (rule 4). It allocates no ceiling, and its 2.33 mV
  and 0.61 mV describe its in-tree amplifier, so narrowing a claim to them
  would not create a requirement. §2.1 gives the basis for treating it
  differently from the bandgap's line.
- **The trimmed budget stays unset** (rule 4): the consumer does not budget
  it.
- **No measured value of this block enters §2.** A measured maximum plus a
  margin is not a derivation (DR-0007 §1), and no target here is set from
  measured performance.

### 2.4 Why the consumer's stated line, and not the budget's closing headroom

The bandgap's budget table in force (§2.7b) totals 11.42 mV of random RSS
and 13.42 mV with the systematic reserve, against the 24.0 mV untrimmed
target. Read on its own, that table leaves room. Hold the other four random
lines (6.06, < 0.02, 3.92 and 2.06 mV; RSS 7.51 mV) and the +2.00 mV
reserve fixed and give the amplifier everything that is left:
√((24.0 − 2.00)² − 7.51²) = 20.68 mV at VREF, and 20.68 mV / 16.13 V/V =
**1.282 mV** input-referred random 3σ. This is this draft's arithmetic on
the consumer's table, raised by the EE-key review of `cea22ef6`. The
consumer states no such figure, and it is **not the candidate**, for three
reasons.

1. **It is not an allocation.** DR-0007 §4 rule 1 takes `A_off` from the
   consumer's amplifier allocation, and DR-0007 §3.3 has the consumer post
   that allocation on its own tracker. The consumer posted 8.58 mV and
   declared it binding on the slot. The margin above 13.42 mV belongs to
   the consumer, and no consumer record assigns it to the amplifier. A
   requirement this block computes by awarding itself that margin would be
   this block making the consumer's allocation decision.
2. **The 24.0 mV row of §2.7b is not the consumer's closing constraint.**
   The consumer checks its ratified output row as a combined verdict (error
   budget §5c): the mismatch 3σ interval is placed on each of 81
   deterministic corners and must lie inside 1.176–1.224 V. The
   deterministic corner spread and the centring therefore share the window
   with mismatch. §5c records that spread as 20.43 mV of the 48 mV window.
   On the historical schematic, §5d reports 81/81 corners passing with a
   worst margin of **+2.194 mV**. After the core retune, §5f records a
   deterministic spread of 22.5 mV. The October 16 combined record for
   that retuned schematic reports **81/81 baseline corners passing**. The
   worst margin fell to **+1.356 mV** above the lower VREF limit at the
   same corner (`bjt_ff`, 125 °C, 3.63 V). Doubling the assumed resistor
   mismatch coefficient (`par_r`) in the sensitivity analysis gives
   **3/27 failing corners at 125 °C**. [Retuned core, combined accuracy and resistor sensitivity](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/sim/suite/combined/20261016-013300-999e5cf.md)

   The +1.356 mV is the simulated margin of the whole bandgap with its
   in-tree amplifier. Substituting 20.68 mV for the amplifier's 8.58 mV
   line in the budget table would raise its random RSS from 11.42 mV to
   22.0 mV. The 1.282 mV input-referred figure is that hypothetical
   allocation divided by the historical mean transfer.
   Assigning a different share to the amplifier requires a revised
   consumer allocation (O7).
3. **DR-0007 §4 does not let this draft take the looser of two readings.**
   Rule 3 forbids picking the looser limit, DR-0007 §1 bars a limit chosen
   from this block's measured performance, and rule 5 sends an unreachable
   limit to a consumer renegotiation instead of loosening it. A
   re-allocation toward the closing headroom is such a renegotiation. Only
   the consumer can grant it, on its tracker, and until it does the stated
   line stands.

**Sibling pattern for the derivation.**
[`sky130-opamp` DR-009](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-009-offset-target.md)
(status *proposed*) is the analogous row. It proposes the one
input-referred amplifier allocation its bandgap consumer states (σ ≤
0.275 mV, the tighter end of 0.275–0.369 mV) and keeps it against a
measured gap of 23–32×. This draft follows that pattern: the figure the
consumer states, kept. It departs in one respect, which is why O7 exists.
`sky130-opamp` records its consumer's allocation as derived from "what is
left after the fixed terms" of the consumer's output-accuracy row
([its `target-spec.md`](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/target-spec.md),
Consumers section): a closing-constraint residual, published by the
consumer. `gf180-bandgap` publishes its incumbent amplifier's line. In both
repositories the candidate is the figure the consumer states, not one the
amplifier block computes from the consumer's budget.
[`sg13g2-opamp`](https://github.com/2AMLogic/sg13g2-opamp/blob/7d2c3b80eb850c03be82f7c3de6fc68fe6d5877c/spec/target-spec.md)
took the other pattern. Its bandgap consumer states no amplifier-level
offset row
([its `consumers.md`](https://github.com/2AMLogic/sg13g2-opamp/blob/7d2c3b80eb850c03be82f7c3de6fc68fe6d5877c/spec/consumers.md)).
It ratified the systematic bound alone (+21.9 mV worst case, `[DR-2]`) and
carries its mismatch 3σ (26.4–27.4 mV) as measured and not yet ratified.
That pattern is not consumer-derived, and it needs the systematic offset
over PVT, which this block holds only as the mid-supply follower error of
the ICMR bench (O5). The finding note §3.3 makes the same comparison.

## 3. Measured comparison (evidence only; no verdict)

Both retained Stage 0 notes are cited: the
[Stage 0 offset note](../sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md)
(PR #525, merged 2026-12-18 as `01d307cf`) and the
[DR-0007 noise and offset finding note](../sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md)
(PR #547, merged in `87b47b5d`). All figures below are at build base
`87b47b5d`.

### 3.1 The like-for-like statistic

| Quantity | Value | Where |
|---|---|---|
| Worst random 3σ over the 45 points | **14.839 mV** (σ 4.946 mV, the grid's worst σ) at typical / 27 °C / 3.30 V / VCM 1.65 V, N = 300 | Stage 0 note §3, §5; finding note §2.1 |
| Candidate | 0.5319 mV input-referred random 3σ | §2.2 |
| **Ratio, random 3σ to random 3σ** | **27.9×** (14.839 / 0.5319 = 27.90) | — |
| Linear statistic, kept apart | `\|mean\|+3σ` = **15.458 mV** at the same point (mean −0.619 mV). It adds the point mean, which carries any systematic offset and a sampling error of σ/√300 | Stage 0 note §5 |
| Ratio on the linear statistic — not like-for-like | 29.1× | finding note §2.2 |
| Ratio against the two readings §2 sets aside — neither is a candidate | 28.0× against 0.5293 mV (worst-corner transfer, §2.2); 11.6× against 1.282 mV (budget-table arithmetic, §2.4) | — |

The two statistics answer different questions: random 3σ is the mismatch
spread alone, the form of the consumer's allocation; `|mean|+3σ` is the
source record's linear statistic. Neither ratio is a verdict — no limit is
ratified. Under every reading of §2 the measured statistic is more than
ten times the figure, so the choice between readings does not decide
whether the committed design reaches it (§3.4).

### 3.2 Coverage of that evidence, and what it does not demonstrate

- **Grid.** 5 MOS corners × −40 / 27 / 125 °C × 2.97 / 3.30 / 3.63 V = 45
  points; mismatch Monte Carlo N = 300 per point (13 500 units, all valid),
  base seed 45; unity-gain follower at DC, `Ibias` = 10 µA; **VCM = VDD/2**
  at every point (1.485, 1.65, 1.815 V); **typical passives**
  (`res_typical` + `mimcap_typical`; the deck carries no resistor or MIM
  mismatch).
- **No tail-yield demonstration.** 3σ at N = 300 is a statistic. A
  single-point σ carries a relative standard error of about 4.1 %, the worst
  of 45 noisy estimates is biased high, and N = 300 cannot check the tails.
- **Mismatch-off follower error at VCM = VDD/2 (O5).** The matched-device
  ICMR bench retains the DC servo follower's output across the grid. Select
  `2 * vcm_v == vdd_v` in the [tracked samples](../sim/input-common-mode/corners/20261010-164310-0127eb7/samples.csv)
  identified by the [ICMR record](../sim/input-common-mode/records/20261102-223808-79ec73a.md#stored-evidence).
  All 45 distinct PVT points pass the ICMR criteria. Their signed tracking
  error, `1000 * (vout_v - vcm_v)`, ranges from **−0.035 to +0.015 mV**
  at the CSV's 1 µV output resolution. This observable includes finite
  follower gain (Stage 0 offset note §6).
- **Nominal cross-check.** At typical / 27 °C / 3.30 V the ICMR output is
  1.649986 V for a 1.650 V input, giving **−0.014 mV**. The dedicated
  offset bench directly measures `v(vout) - v(vinp)` on a wired follower
  at 10 µA. Its single deterministic switch-off control gives **−0.003 mV**.
  The displayed values differ by 11 µV, more than one ICMR output digit.
  The same offset bench's 40 switch-off Monte Carlo units all give
  −0.014 mV at displayed precision. The records do not isolate the cause
  of the deterministic control's difference. Keep both readings with their
  methods when reporting systematic offset. [Offset controls](../sim/offset-mc/records/20261102-180605-ce516ce.md#controls)
- **Pin currency.** The grid record predates the current harness pin; the
  re-mint at the current pin, record `20261102-180605-ce516ce`, reports a
  byte-identical sample file (Stage 0 note §1).

### 3.3 At the consumer operating points: unknown

The grid holds VCM at VDD/2. Neither consumer operates there, so compliance
at either consumer's operating point is unknown.

- **LDO, VCM = 1.20 V (Q2).** The operating point is **valid with mismatch
  off**: in the retained ICMR sweep
  ([record `20261102-223808-79ec73a`](../sim/input-common-mode/records/20261102-223808-79ec73a.md),
  matched devices, passives typical) the explicit 1.20 V sample passes at
  all 45 PVT points, 15 mV above the common lower edge of 1.185 V, with a
  smallest device margin of +11.1 mV (XM5, ss / −40 °C / 2.97 V). **Offset
  with mismatch on at 1.20 V is unmeasured** (O3), and that margin is of the
  same order as this block's mismatch σ (4.286–4.946 mV).
- **Bandgap, VCM ≈ 0.7047 V (Q6).** The figure is the consumer's nominal
  point only, on its earlier core (historical DUT), and unreported over
  −40…125 °C and 2.97–3.63 V. It **falls below every passing interval** of
  the same retained ICMR sweep: the lowest passing sample is 0.925 V
  (ff / 125 °C / 2.97 V), and the lowest low endpoints of the other corners
  are typical 1.055 V, ss 1.185 V, fs 0.965 V and sf 1.145 V. This block has
  no valid operating point there as drawn. **The current-core VCM and the
  transfer need the consumer's confirmation** (O2, O4).
- **Scale at the system node, conditional twice over.** Through the
  historical-DUT gain, 14.839 mV × 16.13 V/V = 239 mV at VREF (249 mV from
  `|mean|+3σ`) against the ±24 mV untrimmed window: 10.0× and 10.4×. Both
  rest on a gain measured on the consumer's earlier core and on a VCM that
  is not the consumer's. They are not a verdict.

### 3.4 Reachability and routing (DR-0007 §4 rule 5)

DR-0007 §4 rule 5: if a derived limit is not reachable by the committed
design, the record says so and routes it to a superseding sizing record or
a consumer renegotiation. It does not loosen the limit.

- **Reachability, as far as the evidence goes.** The committed design does
  not reach the candidate: 27.9× on the like-for-like statistic at the
  grid's conditions (§3.1), with compliance at the consumer operating
  points unknown (§3.3). Whether a resize of this topology could reach it
  is **not established**. No closure study exists for this block (finding
  note §3.1 (d)).
- **Scale of the gap, by arithmetic only.** Mismatch σ follows the Pelgrom
  area law, σ ∝ 1/√(W·L), which the consumer's error budget §2.2 reads from
  this PDK's own `nfet_03v3` / `pfet_03v3` model source. At unchanged `gm`
  ratios a 27.9× reduction in σ is 27.9² ≈ 780× the matched gate area. The
  amplifier whose line the candidate is draws a 1800 µm² input pair and an
  871.2 µm² mirror load. This block draws 3.6 µm² and 6 µm²
  ([`design/opamp_sizing.md`](../design/opamp_sizing.md) §5), 500× and 145×
  less. This is scaling, not a measurement of this block, and it does not
  say what such area would cost the other rows of `spec/target-spec.md`.
- **Sibling precedent.** `sky130-opamp` paired DR-009 with a measured
  closure study,
  [DR-011](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-011-offset-closure-sizing-feasibility.md)
  (status *proposed*). It found that matched-group sizing alone needs ≈
  280–580× the canonical matched gate area and that its ratified
  phase-margin row already fails at the first mirror enlargement. It
  recorded the gap as a technique gap and routed it to a separately scoped
  study of trim, chopping, auto-zeroing or a consumer-side correction.
  That is a measurement on another PDK, supply and sizing. It sets the
  pattern — keep the limit, measure the lever, route — not a number for
  this block.
- **The direction rule 5 requires.** The limit stays where §2 puts it and
  the gap is routed away from it. The measured figure is never the reason
  to move the limit. Rule 5 names two destinations, and the numbered record
  must say which it takes:
  1. *A superseding sizing record in this repository.* At the scale above
     it cannot open as a plain resize proposal. It starts with the closure
     study this block lacks — whether enlarging the matched groups can
     close 27.9× with the ratified rows held — and becomes a technique
     record if sizing cannot (finding note §3.1 (c)). Any simulation it
     needs is a separate approval.
  2. *A consumer renegotiation on the `gf180-bandgap` tracker.* Ask the
     consumer whether it would authorize a revised slot allocation (O7).
     Both routes still need the transfer on the current core (O2) and a
     common mode at which this block can operate (O4).

  This draft chooses neither (§5, §6). The first is unevidenced here and
  the second is unanswered, so the numbered record cannot report the limit
  as reachable. It reports the row as derived, kept and unmet at the grid's
  conditions, as DR-009 does.

## 4. DR-0007 §7 readiness checklist (2026-12-19, at `87b47b5d`)

[DR-0007 §7](decision-records/0007-noise-offset-requirement-basis.md): the
numeric record may be opened when Q1–Q6 are answered or recorded as "not
budgeted" on the consumer trackers, Stage 0 output is committed, and the
operator has approved any Stage 1/2 execution. Consumer answers are the
pinned records the finding note §8 cites; they were re-checked for
superseding answers on 2026-12-19 (§4.2).

### 4.1 Conditions

| # | §7 condition | Answer or retained evidence | Status | Owner | Evidence or disposition needed to clear |
|---|---|---|---|---|---|
| Q1 | `gf180-ldo`: is the ±2 % window inclusive of VREF error; what share is allocated to error-amp input offset | Answered. 1.8 V ±2 % = ±36 mV (3σ) over line, load and temperature, **regulator-only** (VREF error excluded). **No separate amplifier offset ceiling is allocated** — a report of absence, not an allocation. DR-0045 Q1 at `7d037302f2d2` (issue #790 closed; PR #794 merged 2026-11-23) | Answered — no ceiling | `gf180-ldo` | Nothing owed for §7. A ceiling, if ever, is a superseding record: mV or % of VOUT with conditions (O1) |
| Q2 | `gf180-ldo`: divider ratio and amplifier-input VCM at the tap | Answered. 1/β = 1.5 (installed 300 kΩ / 600 kΩ); amplifier-input VCM = VREF = 1.20 V. DR-0045 Q2 | Answered | `gf180-ldo` | None |
| Q3 | `gf180-ldo`: output-noise allowance, band/weighting, amplifier share | Answered **not budgeted**: the output-noise row is explicitly waived (DR-0004 amendment A11, README note 7); no number on the conditional 10 Hz–100 kHz stretch entry. DR-0045 Q3 | Answered — not budgeted | `gf180-ldo` | None; a consumer ask would reopen it |
| Q4 | `gf180-bandgap`: share of the ±2 % / ±0.5 % budget for the amplifier's input offset; offset-to-VREF gain | Answered for the **untrimmed** budget only: 0.5319 mV input-referred random 3σ (σ 0.1773 mV) = 8.58 mV (3σ) at VREF through 16.13 V/V (DC); both historical DUT. Trimmed budget not budgeted. Answers file Q4 and error budget §2.2, §2.4, §2.7b at `0cb910b138bf` (issue #528 closed; PR #534 merged 2026-11-22) | Answered — untrimmed only, historical DUT | `gf180-bandgap` | Nothing owed for §7. Its open caveats are carried as O2, O4 and O7 (§4.3) |
| Q5 | `gf180-bandgap`: 0.1–10 Hz output-noise threshold, amplifier share, noise gain from amplifier input to VREF | **Band known**: 0.1–10 Hz integrated µVrms at VREF. **Threshold not budgeted — TBD, awaiting operator ruling A6**; the tracker's candidate (≈ 45 µVrms) is labelled unratified. **Amplifier power share not stated. Frequency-dependent transfer not stated** — the only committed input-to-VREF transfer is the DC 16.13 V/V. Answers file Q5; `spec/tbd-row-evidence.md` Row 2 (A6) and the README output-noise row, both still "threshold TBD" at main head `60e8e33e6764` | **Open — pending A6. Noise remains pending** | `gf180-bandgap` (N1: its operator) | The A6 ruling in µVrms over 0.1–10 Hz at VREF (N1); the amplifier's power share (N2); the input-to-VREF noise gain over the band, or a flat V/V with its band of validity (N3). Until then no noise candidate exists |
| Q6 | `gf180-bandgap`: amplifier-input VCM at its operating point | Answered at the **nominal point only**: `sns1` 0.704787 V, `sns2` 0.704621 V (mean 0.704704 V) at tt / 27 °C / 3.30 V, historical DUT; unreported over −40…125 °C, 2.97–3.63 V and every other corner. Answers file Q6 | Answered — nominal point only | `gf180-bandgap`; this block for the operating point | `sns1`/`sns2` per PVT point (O2); a common mode inside this block's measured ICMR, or a changed slot requirement (O4) |
| S0 | Stage 0 output committed | **Committed.** Offset: the Stage 0 note and tables (PR #525, `01d307cf`). Noise: the 0.1–10 Hz table of the finding note, 25.179–32.279 µVrms input-referred over the 45 points (PR #547, `87b47b5d`). Stage 0 is discharged for the bands stated so far: noise re-integrated over the one band a consumer states (Q3 waived; Q5 band 0.1–10 Hz), offset re-derived, integrity checked | Committed | This block | None; a newly consumer-requested band would reopen the noise bullet |
| S1/2 | Operator approval of any Stage 1/2 execution | **None exists.** DR-0007 §5: Stage 1 and 2 run only after a separate operator approval citing DR-0007's PR, the consumer answers Q1–Q6 and the pre-submit estimate. No Stage 1/2 run has been requested or made | **Not approved** | Operator | Not requested by this draft. Needed only if the numbered record is to rely on such a run: a separate approval citing DR-0007's PR, the Q1–Q6 answers and a pre-submit estimate (§4.4) |

### 4.2 Superseding-answer check (2026-12-19)

No superseding answer exists; the pinned answers are current.

- `gf180-bandgap` main head `60e8e33e6764` (2026-12-18): the answers file
  (blob `d5e239f5…`) and `design/bandgap_error_budget.md` (blob
  `c3e107ad…`) are identical to the pinned `0cb910b138bf` versions (last
  touched 2026-11-22); `reuse.lock.json` still lists this sibling at
  `evaluate`; the decision-record index runs to 0008 and none concerns A6;
  `spec/tbd-row-evidence.md` Row 2 and the README output-noise row still
  read "threshold TBD".
- `gf180-ldo` main head `eaac75fe12b2` (2026-12-16): DR-0045 (blob
  `2956991e…`) and `design/error_amp.md` (blob `0cc3d265…`) are identical
  to the pinned `7d037302f2d2` versions; DR-0045 has a single commit; the
  decision-record index runs to DR-0045 and no later record allocates an
  amplifier offset ceiling or a noise allowance; `reuse.lock.json` still
  lists this sibling at `kept`.
- Re-checked on 2026-12-21 for the revision, which reads further sections
  of the same pinned files: at `gf180-bandgap` main head `66b367a48da6` the
  answers file and the error budget are still blobs `d5e239f5…` and
  `c3e107ad…`, and `reuse.lock.json` still lists this sibling at
  `evaluate`; at `gf180-ldo` main head `39895a9591e8` DR-0045 is still
  blob `2956991e…`.

### 4.3 Unresolved inputs carried forward

The register of the finding note §5, restricted to the offset and noise
inputs that bear on this row, plus O7, which this draft adds. The finding
note's own O6 (tails beyond 3σ) is stated in §3.2 and not repeated. Every
row is open.

| # | Input | Bears on | Owner | State at `87b47b5d` | Needed to clear |
|---|---|---|---|---|---|
| O1 | Amplifier offset ceiling for the LDO slot | Any LDO-derived offset limit | `gf180-ldo` | None allocated (Q1) | mV or % of VOUT with conditions, by a superseding record |
| O2 | Offset-to-VREF gain on the **current core**; amplifier VCM over the range | Validity of `G_off` beyond the historical DUT; the measured comparison at the bandgap VCM | `gf180-bandgap` | 16.13 V/V and ≈ 0.7047 V are historical DUT, the VCM nominal only | V/V; `sns1`/`sns2` per PVT point |
| O3 | Offset at VCM = 1.20 V with mismatch on | Measured compliance at the LDO VCM | This block | Unmeasured; a DR-0007 §5 Stage 1 item that needs execution approval | σ ratios against the VDD/2 grid (§4.4) |
| O4 | A valid operating point near VCM = 0.70 V | Any measurement at the bandgap VCM | This block (none as drawn) and `gf180-bandgap` (its common-mode choice) | ≈ 0.7047 V is below every passing interval | A common mode inside the measured ICMR, or a changed slot requirement |
| O5 | Systematic (mismatch-off) offset over the 45 points | Comparison with the LDO's 0.61 mV systematic worst corner | This block | ICMR follower error is available at every mid-supply point. The dedicated offset bench has a deterministic control only at nominal (§3.2). | Cite the retained range for mid-supply follower error. A claim specific to the dedicated bench still needs a disposition of the nominal discrepancy. |
| O7 | Would the consumer authorize a different allocation or set a per-corner VREF ceiling? | Consumer renegotiation (§3.4) and transfer choice (§2.2) | `gf180-bandgap` | Q4 sets the present requirement for every amplifier in the untrimmed slot, including a replacement, at 0.5319 mV input-referred random 3σ. The 8.58 mV VREF line uses the historical mean of 16.13 V/V. | If renegotiation is pursued, record the consumer's decision on its tracker. For a per-corner VREF ceiling, specify the mV limit, applicable corners and worst-corner DC transfer on the retuned core (O2). |
| N1 | 0.1–10 Hz VREF noise threshold (ruling A6) | Noise row | `gf180-bandgap` operator | TBD | µVrms, 0.1–10 Hz at VREF |
| N2 | Amplifier share α of that budget | Noise row | `gf180-bandgap` | Not stated | Fraction of the power budget |
| N3 | Amplifier-input-to-VREF noise gain over 0.1–10 Hz | Noise row | `gf180-bandgap` | Not stated; only the DC 16.13 V/V is committed | `\|H(f)\|`, or a flat V/V with its band of validity |

Noise stays pending on N1–N3: the band is known and this block's integral
over it is committed (§4.1, S0), but without a threshold, a share and a
transfer no amplifier noise limit can be derived (DR-0007 §4 rules 2 and 4).

### 4.4 Validation: prerequisites, DR-0007 §5 limits, and what separate approval would need

**Prerequisites.**

- **A valid operating point before sampling.** At VCM = 1.20 V the
  mismatch-off margin (+11.1 mV) is of the same order as the mismatch σ, so
  the invalid-unit rate of a mismatch-on run is unknown and the stop rule
  below is read before any result. At ≈ 0.70 V there is no operating point
  to sample (O4): that is a design or consumer-side prerequisite, not a
  simulation.
- **Executor** (DR-0007 §5): `klt sim` with `KLT_SIM_BACKEND=batch` on a
  dispatch worker; no hand-launched `ngspice` grid; a failed batch submit is
  reported, not retried locally.

**DR-0007 §5 limits on any approved run.** Retries: at most
`--batch-submit-retries 10`, and no more than two full re-submits of the
same request. Stop and report if any point has more than 1 % invalid units,
if an integrity check fails, if wall time exceeds 2× the stated estimate, or
if the fleet refuses the runner-version gate without the documented `warn`
path. Every failed or invalid unit is kept and counted. Out of scope (§5
Stage 3): passive spread, global process beyond the five corners, VCM axes
beyond those named by Q2/Q6, and the historical 13 500-unit-per-VCM matrix.

**Further validation.** Each new run would need its own approval.

| Item | Question | Scope | Pre-submit estimate required |
|---|---|---|---|
| Stage 1 (O3) | Does offset at VCM = 1.20 V with mismatch on differ from the VDD/2 grid? | DR-0007 §5 as written: 45 points × one added VCM × N = 100 first pass = 4 500 units, base seed 45 (paired with the grid); escalate to N = 300 only on points whose σ differs from the matching VDD/2 σ by more than the N = 100 sampling error (≈ 7 %); mismatch-off and M1 width-imbalance controls; decided on σ ratios, not on a PASS/FAIL against any limit | Wall time and Spot cost of the 4 500-unit request, and of the escalation, are unknown until a pre-submit estimate is produced. The only figure on record is DR-0007 §5's linear scaling of the sharded 13 500-unit wall time: ≈ 1 600 s (± 50 %), an estimate, not a measurement. Spot cost is a named unknown |
| Systematic offset (O5) | Does the dedicated bench reproduce the ICMR follower error at the off-nominal points? | Use the retained 45-point range for mid-supply tracking error. If the numbered record needs the dedicated measurement, first reconcile the nominal controls and identify which off-nominal points need a matched comparison. | Zero new units for the retained range. Any dedicated comparison needs a separate scope, estimate and operator approval. |
| Stage 2 (noise) | Would a consumer noise band need new runs? | None for 0.1–10 Hz, which lies inside the retained 0.1 Hz–10 MHz sweep and is already integrated. A band below 0.1 Hz, or a corner not on the grid, would need one `klt sim` `.noise` request on the 45-point grid | None while N1–N3 are open |

The operator's approval of any of these must cite DR-0007's PR, the Q1–Q6
answers and that pre-submit estimate (DR-0007 §5). This draft is not that
approval.

### 4.5 Does §7 permit opening a numbered record?

Not unconditionally, and not for the noise row.

| §7 condition | State at `87b47b5d` |
|---|---|
| Q1–Q6 answered or recorded as "not budgeted" | Met for Q1, Q2 and Q4 (untrimmed budget); Q3 and the trimmed budget of Q4 are recorded as not budgeted; Q6 is answered at the nominal point only. **Not met for Q5**: its threshold is "not budgeted — TBD, awaiting operator ruling (A6)", a pending state rather than the final disposition the clause admits |
| Stage 0 output committed | Met |
| Operator approval of any Stage 1/2 execution | No approval exists and no Stage 1/2 run has been made. Whether that blocks depends on the record: the candidate of §2 relies on no such run, so a record reporting compliance at the consumer VCMs as unknown needs none; a record relying on such a run needs the approval first |

**Blocking conditions, as this draft reads them:**

- **B1 — Q5 / A6 (noise).** The 0.1–10 Hz threshold awaits operator ruling
  A6 in `gf180-bandgap`; with it the amplifier's power share (N2) and the
  frequency-dependent transfer (N3) are unresolved. Noise stays pending and
  no noise candidate exists.
- **B2 — scope of the opening.** §7 names Q1–Q6 as one set. Opening the
  numbered record for the offset row alone, with noise carried as pending,
  needs the operator's disposition that B1 does not hold the offset row
  back. This draft reads "not budgeted — TBD" as pending, not as the "not
  budgeted" the clause admits, because the consumer pairs it with "awaiting
  operator ruling"; on the looser reading the condition would be met and B1
  would reduce to a disclosure in the record. The 2026-12-19 selection
  gives the preparation direction only; this draft does not choose.
- **B3 — measured compliance at the consumer operating points.** Unknown on
  three counts: O3 (offset at 1.20 V with mismatch on is unmeasured), O4
  (no valid operating point at ≈ 0.70 V) and O2 (gain and VCM are
  historical DUT, the VCM nominal only). None touches the derivation in §2.
  They decide whether the record states compliance as unknown or waits for
  the validation of §4.4 — the operator's call.
- **B4 — no Stage 1/2 execution is approved.** Any run the record is to
  rely on needs the separate approval with its pre-submit estimate.
- **B5 — ratification.** The numbered record needs both non-author spec
  reviews and the operator's approval of its carrying PR (§5).

An unresolved condition is an acceptable result for this draft: its
completion point is review acceptance, and #62 stays open for the numbered
record.

## 5. Pending ratification: what the numbered record must carry

Not requested by this draft. When §7 is satisfied, the numbered record
must (DR-0007 §7 and the parent acceptance criteria remaining on #62):

1. cite the Q1–Q6 answers, the committed Stage 0 output and any Stage 1/2
   approval;
2. apply DR-0007 §4 mechanically to the allocation as the consumer then
   states it. Today that is the §2 derivation. It is carried with its
   premise (§2.1, §2.4) and its transfer choice (§2.2) stated, and it is
   re-run if the consumer changes the allocation (O7) or re-takes the
   transfer (O2);
3. keep derivation, ratification and measured verdict as separate sections;
4. keep values `[TBD]` until ratified, then apply the approved target-spec,
   consumer-evidence and report-pin updates through its own PR, with links
   to the retained evidence: the offset row's Target and Status cells, the
   non-normative Consumers section, and — only if the selected record
   changes — `sim/report/selection.json`, the regenerated report and
   `manifests/gf180-opamp.json`;
5. disclose the measured gap of §3 as measured, not met, and leave the
   limit where the derivation puts it: an unreachable limit is routed, not
   loosened (DR-0007 §4 rule 5). State reachability and name the route as
   §3.4 sets out, citing the sibling precedent;
6. state what the limit is made of and where it holds: random 3σ only,
   with the systematic reserve and drift reported separately, and the VCM
   range it applies over, or the bandgap slot recorded as unsupported as
   drawn (§3.3; market-key review of `cea22ef6`, F2 and F4);
7. obtain both independent, non-author spec reviews on that record's PR.
   The [EE key](../ratification/ee-key/SKILL.md) assesses technical soundness
   and the [market key](../ratification/market-key/SKILL.md) assesses
   competitiveness. The PR also goes through Judge review and Champion/operator
   merge. The operator's approval of the PR carrying the derived limit
   ratifies it under [DR-0007 §1](decision-records/0007-noise-offset-requirement-basis.md).

Decisions reserved for the operator, none made here: whether to adopt the
stated bandgap allocation as this block's limit or pursue a revised
consumer allocation through O7 (§2.4); the A6 disposition (B1,
B2); whether measured compliance at the consumer VCMs must precede
ratification or is recorded as unknown (B3); the rule-5 route (§3.4); and
the row's disposition pattern — the finding note §3.1 lists the options
and chooses none.

## 6. What this draft does not do

- It proposes no ratified number and changes no row; both the noise and the
  offset row of `spec/target-spec.md` stay `[TBD]`.
- It does not choose the consumer allocations, the ratification pattern,
  the rule-5 route or any offset-reduction technique.
- It does not run or authorize any simulation, fleet submission, spend or
  circuit change, and it is not a Stage 1/2 approval.
- It does not alter historical records, evidence, targets, load conditions
  (CL = 2 pF), PVT scope or the classic-row definitions.
- It leaves #62 open: the numbered record and its ratification are still
  owed.

## 7. Sources

This repository, at `87b47b5d`:

- [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §§1,
  3.3, 4, 5, 7; [DR-0002](decision-records/0002-performance-target-bounds.md)
  §(a) and its rejected analogy; [DR-0003](decision-records/0003-target-spec-ratification.md)
  residual (e2); [DR-0005](decision-records/0005-input-common-mode-range-row.md);
  [`target-spec.md`](target-spec.md) §2 and its Consumers section.
- Stage 0 offset note `sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md`
  with `stage0_offset_per_point.csv` and `stage0_offset_pooled.csv`;
  grid record `sim/offset-mc/records/20261010-185141-e4be1ac.md`; re-mint
  at the current pin `sim/offset-mc/records/20261102-180605-ce516ce.md`.
- DR-0007 finding note `sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md`
  (§1.2 noise integral, §2 offset statistics, transfer and operating point,
  §3.1 options, §5 unresolved inputs, §8 pins) and its CSV.
- ICMR record `sim/input-common-mode/records/20261102-223808-79ec73a.md`
  (retained follower-biased sweep, matched devices).
- [`design/opamp_sizing.md`](../design/opamp_sizing.md) §5 (drawn input
  pair and mirror load).

Consumers, read-only at the pins the finding note §8 cites:

- `gf180-bandgap` [amplifier allocation answers, Q4–Q6](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/amplifier-allocation-answers.md)
  and [its error budget](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/bandgap_error_budget.md)
  §2.2–2.4, §2.7b, §5c, §5d, §5f, at `0cb910b138bf` (issue #528, PR #534);
  for A6,
  [`spec/tbd-row-evidence.md`](https://github.com/2AMLogic/gf180-bandgap/blob/60e8e33e6764835bda8cbe4022f6527df834300a/spec/tbd-row-evidence.md)
  Row 2 and the [README](https://github.com/2AMLogic/gf180-bandgap/blob/60e8e33e6764835bda8cbe4022f6527df834300a/README.md)
  output-noise row at main head `60e8e33e6764`.
- `gf180-ldo` [DR-0045, Q1–Q3](https://github.com/2AMLogic/gf180-ldo/blob/7d037302f2d2e07d2890b6741b46275a0af899e1/spec/decision-records/DR-0045-error-amp-slot-offset-divider-noise-answers.md)
  and [`design/error_amp.md`](https://github.com/2AMLogic/gf180-ldo/blob/7d037302f2d2e07d2890b6741b46275a0af899e1/design/error_amp.md)
  §3, at `7d037302f2d2` (issue #790, PR #794).

Sibling amplifier blocks, read-only, for the precedent of §2.4 and §3.4:

- `sky130-opamp` at `0ae91577ef65`:
  [DR-009](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-009-offset-target.md),
  [DR-011](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-011-offset-closure-sizing-feasibility.md)
  and the offset rows of
  [`spec/target-spec.md`](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/target-spec.md)
  §2 and its Consumers section. Both records are status *proposed*.
- `sg13g2-opamp` at `7d2c3b80eb85`: the offset row of
  [`spec/target-spec.md`](https://github.com/2AMLogic/sg13g2-opamp/blob/7d2c3b80eb850c03be82f7c3de6fc68fe6d5877c/spec/target-spec.md)
  §2 and the Offset rows of
  [`spec/consumers.md`](https://github.com/2AMLogic/sg13g2-opamp/blob/7d2c3b80eb850c03be82f7c3de6fc68fe6d5877c/spec/consumers.md).
