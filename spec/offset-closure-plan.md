# Input-offset closure study — plan (issue #614)

- **Status**: **plan — written, not executed.** It is the plan that
  [0012](decision-records/0012-offset-limit.md) §6 calls for. It is not a
  decision record and not a sizing record: it ratifies nothing, changes no
  row, bound, tag or condition of [`target-spec.md`](target-spec.md), and
  it **authorizes no simulation, no `klt sim` submission, no fleet spend
  and no sizing change**. Every step below that needs one is marked *not
  yet authorized* and needs its own authorization. It sits outside the
  numbered decision-record index, as
  [`dr0007-offset-proposal.md`](dr0007-offset-proposal.md) does.
- **Date**: 2026-12-25. **Build base**: `0028d7aa` (`origin/main`, the
  merge of PR #602).
- **Prepared by**: Builder agent, issue #614.
- **Direction**: the operator's [ruling of 2026-12-24 on PR #602](https://github.com/2AMLogic/gf180-opamp/pull/602#issuecomment-8035296898):
  keep the bandgap's offset allocation as the target and plan a separate
  closure study, with the measured 27.9 times gap stated plainly. The
  ruling ratifies nothing and authorizes no simulation.
- **Checked at build time**: PR #602 carries the operator's approval (the
  review posted 2026-12-25, approving the head of 2026-12-24) and merged
  on 2026-12-25; `origin/main` at `0028d7aa` carries
  [0012](decision-records/0012-offset-limit.md) unreverted. The 24 h veto
  window that issue #614 names was still open. If [0012](decision-records/0012-offset-limit.md)
  is reverted, this plan's target (§1) falls with it and the plan is
  withdrawn. At that base the record and the spec cells still read
  *proposed*.
- **Since the build base**: `origin/main` now records the offset limit as
  **ratified** by that approval in [`target-spec.md`](target-spec.md) and
  still grades it **not met**; the record's own status line still reads
  *proposed*. The limit, the measured figures and the gap are unchanged.
- **Related**: #62 (the offset row's issue; open for the noise row);
  #614; [0001](decision-records/0001-topology-and-cl.md) (topology);
  [0002](decision-records/0002-performance-target-bounds.md) (the
  statistical basis); [0005](decision-records/0005-input-common-mode-range-row.md)
  (input common-mode range); [0006](decision-records/0006-cmrr-psrr-bounds.md);
  [0007](decision-records/0007-noise-offset-requirement-basis.md) §§4–5
  (the derivation and reachability rules; the bounded validation plan this
  plan reuses); [0012](decision-records/0012-offset-limit.md);
  [`design/opamp_sizing.md`](../design/opamp_sizing.md) (the committed
  sizing); the [Stage 0 offset note](../sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md)
  and the [`sim/offset-mc/`](../sim/offset-mc/README.md) bench;
  the DR-0007 [finding note](../sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md)
  §3.1, §5 (the options and the open inputs O1–O7);
  [`ROADMAP.md`](../ROADMAP.md).

## 1. The gap, plainly

| Quantity | Value | Conditions | Where |
|---|---|---|---|
| **Limit** | input-referred random offset **3σ ≤ 0.5319 mV** (σ ≤ 0.1773 mV) | the `gf180-bandgap` untrimmed-budget slot allocation, stated input-referred; the consumer's conditions 2.97–3.63 V and −40…125 °C; over 1.20 V ≤ VCM ≤ 2.70 V | [0012](decision-records/0012-offset-limit.md) §3, §4 |
| **Measured** | worst random 3σ **14.839 mV** (σ 4.946 mV) | typical / 27 °C / 3.30 V, VCM = VDD/2 = 1.65 V, mismatch Monte Carlo N = 300, base seed 45, unity-gain follower at DC, `Ibias` = 10 µA, typical passives, pre-layout schematic | Stage 0 note §3, §5 |
| **Gap** | **27.9×** (14.839 / 0.5319 = 27.90), random 3σ against random 3σ | the grid's conditions only; **not met** | [0012](decision-records/0012-offset-limit.md) §5.1 |
| Coverage of that evidence | 5 MOS corners × −40 / 27 / 125 °C × 2.97 / 3.30 / 3.63 V = 45 points × N = 300 (13 500 units, all valid); σ spans 4.286–4.946 mV, RMS 4.602 mV | **VCM = VDD/2 only** (1.485–1.815 V) | Stage 0 note §2–§4 |
| Kept apart | systematic offset (mismatch off: −0.003 mV at nominal) and the point-mean drift; the linear statistic \|mean\| + 3σ = 15.458 mV at the same point | not part of the limit | [0012](decision-records/0012-offset-limit.md) §4, §5.2 |

The statistic the limit is judged on is the one [0002](decision-records/0002-performance-target-bounds.md)
ratified, taken per point as [0012](decision-records/0012-offset-limit.md)
§3.1 takes it: random 3σ = 3 × the sample σ (n − 1) of the
input-referred mismatch offset, worst over the 45 points.

The committed design does not reach the limit. Whether a resize of this
topology could is **not established**: no closure study exists for this
block ([0012](decision-records/0012-offset-limit.md) §6). By the Pelgrom
area law alone, σ ∝ 1/√(W·L), a 27.9× reduction at unchanged `gm` ratios
needs 27.9² ≈ 780× the matched gate area — arithmetic, not a measurement,
and silent on what that area costs the other rows.

## 2. What the study is, and what it is not

**Is.** One study of the committed topology that answers a single question
with measured evidence: *can the matched groups be enlarged, with the rows
of §3 held, far enough to bring the worst-point random 3σ to 0.5319 mV?* It
attributes the measured σ to the matched groups first, sizes candidates from
committed gm/ID data, measures them against the held rows and against the
limit, and ends in one of two recorded conclusions (§6): **sizing closes the
gap**, or **a technique record is needed**.

