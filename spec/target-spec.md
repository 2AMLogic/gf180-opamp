# Target specification — gf180-opamp

- **Status**: **RATIFIED (partial)** — per the ratification-via-PR policy
  ([2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357)), the
  ratification act is the operator's approval of the PR that carries
  [`spec/decision-records/0003-target-spec-ratification.md`](decision-records/0003-target-spec-ratification.md)
  (issue #24; reviewed through this repo's two-key pipeline — Judge review
  plus Champion/operator merge). That record disposes **every row of this
  table individually**: each row below is **ratified as a target** (a
  design-to bound — **never "met"** by the ratification act itself, which
  cited no circuit-level PVT evidence; the ratification-time snapshot is
  [0003](decision-records/0003-target-spec-ratification.md)'s Context,
  unchanged) or **explicitly open** in [0003](decision-records/0003-target-spec-ratification.md)'s
  residual register. [DR-1] and [DR-2] are carried into force with the
  same act. The **sole remaining `[P]`** value is §1's deliberately
  un-opened 5 V stretch row (opening requires its own decision record per
  `CLAUDE.md`).
- **Date**: 2026-09-05 (bootstrap); **2026-09-21 (ratified (partial), via
  [0003](decision-records/0003-target-spec-ratification.md))**
- **Assembled by**: Loom Builder agent, issue #2 (bootstrap/scaffolding pass);
  Loom Builder agent, issue #24 (ratification pass)
- **Scope**: 3.3 V primary variant only. The 5 V device-flavor stretch row is
  named but explicitly not opened here — per `CLAUDE.md`, opening it requires
  its own `spec/` decision record, never a silent addition alongside this
  table. This ratification ratifies that *closure*; the row stays
  named-not-opened.

