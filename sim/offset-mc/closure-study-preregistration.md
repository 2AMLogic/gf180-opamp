# Offset closure study — pre-registration (step S0, issue #652)

- **Plan**: [`spec/offset-closure-plan.md`](../../spec/offset-closure-plan.md) at commit
  `d4174dd80a121d79d0da8e573ba41f753acd9b31` (SHA-256 of the file
  `29c4e393f8d1226f15e09e1d33257a5258a54d8f22296072d8d1556cc9bf86e4`).
- **Date**: 2027-01-02, before any S1 run. No per-group σ has been measured.
- **Authorization: none for simulation.** S0 needs none (plan §8). S1 and every later
  simulation step is **not authorized** by this file or by the plan. S1 needs its own
  authorization citing the operator's ruling of 2026-12-24, the plan and the estimate in §6.
- A later change to anything below is a new commit that says what was known when it was made.

## 1. Baseline

| Record | SHA-256 |
|---|---|
| `sim/offset-mc/records/20261010-185141-e4be1ac.md` | `6d7f3da43d4c3c7a363d95931c52bf4b46b63635c6eb64dc9792cf7dfebec817` |
| `sim/offset-mc/records/20261102-180605-ce516ce.md` | `afa9af8e82f9ab8212e169fe800d44edf40e6423e0ece568687b5b6f1c246fef` |

The second is the first's re-mint at the `sim/harness.py` PDK pin
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. Both give σ = 4.946 mV (3σ 14.839 mV) at
typical / 27 °C / 3.30 V, VCM = 1.65 V, N = 300, base seed 45. That is total spread; neither
attributes it to a device group.

## 2. Mechanism chosen for S1

Isolation is feasible from an in-memory DUT copy; the PDK and the committed netlist stay as they are.

The deck's `nfet_03v3` and `pfet_03v3` subcircuits (`sm141064.ngspice`, section `fets_mm`) read the
global `sw_stat_mismatch` by name: `delvto='mis_vth*sw_stat_mismatch'`,
`mulu0='1-mis_k*sw_stat_mismatch'`. ngspice looks a name up through the calling scopes, innermost
first. The copy therefore calls each MOSFET through a wrapper that sets its own `sw_stat_mismatch`
to 1 or 0 and passes the geometry on unchanged. The testbench is the committed one, global switch on.

| Selection | Mismatch on | N |
|---|---|---|
| pair | M1, M2 | 300 |
| mirror | M3, M4 | 300 |
| rest | M5, M6, M7, MB1 | 300 |
| all-on (control) | all eight | 300 |
| all-off (control) | none | 40 |

Both controls go through the wrapper, so they test it; they are not the existing benches renamed.

**Checked offline.** ngspice 47 and 42 were made to read and expand each bench and print the device
cards, with no analysis run. Each selection gives nonzero `delvto` and non-unity `mulu0` on exactly
its devices. Every parameter of every card is equal between all-on and the existing switch-on bench,
and between all-off and the existing switch-off bench. At one seed an enabled device keeps the draw
it has in all-on. This shows what is simulated, not what σ results; S1's controls decide that.

## 3. Control thresholds (plan §4.3)

The mechanism is admitted only if both pass. If either fails, S1 stops and is reported (§5 below).

1. **All-on**: sample σ (n − 1, N = 300) within **4.374 to 5.519 mV**. That is the retained
   4.946 mV ± 2 standard errors of a difference of two N = 300 estimates,
   2 · √2 / √(2 · 299) = 11.6 %. Both have sampling error, because their draws differ: `klt` derives
   sample seeds from the base seed *and* the corner's position in the request.
2. **All-off**: σ = 0 exactly (all 40 `vos_v` values equal), and that value within 0.0001 mV of
   **−0.0144142 mV**.

The records hold two mismatch-off offsets. −0.0144142 mV is the retained 40-sample fleet control,
at ngspice's default binning by total W. The −0.003 mV quoted in the plan is a local single unit, and is
consistent with what `design/opamp_sizing.md` gives for `set wnflag=1` binning. S1 runs on the fleet, so
the fleet value is the reference, and the tolerance tells the two apart.

**Reported, not a gate.** S1's one-corner request gets the same sample seeds as the typical corner of
`20261018-130136-fbdbf60` (σ = 4.902 mV). The all-on samples are compared with those one by one.

## 4. Area stop (plan §3.3, verbatim)

The value in force is 0.05 mm² of counted gate area, unless the operator sets another before S1 runs.

```markdown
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
```

## 5. Decision rule and stop rules (plan §6.1–6.7 and §8, verbatim)

```markdown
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
```

```markdown
**Stop rules** (DR-0007 §5's, restated, plus the study's): stop and report
if any point has more than 1 % invalid units; if an integrity check fails;
if wall time exceeds 2× the pre-submit estimate; if the fleet refuses the
runner-version gate without the documented `warn` path; if S1's all-on or
all-off control fails; if S4's measured σ is outside ± 2 standard errors of
the prediction for any candidate (§6.5 condition 4 then fails: undecided,
re-plan). Every failed or invalid unit is kept and counted.
```

**Candidate list**: not in this file. As plan §8 specifies, it is committed after S1 and before S4,
with every geometry, `RZ` and `CC`.

## 6. S1 requests and pre-submit estimate

Six `klt sim` requests, 1 256 units: 4 × 300 + 40 Monte Carlo units (typical / 27 °C / 3.30 V,
VCM = 1.65 V, seed 45, `vary: mismatch`) and one deck list of 16 deterministic units.

**Sensitivity units.** The plan gives the count, not the make-up. Fixed here: each of the eight
MOSFETs, one at a time, with W + 10 % and W − 10 %, mismatch off and no wrapper. No step crosses a
model bin edge. With s = [Vos(+10 %) − Vos(−10 %)] / 0.2 and the nominal `gm/ID` printed by
`design/check_dc_op.py`, a device contributes σ² = s² · [(gm/ID)² · σ(Vth)² + σ(u0)²], using the
deck's per-device σ. These decks take the model library from the worker's `$PDK_ROOT`; S1 must confirm
that it is the pinned revision before using them.

**Wall time**: **607–934 s**, or 10 to 16 minutes, with the requests run one after another.

| Case | Rate, from plan §8 | 1 256 units | + 6 requests × 44 s | Total |
|---|---|---|---|---|
| Low | 3 688 s / 13 500 = 0.273 s/unit | 343 s | 264 s | 607 s |
| Middle | 1 600 s / 4 500 = 0.356 s/unit | 447 s | 264 s | 711 s |
| High | middle + 50 % = 0.533 s/unit | 670 s | 264 s | 934 s |

- The 44 s is client wall time minus job time in `20261018-130136-fbdbf60` (489 s − 445 s).
- The 16 deck units are charged at the Monte Carlo rate; a deck list may get fewer workers.
- Waiting for fleet capacity is excluded. At `capacity_wait_s` 600 it can add up to 3 600 s.
- The 2× wall-time stop rule is applied to the middle figure: stop above 1 421 s, waits excluded.

**Spot cost basis**: instance-hours × the Spot price. One instance per request for the whole wall time
is 0.17 to 0.26 instance-hours. **No dollar figure is given**, because these inputs are missing:

- the Spot price per hour for the instance type and zone at submission (not recorded in this repo);
- the instance type the fleet will pick (the offset records show `m6i`, `m7i` and `c7i` `.4xlarge`, and `c7i.8xlarge`);
- billed boot and shutdown time outside the client's wall time, and storage and transfer charges;
- the rate of Spot reclaims, each of which repeats a job.