**Is not.** It is not the superseding sizing record; on the first
conclusion it *proposes* one for review and ratification (§9). It does not
choose or evaluate an offset-reduction technique; on the second conclusion
it records the gap as a technique gap and routes it to a separately scoped
study (§9). It does not renegotiate with either consumer (§7.4). It
loosens nothing: the limit is 0.5319 mV in both conclusions and in every
step.

**Method precedent, not numbers.** `sky130-opamp`
[DR-011](https://github.com/2AMLogic/sky130-opamp/blob/0ae91577ef6535d983f361d4d0f725580a0e26f1/spec/decision-records/DR-011-offset-closure-sizing-feasibility.md)
is the sibling's study of the same question on another PDK, supply and
sizing: attribution of σ to the matched groups, a small pre-registered
candidate list with exploratory Monte Carlo before any full grid, the
ratified rows measured on each candidate, and a recorded conclusion. It
found sizing insufficient there and routed the gap to a technique study.
This plan takes its method only; none of its figures applies to this block.

## 3. The design box and the rows that must be held

### 3.1 Fixed for every candidate

| Fixed at | Value | Why |
|---|---|---|
| Topology | two-stage Miller-compensated, NMOS input pair, PMOS common-source output, NMOS sink, no cascode | [0001](decision-records/0001-topology-and-cl.md); a change is a topology record, not a sizing record |
| Device flavors | `nfet_03v3` / `pfet_03v3` only, 3.3 V primary | `CLAUDE.md` (no flavor mixing without a record) |
| Ports, load, bias | `vdd`, `vss`, `vinp`, `vinn`, `vout`, `ibias`; CL = 2 pF [DR-1]; external `Ibias` = 10 µA | the committed interface every record and the layout assume |
| Supply and grid | 2.97–3.63 V; 5 MOS corners × −40 / 27 / 125 °C × 3 supplies = 45 points; typical passives | `spec/target-spec.md` §1 |
| Bias currents | the drawn mirror ratios (1 : 1 : 6) and the 10 µA reference unchanged | the power row: 310.98 µW worst against ≤ 350 µW leaves +12.6 % of supply current at the worst point |

Free for the study: the geometry of the matched groups (M1–M4); the
geometry the second stage needs to keep its current and the systematic
balance when the mirror changes (M6, tied to M3 / M4 by
[`design/opamp_sizing.md`](../design/opamp_sizing.md) §3, §4); and the
compensation `RZ`, `CC`.

### 3.2 Rows a candidate must hold

"Held" means what its last column says, on the candidate's own records
made with the committed benches.

| Row | Bound | Status | Committed worst figure (the design of record) | Held means |
|---|---|---|---|---|
| Open-loop DC gain | ≥ 60 dB | **ratified** [DR-2] → [DR-3] | 93.79 dB ([record](../sim/gain-gbw-pm/records/20261018-215225-119ceb4.md)) | pass at 45/45 |
| GBW into CL = 2 pF | ≥ 10 MHz | **ratified** [DR-3] | 11.910 MHz; 10.726 MHz over the 405-cell passive study ([record](../sim/gain-gbw-pm/records/20261018-220338-119ceb4.md)) | pass at 45/45; the passive study too when `RZ` or `CC` changes |
| Phase margin | ≥ 60° | **ratified** [DR-3] | 71.99°; 64.47° over the passive study (same records) | as GBW |
| Slew rate | ≥ 10 V/µs | **ratified** [DR-3] | 15.50 V/µs; 14.25 V/µs over the passive study ([record](../sim/slew-swing-power/records/20261123-213924-a25bbbc.md)) | as GBW |
| Output swing | ≥ 2.3 Vpp | **ratified** [DR-2] → [DR-3] | 2.46 Vpp ([record](../sim/slew-swing-power/records/20261018-215237-119ceb4.md)) | pass at 45/45 |
| Quiescent power | ≤ 350 µW | **ratified** [DR-3] | 310.98 µW (same record) | pass at 45/45 |
| Input common-mode range | 1.20 V ≤ VCM ≤ 2.70 V, follower-biased | **proposed** [DR-5] | [1.185, 2.705] V; 1.20 V passes 45/45, smallest device margin +11.1 mV ([record](../sim/input-common-mode/records/20261102-223808-79ec73a.md)) | covered at 45/45, as [0005](decision-records/0005-input-common-mode-range-row.md) defines it |
| CMRR | ≥ 60 dB at the DC plateau and at 10 kHz, mismatch-inclusive | **proposed** [DR-6] | 82.71 / 82.65 dB linear 3σ ([record](../sim/cmrr-mc/records/20261018-185100-2cee40d.md)) | covered on a candidate claimed to close the gap, as [0006](decision-records/0006-cmrr-psrr-bounds.md) defines it |
| PSRR | ≥ 60 dB at DC and 1 kHz, ≥ 50 dB at 10 kHz, each rail, mismatch-inclusive | **proposed** [DR-6] | PSRR+ 93.71 / 83.28 / 63.59 dB; PSRR− 82.59 / 82.57 / 82.58 dB ([record](../sim/psrr-mc/records/20261102-164715-66ddda7.md)) | as CMRR |
| Input-referred offset | ≤ 0.5319 mV random 3σ | **ratified** [DR-12], by the operator's approval of PR #602 | 14.839 mV (§1) | **the target**, §6 |
| Input-referred noise | [TBD] | **open** [DR-3] residual (e1) | 62.90 µV rms, 100 Hz–1 MHz ([record](../sim/noise/records/20261018-215228-119ceb4.md)); 25.179–32.279 µV rms, 0.1–10 Hz ([finding note](../sim/noise/records/20261018-060933-afc17a1-dr0007-0p1-10hz.md) §1.2) | no bound exists to hold: the candidate's worst-point figure in each committed band is **not worse** than these |
| Area | [TBD] | **open** [DR-3] residual (e5) | core 88.98 × 25.48 µm, 0.002267 mm² ([`layout/opamp_two_stage/`](../layout/opamp_two_stage/README.md)) | no bound exists to hold: the candidate's drawn area is **reported** against the area stop of §3.3 |

The proposed rows are held because they are the proposal of record and the
study changes none of them. The two open rows are held as stated — noise by
non-regression, area by reporting — because a study cannot hold a bound that
does not exist; setting either bound is the spec process, not this study.

### 3.3 The area stop (a study parameter, not a spec bound)

Without an area limit the question of §2 has no negative answer: area can
always be added. The study therefore fixes one before any result: **a
candidate's total drawn MOS gate area (Σ W·L of M1–M7 and MB1; 187.2 µm²
today) stops at 0.05 mm²**, which is the smallest whole-block budget of
either consumer (`gf180-bandgap` < 0.05 mm²; `spec/target-spec.md`,
Consumers). An amplifier whose transistors alone fill its consumer's whole
block is not a sizing anyone could adopt, so the box ends there; below it
the study reports the price of each candidate and the area row stays open
for the operator. The operator may set a different stop before step S1
runs; this document's value stands otherwise and does not move afterwards.