This file is the block's single consolidated target-spec table, following the
row set `CLAUDE.md` already names: *"gain, GBW/PM into stated CL, slew,
noise, offset with statistical basis, CMRR/PSRR, swing, power) at PVT
corners."* Before this file existed, that row set lived only as prose in
`CLAUDE.md` and `README.md`. At the 2026-09-06 bootstrap pass no circuit
design, schematic capture, or simulation existed in this repo and every
numeric target was either an engineering placeholder proposal `[P]` or
explicitly `[TBD]`. Since then the gm/ID device study (issue #10 / PR #11),
the sizing pass and schematic (issue #17 / PR #21,
[`design/opamp_sizing.md`](../design/opamp_sizing.md)), and the
[0003](decision-records/0003-target-spec-ratification.md) ratification
record have landed — every value below is now either **ratified as a
target** `[DR-n]` or **explicitly open** `[TBD]` with its reason named
in-row and in [0003](decision-records/0003-target-spec-ratification.md)'s
residual register. Three things are kept distinct throughout: *target
ratification* (this table's dispositions), *measurement availability*
(committed records under `sim/`) and *measured compliance* (a verdict
against a ratified bound). Schematic-level, passives-at-typical PVT
measurements now exist for gain, GBW, phase margin, noise, CMRR and PSRR
(45-point grid), and for offset mismatch (the same 45-point grid, N = 300
per point); they are cited per row in §2 and are not repeated here.

## How to read this table

**Value tags** — every non-definitional value carries one, following
[`gf180-temp-por/spec/target-spec.md`](https://github.com/2AMLogic/gf180-temp-por/blob/main/spec/target-spec.md)'s
convention, so a future reviewer can tell a carried decision from a new
proposal at a glance:

| Tag | Meaning |
|---|---|
| **[DR-n]** | Carried unchanged from decision record `n`, **and ratified** — carried into force by [0003](decision-records/0003-target-spec-ratification.md), the ratification act for this whole table. `[DR-1]` = [`spec/decision-records/0001-topology-and-cl.md`](decision-records/0001-topology-and-cl.md). `[DR-2]` = [`spec/decision-records/0002-performance-target-bounds.md`](decision-records/0002-performance-target-bounds.md). `[DR-3]` = [`spec/decision-records/0003-target-spec-ratification.md`](decision-records/0003-target-spec-ratification.md) (the ratification record itself). **Exceptions:** `[DR-5]` = [`spec/decision-records/0005-input-common-mode-range-row.md`](decision-records/0005-input-common-mode-range-row.md), `[DR-6]` = [`spec/decision-records/0006-cmrr-psrr-bounds.md`](decision-records/0006-cmrr-psrr-bounds.md) and `[DR-12]` = [`spec/decision-records/0012-offset-limit.md`](decision-records/0012-offset-limit.md) tag rows added as proposals after DR-3. Each is ratified only by the operator's approval of the PR that carries it (2am#357). `[DR-12]` has that approval ([operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944) of PR #602) and its row says **ratified**; `[DR-5]` and `[DR-6]` are still **proposed**, and every use of those tags says so in-row. |
| **[P]** | **Proposed, not ratified** — an engineering placeholder. Post-ratification the **only** `[P]` value left is §1's deliberately un-opened 5 V stretch row: its non-opening is structural (`CLAUDE.md` requires its own decision record to open), so it stays `[P]` rather than being ratified or removed — the same shape the `sg13g2-opamp` twin's post-ratification table uses for its own HV row. |
| **[TBD]** | Deliberately unset and **explicitly open** — [0003](decision-records/0003-target-spec-ratification.md)'s residual register names the exact missing evidence per row (never a silent open). Filled in by a decision record once the open bound can be argued from evidence — for noise the measurements now exist (§2) and only the ratified bound/band is missing; CMRR and PSRR are no longer `[TBD]`: they carry bounds proposed by `[DR-6]`, not ratified before the operator's approval of its PR; the offset row is no longer `[TBD]` either: it carries a bound from `[DR-12]`, ratified by the operator's approval of its PR and measured **not met**; for area, the layout now exists (§2) and only the ratified bound is missing. The `[TBD]` rows are tracked under the gap-to-T1 tracker, [#7](https://github.com/2AMLogic/gf180-opamp/issues/7) rather than one issue per row — no per-row characterization issue has been filed yet. The noise, offset and Area rows are all declared gaps of its item 5, "Full corner verification vs a ratified spec": noise and Area for want of a ratified bound, offset because no `klt sim` envelope grades its ratified limit (which the committed evidence does not meet). Offset is also a statistical (3σ) row, so item 6, "Statistical claims carry Monte Carlo evidence", applies to it too: that needs Monte Carlo evidence against the ratified bound, and item 6 is currently `unmet` (`no_evidence`). Area is not a PVT corner quantity (it is measured from the core layout), so its outstanding work is the ratified area bound, not a corner run. |

**Status** column values in use: `Ratified [DR-3] as target — not met` (the
row's bound is a ratified design-to target and no committed bench has
measured it, so it is not met; **nothing is ratified as met**; no row
currently carries this value);
`Ratified [DR-3] as target — measured: PASS/FAIL …` (a committed record
judged the bound, cited in-row); `Open [DR-3] — <reason>` (a `[TBD]` row
held open by the residual register's named missing evidence, with any
measurement that already exists cited in-row but issuing no verdict). The pre-ratification vocabulary (`not started`)
described the same rows before the [0003](decision-records/0003-target-spec-ratification.md)
pass.

**Binding corner** — the corner at which a row's hard edge is expected to
bind, reasoned from the topology's *generic* behavior (a two-stage
Miller-compensated op-amp) at ratification time, before the schematic was
simulated. This is a **prediction**, not a measurement — CLAUDE.md's "no
claim without a testbench" applies to any *pass/fail* verdict on these rows.
A `sim/` record's full PVT grid supersedes the prediction where one exists:
the gain, GBW and phase-margin records name measured worst corners in the
Status column (which differ from the predictions for GBW and phase margin),
and the other rows' predictions stand until measured.

## 1. Global operating conditions

| Parameter | Value | Notes |
|---|---|---|
| Supply voltage, VDD | **3.3 V ±10% → 2.97–3.63 V** [DR-3] | Primary variant. Matches `gf180-bandgap`'s and `gf180-ldo`'s ratified 3.3 V primary rows — the fleet-wide convention for this PDK's wave-1 target, per `CLAUDE.md`. Ratified as a condition of operation by [DR-3](decision-records/0003-target-spec-ratification.md) §(a): the charter-level rail and the rail every committed gf180mcu device argument in this repo is stated at. |
| Supply voltage, VDD (stretch) | **5 V — not opened** [P] | GF180MCU's 5 V-tolerant device flavors are surveyed but not characterized (`README.md`). Per `CLAUDE.md`, opening this row requires its own decision record; it is named here only so a future DR has a place to point at, not to imply the row is in scope. Never mixed with 3.3 V-flavor devices in one variant. The [0003](decision-records/0003-target-spec-ratification.md) ratification explicitly ratifies this *closure* (§(a), residual note) — the sole `[P]` value left in this table. |
| Operating temperature | **−40…+125 °C** [DR-3] | Fleet-wide convention for a commercial-grade PDK part (`gf180-bandgap`, `gf180-temp-por`), and — the evidence that makes it binding rather than analogy — the committed gm/ID study actually exercised exactly −40/27/125 °C across all five corners with bounded, sane behavior. Ratified by [DR-3](decision-records/0003-target-spec-ratification.md) §(a). |
| Corner grid | **`typical, ff, ss, fs, sf` (MOS) [DR-1]** | Adopted by the gm/ID characterization study (issue #10, [`sim/gm-id-characterization/`](../sim/gm-id-characterization/README.md)) — gf180mcu's own top-level MOS `.LIB` corner bundles in `sm141064.ngspice` (`fs` = fast NMOS / slow PMOS, `sf` = the reverse), the same five names `gf180-bandgap`'s ratified grid uses. Ratified by [decision record 0001](decision-records/0001-topology-and-cl.md) on the basis of the study's own process/temperature spread data (bounded, sane behavior across all five corners); carried into force as ratified table content by [DR-3](decision-records/0003-target-spec-ratification.md) §(a). Resistor/BJT/cap corners are still not chosen, since this block's passive device menu isn't picked yet — see [`porting-plan.md`](porting-plan.md) §1. |
| Load capacitance, CL | **2 pF [DR-1]** | Ratified by [decision record 0001](decision-records/0001-topology-and-cl.md), adopted from `sg13g2-opamp`'s DR-0001 for cross-PDK comparability of GBW/phase-margin/slew targets across the three-foundry twins; carried into force as ratified table content by [DR-3](decision-records/0003-target-spec-ratification.md) §(a). |

## 2. Performance targets

| Parameter | Target | Stretch | Statistical basis | Binding corner (predicted) | Status |
|---|---|---|---|---|---|
| Open-loop DC gain | **≥ 60 dB [DR-2]** | ≥ 70 dB [DR-2] | — (deterministic corner-worst-case candidate) | SS / −40 °C (lowest gm, highest output impedance loss) | **Ratified [DR-3] as target — measured: PASS at all 45 PVT points** (worst 93.79 dB at SS / 125 °C / 2.97 V; the ≥ 70 dB stretch also holds at 45/45; [record `20261018-215225-119ceb4`](../sim/gain-gbw-pm/records/20261018-215225-119ceb4.md); see [DR-3](decision-records/0003-target-spec-ratification.md) §(b)) |
| GBW (into stated CL = 2 pF [DR-1] above) | **≥ 10 MHz [DR-3]** — historical pre-retune sizing rationale (CC = 0.619 pF; the #42 retune uses CC = 0.578 pF): `gm1 = 60.3 µS` (as-simulated 58.64 µS) with `CC = 0.619 pF` gives ≈ 15.5 MHz predicted nominal ([`design/opamp_sizing.md`](../design/opamp_sizing.md) §4, §6); target set ≈ 35% below the prediction for PVT margin ([DR-3](decision-records/0003-target-spec-ratification.md) §(b)) | — | — | SS / −40 °C / low VDD (slowest devices) | **Ratified [DR-3] as target — measured: PASS at all 45 PVT points** (worst 11.910 MHz at SS / 125 °C / 2.97 V after the #42 compensation retune RZ 11.23 kΩ / CC 0.578 pF; [record `20261018-215225-119ceb4`](../sim/gain-gbw-pm/records/20261018-215225-119ceb4.md); the pre-retune design measured 10.42 MHz; passive-corner study [record `20261018-220333-119ceb4`](../sim/gain-gbw-pm/records/20261018-220333-119ceb4.md): 27/27 cells ≥ 10 MHz, worst 10.726 MHz at SS / 125 °C / 2.97 V with RZ ff and CC ss, three points only; full-envelope passive-corner study [record `20261018-220338-119ceb4`](../sim/gain-gbw-pm/records/20261018-220338-119ceb4.md): 405/405 cells ≥ 10 MHz across all 45 PVT points, same worst cell)) |
| Phase margin (at GBW, same CL) | **≥ 60° [DR-3]** | — (the pre-ratification conditional "≥ 45° at FF/hot if unreachable" escape was rejected by [DR-3](decision-records/0003-target-spec-ratification.md) §(d) as a pre-authorized relaxation; a genuine future impossibility goes through a superseding DR, never the table) | — (deterministic corner-worst-case) | FF / 125 °C (fastest devices, most peaking risk) | **Ratified [DR-3] as target — measured: PASS at all 45 PVT points** (worst 71.99° at FS / 125 °C / 2.97 V after the #42 compensation retune RZ 2.11 kΩ → 11.23 kΩ, CC 0.619 → 0.578 pF; typical / 27 °C / 3.30 V is 77.60°; [record `20261018-215225-119ceb4`](../sim/gain-gbw-pm/records/20261018-215225-119ceb4.md); the pre-retune design measured 15/45 passing, worst 57.34° (historical, superseded: [record `20261010-020141-1e51d1c`](../sim/gain-gbw-pm/records/20261010-020141-1e51d1c.md)); MOS/temperature/supply grid with typical passives only. RZ PVT-tracking quantification is the row's verification obligation — [DR-3](decision-records/0003-target-spec-ratification.md) §(d); quantified by the passive-corner [record `20261018-220333-119ceb4`](../sim/gain-gbw-pm/records/20261018-220333-119ceb4.md): across independent RZ / CC poly-resistor and MIM-cap corners at FS / 125 °C / 2.97 V, SS / 125 °C / 2.97 V and nominal, PM spans 64.47°–84.93° (27/27 cells ≥ 60°) and GBW ≥ 10.726 MHz (27/27 cells ≥ 10 MHz); that record covers those three points only; the full-envelope passive-corner [record `20261018-220338-119ceb4`](../sim/gain-gbw-pm/records/20261018-220338-119ceb4.md) runs the same nine RZ x CC combinations at all 45 PVT points: 405/405 cells ≥ 60°, worst 64.47° at FS / 125 °C / 2.97 V with RZ ff and CC ff; no bound changed) |
| Slew rate | **≥ 10 V/µs [DR-3]** — historical pre-retune sizing prediction (CC = 0.619 pF; the #42 retune uses 0.578 pF) `Itail/CC = 10 µA / 0.619 pF ≈ 16.2 V/µs` ([`design/opamp_sizing.md`](../design/opamp_sizing.md) §6); target ≈ 38% below it ([DR-3](decision-records/0003-target-spec-ratification.md) §(b)) | — | — | SS / −40 °C / low VDD (lowest tail-current headroom) | **Ratified [DR-3] as target — measured: PASS at all 45 PVT points** (worst 15.50 V/µs at SS / 125 °C / 2.97 V after the #42 retune, pre-retune 14.51 V/µs; [record `20261018-215237-119ceb4`](../sim/slew-swing-power/records/20261018-215237-119ceb4.md); MOS/temperature/supply grid only, passives typical; passive-corner study [record `20261018-220343-119ceb4`](../sim/slew-swing-power/records/20261018-220343-119ceb4.md): 27/27 cells pass, worst 14.25 V/µs, three points only; full-envelope passive-corner study [record `20261123-213924-a25bbbc`](../sim/slew-swing-power/records/20261123-213924-a25bbbc.md): 405/405 cells pass across all 45 PVT points, worst 14.25 V/µs at SS / 125 °C / 2.97 V) |
| Input-referred noise | **[TBD]** — **Open [DR-3]**, residual (e1): a ratifiable bound is a *full-band* figure; the sizing pass's chosen `gm1` discharges [DR-2] §(c)'s bias-current half, the integration band remains unchosen, and a noise measurement now exists (candidate bands only) — a thermal-floor-only number would not rate this row | — | n/a until a band is set | n/a | Open [DR-3] — measured, no verdict: 45-point `.noise` grid, highest 62.90 µV rms over 100 Hz–1 MHz at SS / 125 °C / 3.63 V, candidate bands only ([record `20261018-215228-119ceb4`](../sim/noise/records/20261018-215228-119ceb4.md)); no ratified band or bound (see [DR-3](decision-records/0003-target-spec-ratification.md) §(e1)) |
| Input-referred offset | **≤ 0.5319 mV input-referred random 3σ (σ ≤ 0.1773 mV) [DR-12] — ratified** (by the [operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944) of PR #602; the `gf180-bandgap` untrimmed-budget slot allocation as its Q4 answer states it, input-referred: 8.58 mV (3σ) at VREF ÷ 16.13 V/V DC; a consumer-derived design-to limit by [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §4 rule 1, set from no measured value of this block and not loosened to the measurement; random 3σ only — the systematic offset and the drift are reported separately, in the Status cell and the generated report; scope: the consumer's stated conditions, 2.97–3.63 V and −40…125 °C, across the input common-mode range 1.20 V ≤ VCM ≤ 2.70 V of this table's input-common-mode row ([DR-5], itself proposed), which includes the `gf180-ldo` 1.20 V; the evidence covers VCM = VDD/2 (1.485–1.815 V) only, so compliance elsewhere in that range, 1.20 V included, is a coverage gap still to be measured; the `gf180-bandgap` ≈ 0.705 V lies below the range; [0012](decision-records/0012-offset-limit.md); ratification closes the missing-bound part of residual (e2) and says nothing about compliance) | — | **3σ, mismatch MC N≥300 + process corners [DR-2]** — ratified by [DR-2], carried into force by [DR-3]; matching `gf180-bandgap`'s ratified convention and the same convention independently proposed by the `sg13g2-opamp`/`sky130-opamp` twins; sample count not yet re-derived for this topology. **Against the ratified [DR-12] limit:** the statistic is random 3σ = 3 × the sample σ (n − 1) of the input-referred mismatch offset, per point, worst over the 45 points — the form of the consumer's allocation; it combines in quadrature with the consumer's other random terms, because that budget is itself a 3σ figure | to be determined once a topology is drawn — likely SS/FF split-corner pairing on the input differential pair | **Ratified limit [DR-12] — measured: not met** (random 3σ against random 3σ: worst σ 4.946 mV, 3σ **14.839 mV** at typical / 27 °C / 3.30 V, VCM = VDD/2 = 1.65 V, N = 300 — **27.9×** the ratified 0.5319 mV; the limit is not loosened: the gap is routed under [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §4 rule 5 as [0012](decision-records/0012-offset-limit.md) §6 proposes. Evidence: mismatch MC over the full PVT grid, five process corners × −40/27/125 °C × 2.97/3.30/3.63 V = 45 points × N = 300 each, σ 4.29–4.95 mV ([record `20261102-180605-ce516ce`](../sim/offset-mc/records/20261102-180605-ce516ce.md); [Stage 0 re-derivation](../sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md)). Reported separately, outside the limit: the linear statistic abs(mean) + 3σ is 15.46 mV at the same point (mean −0.619 mV); the mismatch-off control gives −0.003 mV at nominal; drift is in the generated report's derived view; historical 27 °C / 3.30 V-only five-corner record [`20261009-072205-96bf3cc`](../sim/offset-mc/records/20261009-072205-96bf3cc.md) (worst 15.64 mV at SF). Not covered: offset at the consumers' common-mode voltages (LDO 1.20 V with mismatch on, unmeasured; bandgap ≈ 0.705 V, where this block has no valid operating point as drawn) and tails beyond 3σ) |
| CMRR | **≥ 60 dB at the DC plateau (0.1–1 Hz) and at 10 kHz [DR-6] — proposed, not ratified** (mismatch-inclusive; 1 kHz equals DC and is reported only; 100 kHz, 1 MHz and at f_u are reported, not bounded; derived from the ratified 60 dB DC-gain bound [DR-2], not from a consumer, none states a CMRR; [0006](decision-records/0006-cmrr-psrr-bounds.md)) | — | **Mismatch-inclusive linear-domain 3σ per process corner** (`mean(Ad dB) − 20 log10(mean\|Acm\| + 3σ\|Acm\|)`, mismatch MC N = 300 × five process corners, seed 45, worst corner) at 27 °C / 3.30 V, combined with the systematic 45-point PVT grid (temperature and supply are not sampled under mismatch; PVT figure is an estimate) [DR-6, proposed] | mismatch-inclusive: typical (27 °C / 3.30 V); systematic over PVT: SS / 125 °C / 2.97 V | **Proposed [DR-6] — measured: covered** (mismatch-inclusive linear 3σ worst 82.71 dB at DC and 82.65 dB at 10 kHz, typical, 27 °C / 3.30 V, 1 500 samples, [record `20261018-185100-2cee40d`](../sim/cmrr-mc/records/20261018-185100-2cee40d.md); dB `mean − 3σ` 68.84 dB; empirical sample minimum 79.28 dB; PVT estimate 77.1 dB = systematic worst 95.42 dB at SS / 125 °C / 2.97 V minus the worst mismatch penalty 18.31 dB, an estimate because the cited mismatch record samples 27 °C / 3.30 V only; a 45-point mismatch grid, N = 300 per point, is committed, reported and not graded, and is not the record the report selects, see [`sim/cmrr-mc/README.md`](../sim/cmrr-mc/README.md); reported only: 100 kHz 82.66 dB, 1 MHz 82.26 dB, at f_u 60.32 dB; systematic [record `20261018-215233-119ceb4`](../sim/cmrr/records/20261018-215233-119ceb4.md)) |
| PSRR | **PSRR+ ≥ 60 dB and PSRR− ≥ 60 dB at the DC plateau and at 1 kHz; ≥ 50 dB each at 10 kHz [DR-6] — proposed, not ratified** (input-referred, one rail driven at a time; anchored to the `gf180-ldo` system PSRR > 50 dB, stretch 60 dB, at 1 kHz; the 10 kHz figure has no consumer behind it; 100 kHz, 1 MHz and at f_u are reported, not bounded; [0006](decision-records/0006-cmrr-psrr-bounds.md)) | — | — (systematic: deterministic corner-worst-case over the 45 PVT points. **Mismatch-inclusive [DR-6, proposed]:** linear-domain 3σ per process corner, `mean(Ad dB) − 20 log10(mean\|Asupply\| + 3σ\|Asupply\|)`, per rail, mismatch MC N = 300 × five process corners, seed 45, worst corner, at 27 °C / 3.30 V only; temperature and supply are not sampled under mismatch) | PSRR+: FS / −40 °C / 2.97 V (DC), SS / 125 °C / 2.97 V (1 kHz, 10 kHz); PSRR−: SS / −40 °C / 2.97 V | **Proposed [DR-6] — measured: covered at all 45 PVT points** (PSRR+ worst 98.45 dB DC, 81.82 dB at 1 kHz, 61.90 dB at 10 kHz; PSRR− worst 101.01 dB DC, 101.01 dB at 1 kHz, 100.90 dB at 10 kHz; not bounded: PSRR+ 41.90 dB at 100 kHz, 21.90 dB at 1 MHz and **0.73 dB at f_u** (SF / 27 °C / 2.97 V), PSRR− 93.90 / 73.15 / 35.10 dB; [record `20261018-215235-119ceb4`](../sim/psrr/records/20261018-215235-119ceb4.md)); **mismatch-inclusive: measured, covered** (every statistic is at or above the proposed bounds; linear 3σ worst PSRR+ 93.71 dB at DC, 83.28 dB at 1 kHz, 63.59 dB at 10 kHz (SS), PSRR− 82.59 dB at DC, 82.57 dB at 1 kHz, 82.58 dB at 10 kHz (SF); five MOS corners, 27 °C / 3.30 V, 1 500 samples, [record `20261102-164715-66ddda7`](../sim/psrr-mc/records/20261102-164715-66ddda7.md); dB `mean − 3σ` worst PSRR+ 87.43 / 83.18 / 63.26 dB, PSRR− 67.72 / 68.04 / 71.38 dB; empirical sample minimum PSRR+ 93.84 / 83.17 / 63.22 dB, PSRR− 79.46 dB at all three; reported only: PSRR+ 43.59 dB at 100 kHz, 23.60 dB at 1 MHz, 0.68 dB at f_u, PSRR− 82.84 / 73.38 / 36.01 dB; limitations: the cited mismatch record does not sample temperature or supply, so in the evidence this row cites the 125 °C Avss sign-flip points remain systematic-only; a 45-point mismatch grid, N = 300 per point, is committed, reported and not graded, and is not the record the report selects, see [`sim/psrr-mc/README.md`](../sim/psrr-mc/README.md#pvt-grid---grid-full-issue-190); four near-cancellation knees are accepted with the 0.1 Hz asymptote as the DC figure; bias-generator supply rejection is excluded; no bound is ratified, graded or relaxed by this figure) |
| Input common-mode range (follower-biased: unity-gain-follower DC operating point, output within 0.10 V of VCM; `CL` = 2 pF [DR-1], `Ibias` = 10 µA) | **1.20 V ≤ VCM ≤ 2.70 V at all PVT points [DR-5] — proposed, not ratified** (in-range test: DC-plateau gain ≥ 60 dB [DR-2] and input pair, tail, mirror and output stage saturated; [0005](decision-records/0005-input-common-mode-range-row.md)) | — | — (deterministic corner-worst-case; systematic only, mismatch not covered) | measured: SS / −40 °C / 2.97 V (low edge, tail headroom); FS / 125 °C / 2.97 V (high edge, output-stage headroom in the follower) | **Proposed [DR-5] — measured: covered at all 45 PVT points** (conservative 45-point intersection [1.185, 2.705] V at 5 mV brackets; 1.20 V passes 45/45, smallest margin XM5 +11.1 mV at SS / −40 °C / 2.97 V — a thin low edge; [record `20261102-223808-79ec73a`](../sim/input-common-mode/records/20261102-223808-79ec73a.md)) |
| Output swing | **≥ 2.3 Vpp (≈78% of VDD,min) [DR-2]** | ≥ 2.6 Vpp (≈88%) [DR-2] | — | low VDD / worst output-stage headroom corner | **Ratified [DR-3] as target — measured: PASS at all 45 PVT points** (worst 2.46 Vpp at SS / 125 °C / 2.97 V; the ≥ 2.6 Vpp stretch holds at 35/45; [record `20261018-215237-119ceb4`](../sim/slew-swing-power/records/20261018-215237-119ceb4.md); MOS/temperature/supply grid only, passives typical; full-envelope passive-corner study [record `20261123-213924-a25bbbc`](../sim/slew-swing-power/records/20261123-213924-a25bbbc.md): 135/135 cells pass across all 45 PVT points with RZ at its three corners, worst 2.465 Vpp at SS / 125 °C / 2.97 V; CC stays typical there because swing does not respond to it, [0009](decision-records/0009-per-figure-passive-scope.md)) |
| Quiescent power | **≤ 350 µW worst-case corner [DR-3]** — historical `c6d73a3` nominal used in the ratification: 80.70 µA × 3.3 V = 266.3 µW; worst-case edge derived via the same-topology twin's measured ×1.2 corner-current spread (`sg13g2-opamp`, 99.9→119.7 µA) at the max rail: ≈ 351 µW, target set just under it ([DR-3](decision-records/0003-target-spec-ratification.md) §(b); [`design/opamp_sizing.md`](../design/opamp_sizing.md) §7). The measured grid now supports the unchanged bound instead ([0010](decision-records/0010-f6eeac7-evidence-rebase.md) §(b)): from the grid nominal of 82.93 µA the ×1.2 estimate would be ≈ 361 µW, but the measured spread is ×1.033, so the worst point is 85.67 µA × 3.63 V = 310.98 µW. Every current in this cell is total supply current, reference branch included, with an ideal 10 µA source on `ibias`; supply current scales with that reference, and no row sets its tolerance ([0010](decision-records/0010-f6eeac7-evidence-rebase.md) §(b)) | — | — (deterministic corner-worst-case) | Predicted: FF / 125 °C / 3.63 V (leakage + fastest devices) — matches `gf180-bandgap`'s ratified Iq binding-corner convention. **Measured worst case is instead FF / −40 °C / 3.63 V**: supply current falls as temperature rises at every corner and supply, so leakage does not set it ([0010](decision-records/0010-f6eeac7-evidence-rebase.md) §(b)) | **Ratified [DR-3] as target — measured: PASS at all 45 PVT points** (worst 310.98 µW at FF / −40 °C / 3.63 V; [record `20261018-215237-119ceb4`](../sim/slew-swing-power/records/20261018-215237-119ceb4.md); MOS/temperature/supply grid only, passives typical, ideal 10 µA `ibias` reference) |
| Area | **[TBD]** — **Open [DR-3]**, residual (e5): a post-layout quantity ([DR-3](decision-records/0003-target-spec-ratification.md) §(e5)); the full core layout is now committed and its size is measured (Status column), but no area bound is ratified | — | n/a (not a PVT line) | n/a | Open [DR-3] — no ratified area bound: the full core layout is committed ([`layout/opamp_two_stage/`](../layout/opamp_two_stage/README.md)), 88.98 x 25.48 µm bounding box, 0.002267 mm², without density fill; a measurement, not a ratified area |

Slew rate, output swing and quiescent power are measured and pass at 45/45
PVT points ([record `20261018-215237-119ceb4`](../sim/slew-swing-power/records/20261018-215237-119ceb4.md)).
The full core layout is committed
([`layout/opamp_two_stage/`](../layout/opamp_two_stage/README.md)): 88.98 x
25.48 µm, 0.002267 mm² as a bounding box, without density fill. That size is a
measurement, not a ratified area, so the Area row stays open. Post-layout
verification (parasitic extraction and simulation,
[#279](https://github.com/2AMLogic/gf180-opamp/issues/279)) still has no
committed evidence. The six graded schematic results use 45 PVT points that vary MOS
corner, temperature and supply with typical resistor and capacitor models.
The minimum phase margin on this grid is 71.99°. Supplementary AC studies
vary RZ and CC independently at three PVT points (27 cells) and across all
45 points (405 cells). Both sweeps give a minimum phase margin of 64.47°.
See the [27-cell study](../sim/gain-gbw-pm/records/20261018-220333-119ceb4.md)
and the [405-cell study](../sim/gain-gbw-pm/records/20261018-220338-119ceb4.md).
A supplementary [slew, swing and power study](../sim/slew-swing-power/records/20261123-213924-a25bbbc.md)
covers all 45 points. It varies RZ and CC for slew (405 cells, minimum
14.25 V/µs) and RZ for swing (135 cells, minimum 2.465 Vpp). Power is run with
typical passives because it does not respond to either.

The open_pdks `f6eeac7` re-pin reproduced the six graded worst-case values
and their 45/45 pass counts from `c6d73a3`. At typical / 27 °C / 3.30 V,
both grids report 273.66 µW of quiescent power. The separate local nominal
control measured 266.3 µW on `c6d73a3` and 273.7 µW on `f6eeac7`. The
[PDK re-pin notes](../sim/README.md#pdk-re-pin-re-runs-issue-240) list the
local control changes under “Values that differ”, and
[0010](decision-records/0010-f6eeac7-evidence-rebase.md) records the change
of cited evidence.

The input common-mode range row is **not** one of
[DR-3](decision-records/0003-target-spec-ratification.md)'s dispositions.
[0005](decision-records/0005-input-common-mode-range-row.md) adds it
afterwards (issue #60) as a **proposal**: under the same
ratification-via-PR policy, its ratification act is the operator's approval
of the PR carrying 0005, and until then the bound binds nothing. It adds a
row and changes no existing row, bound or tag.

Every `[TBD]` row above is deliberately left **open** rather than
guessed — an explicit
[DR-3](decision-records/0003-target-spec-ratification.md) open-verdict with
its residual-register entry, never a silent one — per `CLAUDE.md`'s "no
claim without a testbench." Every ratified target above is a **design-to
bound, not a met result** (which rows have been judged by a committed record, and their verdicts, are given by the generated [characterization report](../sim/reports/characterization-report.md), not restated here): the [DR-2] bounds (DC gain, output swing) were
argued from the committed gm/ID device data and [DR-1]'s topology/`CL`
choices without any new amplifier-sizing decision; the remaining
[DR-3](decision-records/0003-target-spec-ratification.md) §(b) bounds
(GBW, phase margin, slew rate, quiescent power) read the committed sizing
pass's design point and predictions
([`design/opamp_sizing.md`](../design/opamp_sizing.md)), which is why they
could be set without originating any new sizing decision. Confirming or
revising any ratified target requires the PVT-cornered benches and layout
evidence tracked by the gap-to-T1 tracker
[#7](https://github.com/2AMLogic/gf180-opamp/issues/7) — per
`CLAUDE.md`'s "gm/ID first, committed to `sim/` before sizing" and the
guardrail that ratification precedes measurement. The benches are
committed: gain, GBW and phase margin as well as slew, swing and power
(their verdicts are the characterization report's). The full core layout
is committed, but that is not post-layout verification (`klt pex`,
tracker item 7,
[#279](https://github.com/2AMLogic/gf180-opamp/issues/279)) or the
completion of tracker item 5, which still needs those benches cited per
spec row ([#242](https://github.com/2AMLogic/gf180-opamp/issues/242)).

## 3. What this table is (and is not)

- **Ratified (partial), not a claim of being met.** The ratification act is
  the operator's approval of the PR carrying [0003](decision-records/0003-target-spec-ratification.md)
  (ratification-via-PR policy,
  [2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357); two-key
  mechanism as this repo's pipeline applies it — Judge review plus
  Champion/operator merge), which disposes every row: §1's operating
  conditions and the §2 target rows are **ratified as targets**, and the
  five open rows are held in [0003](decision-records/0003-target-spec-ratification.md)'s
  residual register with their missing evidence named. **No row is ratified
  as met.** The ratification act cited no circuit-level evidence; the
  provisional hand-built early sweep it disclaimed has been superseded by
  the committed schematic-level
  [`sim/gain-gbw-pm/`](../sim/gain-gbw-pm/README.md) record cited in §2.
- **Not a commitment that every open row will end up non-trivial.** The
  corner grid and load capacitance rows were determined jointly with the
  topology decision — see [decision record 0001](decision-records/0001-topology-and-cl.md).
  The DC gain and output swing rows carry their bounds from
  [decision record 0002](decision-records/0002-performance-target-bounds.md).
  The open rows (noise, area) each name what
  is still missing (for noise, a ratified bound rather than a
  measurement; for area, a ratified bound, now that the core layout is
  committed and its size measured). CMRR and PSRR carry bounds *proposed* by
  [0006](decision-records/0006-cmrr-psrr-bounds.md), not yet ratified, per [DR-3](decision-records/0003-target-spec-ratification.md) §(e).
  The offset row carries a bound from
  [0012](decision-records/0012-offset-limit.md), ratified by the
  [operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944)
  of PR #602 (residual (e2)): it is the `gf180-bandgap` slot allocation derived
  under
  [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §4, and
  the committed design does not meet it (§2).
- **Not opening the 5 V stretch row.** It is named, not scoped in — and the
  [0003](decision-records/0003-target-spec-ratification.md) ratification
  ratifies that closure.

## 4. Sources

- `CLAUDE.md` (this repo) — the row set and the 3.3 V-primary/5 V-stretch
  scope rule.
- [`gf180-bandgap` README](https://github.com/2AMLogic/gf180-bandgap#target-specification-ratified-2026-07-31-see-issue-1-and-35) — ratified target-spec table shape (Target / Stretch / Corner binding columns), statistical-basis wording (`3σ, mismatch MC N≥300 + process corners`), and binding-corner convention this table borrows.
- [`gf180-temp-por/spec/target-spec.md`](https://github.com/2AMLogic/gf180-temp-por/blob/main/spec/target-spec.md) — the standalone `spec/target-spec.md` file precedent (rather than inline in `README.md`) and the `[DR-n]`/`[P]`/`[TBD-#n]` value-tag convention.
- [`gf180-ldo/spec/architecture-survey.md`](https://github.com/2AMLogic/gf180-ldo/blob/main/spec/architecture-survey.md) — the "mark device-level numbers pending a future issue rather than guessing" practice this table follows for every `[TBD]` row.
- [Gap-to-T1 tracker, #7](https://github.com/2AMLogic/gf180-opamp/issues/7) — the artifact-presence checklist this spec's eventual evidence trail (`sim/`, `layout/`) will need to satisfy.
- [`spec/decision-records/0001-topology-and-cl.md`](decision-records/0001-topology-and-cl.md) — the topology (input-pair polarity, output-stage class, cascode-or-not) and `CL` decision behind this file's `[DR-1]`-tagged rows, argued from `sim/gm-id-characterization/records/20260909-052956-79c6a45.md`.
- [`spec/decision-records/0002-performance-target-bounds.md`](decision-records/0002-performance-target-bounds.md) — recommended bounds for §2's `[TBD]` performance rows: the `[DR-2]`-tagged DC-gain and output-swing targets, the offset row's ratified statistical-basis convention, and the per-row "evidence missing" reasons for every row still `[TBD]`.
- [`spec/decision-records/0003-target-spec-ratification.md`](decision-records/0003-target-spec-ratification.md) — the ratification record itself (issue #24): the per-row dispositions that flipped this table DRAFT → RATIFIED (partial), the three sizing-grounded target bounds (GBW, slew rate, quiescent power) and the phase-margin bound, the rejected conditional-45° escape, and the residual register behind every open row.
- [`spec/decision-records/0005-input-common-mode-range-row.md`](decision-records/0005-input-common-mode-range-row.md) — the **proposed** input common-mode range row (issue #60): the measured 45-point follower-biased ICMR ([`sim/input-common-mode/`](../sim/input-common-mode/README.md)), the proposed 1.20–2.70 V bound and its basis, and the consumer re-grading. It is not ratified before the operator's approval of its carrying PR.
- [`spec/decision-records/0006-cmrr-psrr-bounds.md`](decision-records/0006-cmrr-psrr-bounds.md) — the **proposed** CMRR and PSRR bounds (issue #61): the mismatch-inclusive CMRR statistic ([`sim/cmrr-mc/`](../sim/cmrr-mc/README.md)), the frequency and statistical basis, and what each bound is traced to. It is not ratified before the operator's approval of its carrying PR.
- [`spec/decision-records/0010-f6eeac7-evidence-rebase.md`](decision-records/0010-f6eeac7-evidence-rebase.md) — the change of cited evidence to the open_pdks `f6eeac7` records (issue #240), and the measured basis for the unchanged 350 µW power bound.
- [`spec/decision-records/0012-offset-limit.md`](decision-records/0012-offset-limit.md) — the **ratified** input-referred random 3σ offset limit (issue #62): the `gf180-bandgap` slot allocation derived by [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §4, the measured gap at the retained grid's conditions, and the DR-0007 §4 rule 5 route. The limit was ratified by the [operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944) of PR #602; the record's own status line, written before that approval, still reads *proposed*.
- [`design/opamp_sizing.md`](../design/opamp_sizing.md) — the committed sizing pass (issue #17 / PR #21) whose design point and predictions ground the `[DR-3]` GBW, slew-rate, and quiescent-power targets.
- [`sg13g2-opamp`/`sky130-opamp` twins](https://github.com/2AMLogic/sg13g2-opamp) — the three-foundry twin target-specs this table's ratification aligns with in shape: the `sg13g2-opamp` twin's DR-0002 partial-ratification (measured rows ratified, residuals registered) is the precedent [0003](decision-records/0003-target-spec-ratification.md) mirrors; the `sky130-opamp` twin's sizing-estimate `[P]` conventions and DR-001/DR-002 records are its still-DRAFT counterpart.

## Consumers (non-normative)

This section is **non-normative context**: it names the fleet blocks that
consume this one and carries the requirement rows they impose, so the
question *"can `gf180-ldo` / `gf180-bandgap` use this block?"* is answerable
from this repo rather than by reading four. It asserts **no new target and
changes no row value** — [0003](decision-records/0003-target-spec-ratification.md)'s
per-row dispositions are untouched, and no `meets` verdict below is a claim
that this block **meets its own targets**: this table's rows are ratified
design-to bounds (measured status per row in §2: see each row's
status cell), so every verdict is a *target-vs-requirement* comparison
only. `unknown` marks rows resting on
this table's open residuals. The `gf180-bandgap` Offset row also states the
measured comparison of the committed design with its ratified limit, because
that limit is the consumer's own allocation
([0012](decision-records/0012-offset-limit.md)). The structured integrator view (top cell, port
list, netlist/GDS paths, area, maturity rung) is published as data at a
fixed path — [`manifests/integrator.json`](../manifests/integrator.json) —
not as prose here.

**Source of truth for the consumer list**:
[`2AMLogic/2am` `repos.yml`](https://github.com/2AMLogic/2am/blob/main/repos.yml)
`consumes:` map — as of 2026-09-22 it records exactly two consumers of
`gf180-opamp`:

- `gf180-bandgap` → `consumes: [gf180-opamp]` — no slot named.
- `gf180-ldo` → `consumes: [gf180-opamp, gf180-bandgap]`, annotated *"error
  amp; VREF is a top-level port (its DR-0021) a bandgap plugs into"* — the
  `error amp` clause is this block's slot; the `VREF` clause describes
  `gf180-bandgap`'s.

A **new `consumes:` entry in `repos.yml` is the update trigger** for this
section — a consumer not named there gets no row here. Findings about a
consumer's own embedded block belong on **that consumer's tracker**, not
here: see [`porting-plan.md`](porting-plan.md) §5.

### `gf180-ldo` — error-amp slot

`gf180-ldo` embeds its own error amplifier today
([`error_amp.sch`](https://github.com/2AMLogic/gf180-ldo/blob/main/design/error_amp.sch)):
**not the same block** — a host-loop amplifier sized to its regulation
loop's needs, carrying no amplifier-level GBW/PM/slew/CMRR rows of its own;
the shape argument is recorded once in
[`porting-plan.md`](porting-plan.md) §2, not re-derived here. Notably, its
own [`spec/architecture-survey.md`](https://github.com/2AMLogic/gf180-ldo/blob/main/spec/architecture-survey.md)
§5 shortlists a **two-stage Miller-compensated OTA** (its candidate 3,
~10–15 µA bias allocation) as a primary option for exactly this slot — the
shape this block is.

| Requirement row | `gf180-ldo` imposes | This block's ratified spec | Verdict | Basis |
|---|---|---|---|---|
| Port list | error-amp slot: reference input + feedback-divider-tap input, pass-FET-gate output, single supply (survey §2 rows 1–2, §3.1) | `vdd`, `vss` (inout); `vinp`, `vinn` (in); `vout` (out); `ibias` (in) — recorded as data in [`manifests/integrator.json`](../manifests/integrator.json) | **meets** (shape only — the ratified table carries no port row, so this is a structural match against the committed port list, not a spec verdict) | [`manifests/integrator.json`](../manifests/integrator.json) vs survey §2/§3.1 |
| Rails | 3.3 V ±10% single supply (survey row 1); its 5 V input stretch flags an amplifier-headroom question still open (survey §3.4) | VDD **3.3 V ±10%** [DR-3]; 5 V stretch row **named-not-opened** [P] | **meets** (3.3 V, same ratified row); **unknown** (5 V — not opened) | §1 VDD rows; opening 5 V requires its own decision record, never a consumer row |
| Input range | inputs sit at VREF (`gf180-bandgap`'s 1.20 V output) and the divider tap ≈ VREF (survey §2 row 2). The consumer names VREF = 1.20 V with **no amplifier-level tolerance**, so the required interval is the point [1.20 V, 1.20 V]. | Input common-mode range **1.20 V ≤ VCM ≤ 2.70 V** at all PVT points, follower-biased [DR-5] (**proposed**, not ratified before its PR's approval) | **meets** for the nominal 1.20 V input; **unknown** for any tolerance around VREF (none is specified) | §2 input-common-mode row and [0005](decision-records/0005-input-common-mode-range-row.md): 1.20 V lies inside the proposed bound, and the explicit 1.20 V sample passes at 45/45 PVT points ([record `20261102-223808-79ec73a`](../sim/input-common-mode/records/20261102-223808-79ec73a.md)). The measured low edge is 1.185 V at SS / −40 °C / 2.97 V, which is the headroom any future VREF tolerance would be compared against. No tolerance is invented here. |
| Speed | no amplifier-level GBW row; loop UGBW estimated in the tens-to-low-hundreds of kHz (survey §2 row 5) | GBW **≥ 10 MHz** into CL = 2 pF [DR-3]; slew **≥ 10 V/µs** [DR-3] | **meets** (ratified target ≥ 10 MHz ≫ ~0.1 MHz loop need) | §2 GBW row — target-vs-requirement comparison only; the GBW row's own measured status (PASS at 45/45 points) is cited in §2 and is not altered by this comparison |
| Offset | **No amplifier offset ceiling is allocated** ([`gf180-ldo` DR-0045](https://github.com/2AMLogic/gf180-ldo/blob/7d037302f2d2e07d2890b6741b46275a0af899e1/spec/decision-records/DR-0045-error-amp-slot-offset-divider-noise-answers.md) Q1: the ±36 mV (3σ) output window is regulator-only; its 2.33 mV random 3σ and 0.61 mV systematic worst-corner figures are the budgeted contribution of its in-tree amplifier — descriptive, not a ceiling). Amplifier inputs sit at VCM = 1.20 V (Q2) | **≤ 0.5319 mV input-referred random 3σ [DR-12] — ratified** ([operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944); bandgap-derived; no LDO-derived limit exists, and none is invented here) | **unknown** — no ceiling is allocated to compare against, and compliance at VCM = 1.20 V with mismatch on is unmeasured (inside the ratified limit's common-mode scope, so measuring it is an open obligation of the row) | §2 offset row and [0012](decision-records/0012-offset-limit.md) §3 (DR-0007 §4 rule 4 keeps an unset allocation unset), §5: the 1.20 V operating point is valid with mismatch off at all 45 PVT points ([record `20261102-223808-79ec73a`](../sim/input-common-mode/records/20261102-223808-79ec73a.md)), with a smallest device margin (+11.1 mV) of the same order as this block's mismatch σ (4.29–4.95 mV) |
| Noise | no amplifier-level row | **[TBD] open** | **unknown** | §2 noise row, open [DR-3 residual e1] |
| Area budget | whole-regulator < 0.1 mm² ex pad ring (survey row 8); no amplifier carve-out stated | **[TBD] open** | **unknown** | §2 area row, open [DR-3 residual e5] |

### `gf180-bandgap` — amplifier slot (unspecified)

`gf180-bandgap` embeds its own amplifier
([`bandgap_amp.sch`](https://github.com/2AMLogic/gf180-bandgap/blob/main/design/bandgap_amp.sch)):
**not the same block** — a low-bandwidth reference-loop error amplifier, per
the same [`porting-plan.md`](porting-plan.md) §2 argument. Its ratified spec
rows (output reference, PSRR, output noise, Iq) are all **system-level**
quantities at the bandgap's output-reference node; none imposes an
amplifier-level requirement on this block except the input-offset allocation
its Q4 answer states for the untrimmed budget
([`design/amplifier-allocation-answers.md`](https://github.com/2AMLogic/gf180-bandgap/blob/0cb910b138bf5befec6f7f8a2b15f0347c3dd74a/design/amplifier-allocation-answers.md),
answering [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §3.3),
so most rows below are `Unknown`
by the consumer's own omission — named, not silently dropped.

| Requirement row | `gf180-bandgap` imposes | This block's ratified spec | Verdict | Basis |
|---|---|---|---|---|
| Port list | no amplifier-level port requirement stated (its amplifier is an internal host-loop sub-block) | port list as recorded in [`manifests/integrator.json`](../manifests/integrator.json) | **unknown** | [`porting-plan.md`](porting-plan.md) §2 — no amplifier-level rows exist to impose |
| Rails | supply 3.3 V ±10%, "also 5 V flavor" named (its ratified spec table) | VDD **3.3 V ±10%** [DR-3]; 5 V stretch row **named-not-opened** [P] | **meets** (3.3 V, same ratified row); **unknown** (5 V — not opened) | §1 VDD rows; opening 5 V requires its own decision record |
| Input range | no amplifier-level row | Input common-mode range **1.20 V ≤ VCM ≤ 2.70 V**, follower-biased [DR-5] (**proposed**) | **unknown** | no requirement to compare against. This block's row now exists (§2 input-common-mode row, [0005](decision-records/0005-input-common-mode-range-row.md)), but `gf180-bandgap` states no amplifier-level input range. |
| Speed | no amplifier-level speed row (its PSRR row is at the output-reference node, DC–1 kHz) | GBW/slew rows as above | **unknown** (no requirement to compare) | [`porting-plan.md`](porting-plan.md) §2–§3 |
| Offset | **Untrimmed budget** (VREF = 1.20 V ±2 % = ±24 mV at VREF, 3σ): input-referred random offset **0.5319 mV (3σ)**, σ = 0.1773 mV — 8.58 mV (3σ) at VREF through 16.13 V/V DC — **for any amplifier in its slot** (Q4 answer; both figures historical DUT). The trimmed ±0.5 % budget is not budgeted. Amplifier-input VCM ≈ 0.705 V at the nominal point only (Q6) | **≤ 0.5319 mV input-referred random 3σ [DR-12] — ratified** ([operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944)): the consumer's stated allocation, adopted unchanged | **not met**: worst random 3σ **14.839 mV** (σ 4.946 mV), **27.9×** the allocation, at typical / 27 °C / 3.30 V with VCM = VDD/2 — the grid's conditions; **unknown** at the slot's own VCM (≈ 0.705 V), which lies below the ratified limit's common-mode scope (1.20–2.70 V) and where this block has no valid operating point as drawn | §2 offset row, [0012](decision-records/0012-offset-limit.md) and the [Stage 0 note](../sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md); the limit is not loosened: the gap is routed under [DR-0007](decision-records/0007-noise-offset-requirement-basis.md) §4 rule 5 ([0012](decision-records/0012-offset-limit.md) §6) |
| Noise | no amplifier-level row (output-noise row is at the output-reference node, band TBD) | **[TBD] open** | **unknown** | §2 noise row, open [DR-3 residual e1] |
| Area budget | whole-block < 0.05 mm²; no amplifier carve-out | **[TBD] open** | **unknown** | §2 area row, open [DR-3 residual e5] |