## 4. Attributing σ among the matched groups

### 4.1 Nothing committed attributes it

The committed evidence measures one σ per PVT point for the whole amplifier.
The [`sim/offset-mc/`](../sim/offset-mc/README.md) audit calls the result
"consistent with a hand Pelgrom estimate (≈ 4 mV for the input pair plus
the mirror)"; that is an order-of-magnitude remark, not an attribution. No
committed record splits σ between the input pair, the mirror load and the
rest. The study measures that split first, because every sizing decision
depends on which group carries the variance.

### 4.2 The prior, by arithmetic (not a measurement)

The deck's mismatch model is Pelgrom-form and area-only
(`sm141064.ngspice`, section `fets_mm`, at the pinned `f6eeac7`): per device,
σ(ΔVth) = 0.7071 · `par_vth` / √(L_eff · W_eff) with L_eff = L − 0.15 µm
and W_eff = W + 0.1 µm, and the same form for the relative `u0` term with
`par_k`. `nfet_03v3` carries `par_vth` = 0.007148 V·µm and `par_k` =
0.007008 µm; `pfet_03v3` carries 0.00666 V·µm and 0.002833 µm. (The
`sim/offset-mc/` audit quotes the NMOS figures only.) A pair difference of
two independent devices is √2 × the single-device figure.

Referring each group to the input with the committed nominal operating
point ([`design/opamp_sizing.md`](../design/opamp_sizing.md) §7: `gm1` =
58.64 µS, `gm3` = 40.08 µS, stage-1 gain 229.1):

| Group | Drawn area per device | σ(ΔVth) of the pair | Referral to the input | Input-referred σ | Share of σ² |
|---|---|---|---|---|---|
| Input pair M1 / M2 | 3.6 µm² | 4.03 mV (+ 0.34 mV from the `u0` term) | 1 | **4.04 mV** | **80 %** |
| Mirror load M3 / M4 | 6 µm² | 2.92 mV (+ 0.11 mV) | `gm3/gm1` = 0.683 | **2.00 mV** | **20 %** |
| M5, M6, M7, MB1 | 12 to 72 µm² | — | common-mode to first order (M5, MB1); 1/A₁ (M6, M7) | < 5 µV each | < 0.1 % |
| **Total** | | | | **4.51 mV** | |

Against the measured grid RMS of 4.602 mV and the nominal 4.946 mV (the
worst of 45 noisy estimates, biased high), the prior is 2 % below the grid
RMS. It predicts that **the input pair carries about four fifths of the
variance and the mirror one fifth**, and that nothing else matters. By the
same law, with this split:

- pair alone, if the mirror term were zero: σ ≤ 0.1773 mV needs **520×** its
  drawn area, ≥ 1 870 µm² per input device;
- both groups scaled by one factor: **648×** — 2 330 µm² per input device
  and 3 890 µm² per mirror device, 12 440 µm² over the four devices;
- area allocated between the groups to least four-device area: 10 070 µm²
  over the four devices (3 070 each input device, 1 960 each mirror device).

Those four-device figures are not what the area stop of §3.3 counts. M6
shares the mirror's length and is 12 times its width
([`design/opamp_sizing.md`](../design/opamp_sizing.md) §3, §4), so M6's area
is 12 × one mirror device's, and the counted total is
2·A_pair + 14·A_mirror + 96 µm² (M5, M7, MB1 unchanged):

| Allocation | Each input / mirror device | Four matched devices | Counted total (§3.3) | Against the 50 000 µm² stop |
|---|---|---|---|---|
| Uniform factor | 2 330 / 3 890 µm² | 12 440 µm² | ≈ 59 200 µm² | **exceeds** |
| Least four-device area | 3 070 / 1 960 µm² | 10 070 µm² | ≈ 33 700 µm² | inside |
| Least counted area | 5 030 / 1 210 µm² | 12 490 µm² | ≈ 27 100 µm² | inside (54 %) |

The consumer's amplifier, whose allocation the limit adopts, draws 1 800
and 871.2 µm² per device ([`dr0007-offset-proposal.md`](dr0007-offset-proposal.md)
§2.1). This is arithmetic on deck parameters and one operating point; step
S1 replaces it with a measured split.

### 4.3 How the study measures it (step S1)

**Method.** Per-group Monte Carlo on the committed design, unchanged: the
same follower bench, base seed 45, N = 300, at typical / 27 °C / 3.30 V with
VCM = VDD/2 — the grid's worst point — with mismatch enabled for one group
at a time: the input pair (M1, M2) only; the mirror load (M3, M4) only; the
remaining devices (M5, M6, M7, MB1) only. The input-referred σ of each run
is that group's contribution; the shares are σ_group² / Σ σ_group².

**Mechanism and its controls.** The deck gates every device's mismatch with
one global `sw_stat_mismatch`, so a per-group switch has to be made in an
in-memory snapshot copy of the committed netlist — the mechanism the
existing M1-imbalance control already uses — never in the committed netlist
or the PDK. The study admits a mechanism only if two controls pass: **all
groups on** reproduces the retained nominal σ at the same seed within
sampling error, and **all groups off** gives σ = 0 exactly with the retained
deterministic offset.

**Cross-checks.** (i) The independent groups' variances should recombine in
quadrature: Σ σ_group² against σ_all²; the residual is reported, since the
`u0` term and the operating point make the referral mildly non-linear.
(ii) A linear-sensitivity check that does not depend on the switch: one
deterministic perturbation per matched device (the imbalance control's
method), referred through the device's `gm/ID`, combined with the deck's
per-device σ — it must agree with the Monte Carlo split within the Monte
Carlo's error (≈ 4 % of σ at N = 300, so ≈ 8 % of a share).
(iii) The prior of §4.2, to be confirmed or corrected, not assumed.

**Output.** The measured split with ± 2 standard errors, and the
referral ratio `gm3/gm1` at the measured operating point. **Not yet
authorized** (§8).

## 5. Sizing levers to evaluate

Every candidate is sized from committed gm/ID data
([`sim/gm-id-characterization/records/20260909-052956-79c6a45.md`](../sim/gm-id-characterization/records/20260909-052956-79c6a45.md)
and its corner files), per `CLAUDE.md`: where a candidate needs a point
outside that record's axes — the input pair sits at Vsb ≈ 0.64 V, the
record swept Vsb = 0 — a new gm/ID record is committed first (step S3a,
§8). No candidate is sized from an uncommitted number.

| Lever | What it changes | Term it moves (prior split) | Rows it stresses | Reach, by arithmetic |
|---|---|---|---|---|
| **A. Input-pair gate area** (M1 / M2) | W·L of the input pair | the pair term: 80 % of σ² | GBW and PM (`gm1`, and the pair's Cgd / Cdb at the mirror node and the first-stage output); slew through `CC` when `CC` is re-tuned; noise (improves); the ICMR low edge (improves: lower Vov); area | needs ≥ 520× on its own. Width alone at L = 1 µm lowers Vov and raises `gm1`; a change of `RZ` or `CC` is held over the passive study (§3.2), so the reach is taken from its worst figures: GBW = `gm1`/(2π·`CC`) may fall to 0.93× (10.726 MHz worst against ≥ 10 MHz) and rise by little before PM suffers against the fixed `p2 = gm6`/(2π·`CL`); `CC` may rise to 1.425× (14.25 V/µs worst against ≥ 10 V/µs). That boxes `gm1` to roughly 1.5× today's value at most, and so the pair's width to a small multiple. The rest must come from length, which fT boxes (1.09 GHz at L = 1 µm, 0.23 GHz at 2 µm in the committed record). To be measured, not assumed |
| **B. Mirror-load gate area** (M3 / M4) | W·L of the mirror load | the mirror term: 20 % of σ² | PM: the mirror node's capacitance grows at nearly fixed `gm3` (the current is frozen), so its pole falls with area; **M6 follows** — M3 / M4 share M6's length and the 1 : 12 width ratio sets the output-stage current ([`design/opamp_sizing.md`](../design/opamp_sizing.md) §3, §4), so M6's area and Cgs grow with the mirror; the systematic-offset balance ties M6 / M4 to M7 / M5; area | the term it moves is one fifth of σ²: removing it entirely would cut σ by only 10 % |
| **C. Referral ratio `gm3/gm1`** | mirror at higher overdrive, pair at lower | multiplies the mirror term | headroom at the mirror nodes; the pair's fT and its Vth / temperature sensitivity near subthreshold; the systematic balance | at the incumbent amplifier's ratio (0.283, [`dr0007-offset-proposal.md`](dr0007-offset-proposal.md) §2.1) σ falls 8 %, i.e. ≤ 16 % of the area — a secondary lever |
| **D. Channel length of the pair** | L = 1 → 2 µm | none directly (Pelgrom is on W·L); intrinsic gain up, fT down | gain (helps), PM (fT), area | bounded by fT; covered by the committed record's L = 2 µm rows |
| **E. Compensation re-tune** (`RZ`, `CC`) | the zero and the dominant pole with the new `gm1` | none | slew (`I_tail/CC`), GBW, PM; the passive-corner studies | follows levers A–C; its cost is paid in slew and GBW margin |
| **Not levers** | `Ibias` and the mirror ratios; device flavors; topology; CL; ports | — | — | frozen by §3.1 (the power row leaves +12.6 % of current) |

**What the arithmetic says, labelled as expectation.** The pair must grow by
two orders of magnitude in area; its growth is boxed by the speed rows; the
mirror's is boxed by PM and drags the output device; and the mirror term at
its drawn area is, by the prior, more than ten times the limit's σ on its
own. The sibling's study found its ratified phase-margin row failing at the
first mirror enlargement, but its split is **the inverse of this prior**:
DR-011 measured 86 % of σ² in the PMOS mirror and 14 % in the input pair,
against 20 % and 80 % predicted here. This plan puts the divergence down to
that block's short-channel PMOS group (L = 0.3 µm, against L = 1 µm here);
it has not re-derived the sibling's split. The sibling's phase-margin result
is therefore weak guidance for this block, and S1 measures which split holds
here. On the arithmetic above the study **expects** the second
conclusion of §6. That expectation is not evidence, and the rule of §6
does not use it: it is written so that either conclusion follows from
measurement alone.

## 6. The decision rule (pre-registered)

Fixed here, before any result. Step S0 commits it and the area stop before
S1 runs, and the candidate list before S4 runs.

### 6.1 The statistic

Random 3σ = 3 × the sample σ (n − 1), N = 300, base seed 45, per point,
**worst over the 45 points**, at each measured VCM (§7.1). The worst of 45
estimates at N = 300 is biased high by a few per cent; the study does not
correct it, which is the conservative side. No design margin is added to
or subtracted from the limit. Runs at N = 100 guide the study and never
decide a conclusion: they can trigger an N = 300 run, not replace one. Every
value §6.2 (1) or §6.5 (2) is judged on, at VDD/2, at 1.20 V and at each
swept VCM, is taken at N = 300.

### 6.2 A candidate *closes the gap* if and only if

1. its worst random 3σ is ≤ 0.5319 mV over the 45 points at VCM = VDD/2,
   **and** at VCM = 1.20 V over the 45 points, **and** at every VCM of the
   nominal-point sweep (§7.1), all at N = 300 (§6.1);
2. every **ratified** row of §3.2 passes at 45/45 on its own records, with
   the passive-corner studies passing when `RZ` or `CC` changed;
3. the **proposed** rows of §3.2 are covered as their records define;
4. noise is not worse than the committed worst-point figures in either
   committed band;
5. its total drawn gate area is within the area stop;
6. it stays inside §3.1.

### 6.3 Candidates, by role (at most four, plus one bisection)

| Role | Definition | Chosen by |
|---|---|---|
| **R** | the reference: the committed sizing, unchanged | — |
| **T** | the target: the sizing of least **counted** total gate area (§3.3: M1–M7 and MB1, so M6 following the mirror is included) that S1's measured split and the Pelgrom law predict to bring the worst-point random 3σ to ≤ 0.5319 mV at VCM = VDD/2 (the prior of §4.2 puts it near 27 100 µm² counted, 12 500 µm² of it in the four matched devices). S3 states T's counted total against the area stop | S3, before S4 |
| **L** | the row-limited candidate: the largest matched area on the scaling path from R toward T that S3's arithmetic predicts to pass every **ratified** row at all 45 points | S3, before S4 |
| **G** | the referral variant: L's matched area or less, with lever C applied, to measure what the referral ratio buys | S3, before S4 |
| **L′** | one bisection between L and T | S6, only under §6.5 |

### 6.4 The study concludes "sizing closes the gap" if and only if

L, G, L′ or T closes the gap under §6.2. The least-area candidate that does
is reported, with its measured σ at each VCM and its area.

### 6.5 The study concludes "a technique record is needed" if and only if

1. **The row-limited point is established.** Of R, L and G, the one with
   the most matched area that satisfies §6.2 (2), (3), (5) and (6) in steps
   S5 and S8 is the study's row-limited candidate, called L below. If
   neither L nor G satisfies them, L is R, and S2 with the retained grid is
   its S6.
2. **L does not close the gap**: L's measured worst random 3σ exceeds
   0.5319 mV at a measured VCM, on an N = 300 run (S6).
3. **Every larger candidate fails**: T — and L′ if run — fails at least one
   held row at a measured point, or exceeds the area stop.
4. **The law holds on the path**: in S4 each candidate's measured σ is
   within ± 2 standard errors of the value S1's split and the Pelgrom law
   predict, so that σ falls with area along the path and no unmeasured
   sizing smaller than L can be better than L.

**L′ is run only if** the Pelgrom arithmetic says the area between L and T
is enough to bring σ from L's measured value to ≤ 0.1773 mV; when it is
not, a bisection cannot change the outcome and condition 3 holds for T
alone. If L′ is run, it takes L's place in conditions 1 and 2 when it
satisfies them.

### 6.6 Otherwise the study is undecided

A stop rule fires (§8), the law fails condition 4, or a measurement
contradicts the ordering of the candidates: the study records the evidence
and re-plans. **No conclusion is chosen**, and the gap stays routed as
[0012](decision-records/0012-offset-limit.md) §6 routes it today.

### 6.7 The limit

It is 0.5319 mV before, during and after the study, in §6.4, in §6.5 and in
§6.6. Neither conclusion moves it, and the study proposes no change to
`spec/target-spec.md`.

## 7. The consumers' operating points

The limit covers 1.20 V ≤ VCM ≤ 2.70 V. The evidence covers VCM = VDD/2.
Neither consumer operates there.

### 7.1 VCM = 1.20 V — the `gf180-ldo` point, inside the limit, unmeasured

- **State.** With mismatch off the explicit 1.20 V sample passes at all 45
  points, 15 mV above the common lower edge, with a smallest device margin
  of +11.1 mV (M5, ss / −40 °C / 2.97 V) — of the same order as this
  block's mismatch σ. **Offset with mismatch on at 1.20 V is unmeasured**
  (O3 of the finding note; [0007](decision-records/0007-noise-offset-requirement-basis.md)
  §5 Stage 1). Compliance there is unknown.
- **What the study does (step S2, on the committed design).** DR-0007 §5
  Stage 1 as written: 45 points × VCM = 1.20 V × N = 100 = 4 500 units,
  base seed 45 (paired with the retained grid), escalating to N = 300 only
  on points whose σ differs from the matching VDD/2 σ by more than the
  N = 100 sampling error (≈ 7 %). It adds a nominal-point VCM sweep (VCM
  1.20 to 2.70 V in nine steps, N = 100) so that the shape of σ against
  VCM is measured once rather than assumed: the pair term should be flat
  in VCM and the mirror's referral should drift with the body effect, by
  the prior. A VCM whose σ exceeds the VDD/2 value by more than the
  sampling error is added to the 45-point escalation.
- **Stop rule, read first.** More than 1 % invalid units at any point stops
  S2 and is reported. The expected invalid mode is the tail device leaving
  saturation in the mismatch tail at ss / −40 °C / 2.97 V, where the
  margin is thinnest.
- **In the rule.** S2 is on the committed design and its N = 100 points
  decide nothing: they characterise σ against VCM and trigger the
  escalation. §6.2 (1) requires the limit at 1.20 V and at every swept VCM,
  judged at N = 300 (§6.1, step S6); a candidate whose S6 run at 1.20 V trips the stop rule fails the
  ICMR row. A resized pair at lower overdrive moves the low edge down, so
  a candidate is expected to hold 1.20 V with more margin than the
  committed design — expected, and measured in S5.

### 7.2 VCM ≈ 0.705 V — the `gf180-bandgap` point, below the limit's range

- **State.** The consumer's answer is nominal only and on its earlier core:
  0.704787 V and 0.704621 V at tt / 27 °C / 3.30 V (Q6), unreported over
  PVT. It lies below every passing interval of the ICMR record — the
  lowest passing sample anywhere is 0.925 V (ff / 125 °C / 2.97 V); the
  other corners' low endpoints are typical 1.055 V, fs 0.965 V, sf
  1.145 V, ss 1.185 V — and below the limit's own scope (1.20–2.70 V).
  **This block has no valid operating point there as drawn**, and the
  16.13 V/V transfer was measured on the consumer's earlier core. The
  limit adopts that slot's allocation; meeting the limit here would not
  show the block fits the slot.
- **Why the study cannot support it.** The low edge is set by the input
  pair's polarity: VCM ≥ VGS,pair + Vdsat,tail. From the committed nominal
  operating point, Vth0 of `nfet_03v3` is ≈ 0.67 V at Vsb = 0 and the tail's
  |Vdsat| ≈ 0.20 V, so an NMOS input pair cannot go below ≈ 0.87 V at
  typical even at zero overdrive, and higher once the body effect at the
  tail node is counted (the measured typical endpoint is 1.055 V); at
  −40 °C and ss it is higher still. A lower-overdrive pair moves each
  corner's endpoint down by at most its present 109 mV. The measured low
  endpoints exceed 0.705 V by 0.22 V (ff, the lowest) to 0.48 V (ss, which
  sets the common edge), so that leaves at least 0.11 V short at the most
  favourable corner and 0.37 V at the worst: 0.705 V is not a sizing
  problem of this topology.
  No candidate of §6.3 is measured there, and none could be.
- **What would be needed.** One of:
  1. **An input-stage change in this block** — a PMOS input pair on an NMOS
     tail, or a complementary input pair. It reverses the polarity decision
     of [0001](decision-records/0001-topology-and-cl.md), so it is a
     topology record with its own evidence; it would not hold the proposed
     1.20–2.70 V range as written (a PMOS pair's upper edge would fall),
     and it invalidates every committed record and the layout. The nearest
     precedent is the roadmap's *Not planned* entry for an input-stage
     re-size at a 0.6 V common mode (operator ruling on #295), which
     concerned `gf180-buck`, not this slot; this plan presumes nothing from
     it either way.
  2. **A changed slot requirement at the consumer** — its amplifier common
     mode raised into this block's range. A consumer has done this before:
     `gf180-buck` raised its error-amplifier common mode from 0.6 V to
     1.50 V (gf180-buck#131 / PR #132; [`sim/buck-load-gbw-pm/`](../sim/buck-load-gbw-pm/README.md)).
     It is decided on the consumer's tracker.
  3. **A different amplifier for that slot.** The consumer keeps its own.

  None is chosen here.
- **Left open.** O4 (a valid operating point near 0.705 V, or a changed
  slot requirement); O2 below; and the choice among 1–3, which belongs to
  the operator and the consumer. The study's results at VCM = VDD/2 and
  1.20 V are inputs to option 2: they say what σ this block offers at a
  common mode it can hold.

### 7.3 The transfer on the consumer's current core (O2)

The limit was derived as `A_off / G_off` with `G_off` = 16.13 V/V, the mean
over 81 corners **on the consumer's earlier core**; because the consumer
built `A_off` with the same mean, the limit equals the consumer's own
input-referred figure and stands without re-measuring the transfer
([0012](decision-records/0012-offset-limit.md) §3.2). Two things still
need it on the **current** core, and both are the consumer's to measure on
its own tracker:

- the DC offset-to-VREF sensitivity per corner, `dVref/dVos` — for any
  statement of this block's offset *at VREF*, and for the limit itself if
  the consumer ever restates its line as a per-corner ceiling;
- the amplifier common mode per PVT point (`sns1`, `sns2`) on the current
  core — which may differ from the historical 0.705 V, and decides whether
  §7.2 applies as written.

The study's conclusions (§6) are made **at this block's input**, at the
common modes it can hold. They are not, and do not claim to be, a
slot-compatibility statement for `gf180-bandgap`.

### 7.4 Consumer renegotiation (O7) — open, not chosen

The ruling of 2026-12-24 keeps the bandgap's allocation as the target.
Renegotiation — a revised slot allocation, or a per-corner ceiling at
VREF — stays the other route that [0007](decision-records/0007-noise-offset-requirement-basis.md)
§4 rule 5 names, and **this plan does not choose it**. It could be reopened
by a later operator decision, on the consumer's tracker. If the study ends
in §6.5, its measured evidence is what such a decision, or a technique
study, would cite.

## 8. Steps and estimated costs — every simulation step is **not yet authorized**

Ordering is cheapest-decides-first. A candidate that fails a held row in an
early step is not advanced to a later one. Units are ngspice Monte Carlo or
corner units as the benches count them; "requests" are `klt sim`
submissions. Wall time and Spot cost are **unknown until a pre-submit
estimate is produced** (DR-0007 §5 names the latter a named unknown); the
only figures on record are 13 500 offset units at 3 688 s unsharded and
4 824 s over 3 sharded jobs, ≈ 1 600 s ± 50 % scaled for 4 500 units,
≈ 0.76 s/unit for the CMRR mismatch bench and ≈ 1.6–2 s/unit for the PSRR
one.

| Step | What | Requests | Units | Authorization |
|---|---|---|---|---|
| **S0** | Offline. Pin the baseline (the grid record and its re-mint at the current pin). Commit the **pre-registration** before S1 runs: this rule (§6), the area stop (§3.3), the stop rules below and the S1 mechanism as chosen, which S1's controls must then validate; after S1 and before S4, the candidate list with every geometry, `RZ` and `CC`. A later change to any of them is a new commit that says what was known when it was made | 0 | 0 | none needed |
| **S1** | **Attribution** on the committed design (§4.3), typical / 27 °C / 3.30 V, VCM = VDD/2, seed 45, N = 300: pair only 300; mirror only 300; rest only 300; all-on control 300; all-off control 40; sensitivity cross-check 16 deterministic units | ≈ 6 | **1 256** | **not yet authorized** |
| **S2** | **VCM = 1.20 V with mismatch on**, committed design (§7.1; DR-0007 §5 Stage 1): 45 × N = 100 = 4 500; two controls at the nominal point 80; nominal-point VCM sweep, 9 VCM × N = 100 = 900. Escalation to N = 300 on flagged points: ≤ 9 000 | ≈ 4 (+ escalation) | **5 480**, ≤ 14 480 | **not yet authorized** |
| **S3** | Offline sizing of T, L, G from S1's split and committed gm/ID data, with the predicted rows of §5. **S3a**, only if a candidate needs gm/ID off the committed axes: a Vsb-axis record (`nfet_03v3`, L ∈ {1, 2} µm, Vsb ∈ {0, 0.2, 0.4, 0.6} V, the record's 15 PVT points) | 0 (S3a: 1) | 0 (S3a: **120 sweeps**) | S3 none needed — it commits candidate geometries as study snapshots under `sim/`, and nothing in `design/` changes; **S3a not yet authorized** |
| **S4** | **Exploratory MC**, one point (typical / 27 °C / 3.30 V, VCM = VDD/2), N = 100, R + T + L + G; before it, per candidate, one deterministic operating-point unit and one 1.20 V low-edge unit at ss / −40 °C / 2.97 V, and gain / GBW / PM at the three binding points | ≈ 2 | **400 + 20** | **not yet authorized** |
| **S5** | **Held rows, cheap first**, per candidate advanced: gain / GBW / PM 45 (after `RZ` / `CC` probes at the nominal and binding points, ≈ 6 units); slew / swing / power 45; noise 45; ICMR sweep ≈ 6 165 samples × 2 excitations ≈ 12 330; CMRR 2 × 45; PSRR 3 × 45 | ≈ 8 | **≈ 12 700 per candidate** | **not yet authorized** |
| **S6** | **The decisive statistic**, on L (or L′), and on any candidate claimed to close the gap: N = 300 at the grid's worst point 300; VCM = VDD/2 grid 45 × 300 = 13 500; mismatch-off systematic control over the 45 points 45 (reported separately, O5). Then, by the VDD/2 result: **within the limit** (a candidate that can close), the VCM = 1.20 V grid 45 × N = 300 = 13 500 and the nominal-point VCM sweep 9 × N = 300 = 2 700; **over the limit** (it cannot close), the same at N = 100 as characterisation only, 4 500 with escalation ≤ 9 000, and 900 | ≈ 6 | **30 045** if within; **19 245**, ≤ 28 245 if over; per candidate | **not yet authorized** |
| **S7** | Mismatch-inclusive CMRR and PSRR on a candidate claimed to close the gap (proposed rows): 5 corners × N = 300 each | 2 | **3 000** | **not yet authorized** |
| **S8** | Passive-corner studies on a candidate whose `RZ` or `CC` changed: gain / GBW / PM 405 cells; slew 405; swing 135 | ≈ 3 | **945** | **not yet authorized** |

**Scale.** Either conclusion costs S1, S2, S4, S5 on T, L and G, and S6
and S8 on one candidate: ≈ 65 000 units, ≤ 84 000 with escalation, when
that candidate is over the limit at VDD/2. A candidate claimed to close the
gap runs S6 at 30 045 units and adds S7 (3 000): ≤ 89 000 in all, with S2
escalation. Each further candidate carried through S6 adds ≈ 19 000, or
≈ 30 000 if it is within the limit at VDD/2. The retained offset grid is
13 500 units.

**Stop rules** (DR-0007 §5's, restated, plus the study's): stop and report
if any point has more than 1 % invalid units; if an integrity check fails;
if wall time exceeds 2× the pre-submit estimate; if the fleet refuses the
runner-version gate without the documented `warn` path; if S1's all-on or
all-off control fails; if S4's measured σ is outside ± 2 standard errors of
the prediction for any candidate (§6.5 condition 4 then fails: undecided,
re-plan). Every failed or invalid unit is kept and counted.

**Executor** (DR-0007 §5; host rules): `klt sim` with
`KLT_SIM_BACKEND=batch`, `--wait-for-capacity 600`, at most
`--batch-submit-retries 10` and two full re-submits of a request; no
hand-launched `ngspice` grid; a failed submit is reported, never run
locally. Each step's authorization cites the ruling of 2026-12-24, this
plan, and that step's pre-submit estimate.

**Evidence.** New append-only records under `sim/` (a new experiment
directory with `records/`, `corners/`, `netlist-snapshots/`, as the other
benches); every candidate netlist is a new DUT and a snapshot; no committed
record, netlist or `design/` file is modified. Records land in the
characterization report only through its manifest, and only when a
superseding record cites them.

## 9. What each conclusion produces

- **"Sizing closes the gap" (§6.4).** A *proposed* superseding sizing record:
  a numbered decision record with the candidate's derivation, its records
  and the measured σ at each VCM, and a revised
  [`design/opamp_sizing.md`](../design/opamp_sizing.md), schematic and
  netlist. It goes through the two-key review and the operator's approval
  like any record; the layout is then re-worked and the post-layout
  verification (T1 item 7) repeated. **The study ratifies nothing**, and
  until that record is ratified the offset row reads as it reads today.
- **"A technique record is needed" (§6.5).** A record of the gap as a
  technique gap with the measured evidence — L's σ against the limit, the
  row T fails and where — following the sibling's pattern. The next step is
  a separately scoped technique study with its own plan and authorization,
  comparing offset trim, chopping, auto-zeroing and a consumer-side
  correction for residual σ at N ≥ 300 + corners, area, power, ripple and
  noise, and the held rows. Two of those carry a consumer dependency the
  study should know at the start: the limit is an **untrimmed**-budget
  allocation and the consumer budgets none for the trimmed case
  ([0012](decision-records/0012-offset-limit.md) §2, Q4), so a trimmed or
  consumer-corrected design changes which budget applies, and that is a
  consumer question (§7.4). None is evaluated or chosen here.
- **Undecided (§6.6).** A record of what was measured, what stopped, and a
  revised plan.

In all three: the limit stays at 0.5319 mV, consumer renegotiation stays
open and unchosen (§7.4), and the bandgap common mode stays open as §7.2
leaves it.

## 10. Limits of the study

- **Model-only mismatch.** The deck's mismatch is an area law on each
  device's drawn W and L; it has no placement, edge, well-proximity or
  stress term. The study measures the schematic's σ; layout-dependent
  mismatch is outside what it can show, and a candidate's layout would need
  its own evidence.
- **Schematic level.** Pre-layout, PDK models, typical passives for the DC
  offset (RZ and CC carry no DC current), MOS mismatch only.
- **Statistics.** N = 300 per point; the worst of 45 estimates is biased
  high and is not corrected; tails beyond 3σ are not demonstrated.
- **Common mode.** Three VCM coverages — VDD/2 over the grid, 1.20 V over
  the grid, nine VCMs at one PVT point — against a limit that covers
  1.20–2.70 V at every PVT point. Between the swept points compliance is
  interpolated from a measured trend, not measured.
- **Not a slot statement.** Nothing in the study says the block fits
  `gf180-bandgap`'s slot (§7.2, §7.3) or `gf180-ldo`'s (no ceiling
  allocated, O1).
- **No area verdict.** The area stop is a study parameter. Whether a
  closing candidate's area is acceptable is the area row's decision, which
  is open.

## Sources

This repository at `0028d7aa`: [0001](decision-records/0001-topology-and-cl.md),
[0002](decision-records/0002-performance-target-bounds.md),
[0005](decision-records/0005-input-common-mode-range-row.md),
[0006](decision-records/0006-cmrr-psrr-bounds.md),
[0007](decision-records/0007-noise-offset-requirement-basis.md) §§4–5,
[0012](decision-records/0012-offset-limit.md);
[`target-spec.md`](target-spec.md) §1, §2 and Consumers;
[`dr0007-offset-proposal.md`](dr0007-offset-proposal.md) §§2–4;
[`design/opamp_sizing.md`](../design/opamp_sizing.md) §§3–8;
[`sim/offset-mc/README.md`](../sim/offset-mc/README.md) (the deck audit);
grid record `sim/offset-mc/records/20261010-185141-e4be1ac.md` and its
re-mint `20261102-180605-ce516ce.md`; the Stage 0 note and its tables;
ICMR record `sim/input-common-mode/records/20261102-223808-79ec73a.md`;
the DR-0007 finding note §1.2, §3, §5; the gm/ID record
`sim/gm-id-characterization/records/20260909-052956-79c6a45.md`;
[`sim/buck-load-gbw-pm/README.md`](../sim/buck-load-gbw-pm/README.md);
[`ROADMAP.md`](../ROADMAP.md).

The PDK at the pinned `f6eeac7`, read-only: `libs.tech/ngspice/sm141064.ngspice`,
sections `typical` and `fets_mm` (the mismatch parameters quoted in §4.2).

Sibling, read-only: `sky130-opamp` DR-011 at `0ae91577ef65` (method).

Operator: the ruling of 2026-12-24 on PR #602 (link in the header); PR
#602's approval and merge.
