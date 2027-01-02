# 0013: Amplifier-side requirement for the gf180-buck type-III compensation load at the consumer's nominal plant, derived from Stage B (issue #295)

- **Status**: **proposed — not ratified.** This is the later record
  [0008](0008-buck-compensation-load-gbw-pm-row.md) §§5–7 call for. It
  derives what the consumer's loop needs from this amplifier in the
  consumer's load, **at the consumer's nominal plant only** (§3). The
  consumer's row R13 also asks for the margins at external-part tolerance
  corners; nothing here is sufficient for that, and it is an open item
  (§3.7, §6). The record reports the committed Stage B evidence against it
  (§4) and, because that comparison is not met at every PVT point, applies
  [0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 3: it names a
  candidate re-size and the ratified rows it would re-open (§5). It changes
  no row, bound, tag or condition of `spec/target-spec.md`, no circuit, no
  committed evidence and no consumer file. The ratified 2 pF targets stay
  GBW ≥ 10 MHz and PM ≥ 60°. It ran no simulation and authorizes none: no
  `klt sim` run, no fleet submission, no Stage C work. Under the
  ratification-via-PR policy
  ([2AMLogic/2am#357](https://github.com/2AMLogic/2am/issues/357)) the
  ratification act is the operator's approval of the PR that carries this
  record. A merged copy without that approval is still a proposal (§6).
- **Date**: 2027-01-01. **Build base**: `9cc17d3f` (`origin/main`).
- **Decided by**: Builder agent, issue #295. Operator rulings carried, none
  of which ratifies anything here:
  [r7-q29, 2026-11-06](https://github.com/2AMLogic/gf180-opamp/issues/295#issuecomment-6694963948)
  (preparation first, no number until simulated, any re-size back for
  ratification);
  [2026-11-11](https://github.com/2AMLogic/gf180-opamp/issues/295#issuecomment-6809115560)
  (the consumer raises its common mode);
  [2026-12-20](https://github.com/2AMLogic/gf180-opamp/issues/295#issuecomment-7902483696)
  (Stage B approved).
- **Related**: #295; PR #307 ([0008](0008-buck-compensation-load-gbw-pm-row.md)),
  PR #312 and PR #316 (Stage A), PR #578 (Stage B);
  [0001](0001-topology-and-cl.md) (CL = 2 pF);
  [0003](0003-target-spec-ratification.md) (the GBW, PM, slew, swing, power
  and gain rows); [0009](0009-per-figure-passive-scope.md);
  [0012](0012-offset-limit.md) (the pattern followed: derive, report the gap,
  route, do not loosen); `2AMLogic/gf180-buck` #82, #131 and PR #132.
- **Claims made**: none measured. Every figure is either a simulated,
  pre-layout, schematic-level Stage B output quoted from the corrected
  record, or arithmetic on committed files done for this record (§3 and the
  appendix). The estimates of §5 are first-order arithmetic, not results.

## 1. Three things kept apart

The separation [0008](0008-buck-compensation-load-gbw-pm-row.md) §1 and §7
require.

| Step | What it is | State in this record |
|---|---|---|
| **Design-to requirement** | An amplifier-side limit derived from the consumer's criterion through its loop, by an explicit, unit-carrying argument | **Derived and proposed for the consumer's nominal plant only** (§3): the inner-loop crossing `f_x ≥ f_req(φ_x)`, which reads 659 kHz at the limiting corner's φ_x. It is not sufficient for R13 over its tolerance corners (§3.7). |
| **Ratification** | The operator's approval of the carrying PR | **Not given** (§6). |
| **Measured compliance** | PASS/FAIL of committed evidence against a ratified limit | **No verdict is issued.** Against the consumer criteria taken as assumptions, the committed design, in the consumer's nominal plant, meets them at 42 of 45 PVT points and misses gain margin at 3, by at most 0.35 dB (§4). An assumed criterion certifies neither compliance nor a successful redesign. |

## 2. Why this record may open, and its conditions

### 2.1 Exit criteria of [0008](0008-buck-compensation-load-gbw-pm-row.md) §7

| Criterion | State at build time | Source |
|---|---|---|
| C1–C4 answered or recorded "assumed" | All four recorded **assumed** (§2.3) | [corrected Stage B record](../../sim/buck-load-gbw-pm/records/20270101-193055-113250f.md), "C1–C4 status" |
| Stage A output committed | Two records. At VCM = 0.6 V the region check is a **finding**: input pair off, tail in triode. At the consumer's raised 1.50 V with Rbot = 50 kΩ it is **valid** | [`20261110-084324-e8a2a7b`](../../sim/buck-load-gbw-pm/records/20261110-084324-e8a2a7b.md) (PR #312); [`20261112-230854-c12a109`](../../sim/buck-load-gbw-pm/records/20261112-230854-c12a109.md) (PR #316) |
| Stage B approved by the operator | Approved at its pre-submit estimate | [ruling of 2026-12-20](https://github.com/2AMLogic/gf180-opamp/issues/295#issuecomment-7902483696) |
| Stage B output committed | 45 of 45 points valid, no stop rule hit. The corrected record supersedes [`20261222-203555-16ec880`](../../sim/buck-load-gbw-pm/records/20261222-203555-16ec880.md), whose nominal table repeated one sample; both use the same batch job | [`20270101-193055-113250f`](../../sim/buck-load-gbw-pm/records/20270101-193055-113250f.md) (PR #578) |

### 2.2 Conditions of every figure below

| Item | Value | Source |
|---|---|---|
| Load | The consumer's type-III network at its 1.50 V common mode: Rtop 10 kΩ, Rbot 50 kΩ, R3 204 Ω, C3 780 pF, R2 4.55 kΩ, C1 1.75 nF, C2 35.7 pF, ideal parts; the PWM-comparator input approximated by the gate of an `nfet_03v3` 8 µm / 1 µm | [`consumer_load_cm1p5.inc`](../../sim/buck-load-gbw-pm/testbench/consumer_load_cm1p5.inc) (`gf180-buck` PR #132, merge `003fe17f`) |
| Bias | VREF = FBN = 1.50 V; VC_bias = 1.40 V, repeated at ±0.15 V; buck output node 1.80 V; `ibias` 10 µA ideal | corrected record, "Grid" |
| PVT | 45 points: `typical, ff, ss, fs, sf` × −40 / 27 / 125 °C × 2.97 / 3.30 / 3.63 V | same |
| Passives | This block's RZ and CC at `res_typical` / `mimcap_typical`; the consumer's at their ideal, typical values. No passive corner of either side is in the evidence | same |
| Plant | The consumer's averaged model at one point, its P-T nominal; none of R13's tolerance corners is in the evidence: Vin 5 V, L 3.3 µH, DCR 0.1 Ω, winding 3 pF, Ceff 6 µF, ESR 5 mΩ, ESL 0.5 nH, package 0.05 Ω and 1 nH, ideal 0.25 A current-sink load, **Vramp 1.0 V p-p** (design-to) | [`consumer_buck_avg.spice`](../../sim/buck-load-gbw-pm/testbench/consumer_buck_avg.spice) (`gf180-buck` main `100ae786`, sha256-pinned) |
| Level | Schematic, pre-layout, no mismatch; gf180mcuD at open_pdks `f6eeac7`; ngspice-47 | corrected record |

### 2.3 C1–C4 are assumptions

None of [0008](0008-buck-compensation-load-gbw-pm-row.md) §3's four items
has been confirmed by the consumer. Each is carried as the corrected record
states it, and everything below is conditional on all four.

| # | Assumed | What rests on it here |
|---|---|---|
| C1 | The amplifier runs from the 3.3 V control rail, 2.97–3.63 V | The supply axis of the 45 points |
| C2 | VREF = FBN = 1.50 V in every mode | The common mode of every point; start-up is outside §3 |
| C3 | VC_bias = 1.40 V; the comparator input as the gate above; VC window 1.18–1.80 V; modulator gain as published (1.0 V ramp) | The load on VC and the plant gain. The consumer's own simulated ramp is 0.613 V p-p (§4.3) |
| C4 | The amplifier is graded against loop crossover 100–250 kHz, PM ≥ 45°, GM ≥ 10 dB, **at the consumer's nominal plant** | The criterion the whole of §3 inverts. A subset of R13, as follows |

**C4 as assumed here is a subset of the consumer's row.** The three limits
are those of `gf180-buck`
[R13](https://github.com/2AMLogic/gf180-buck/blob/100ae78656dc7ada9195010a297acdb2d2e77a2b/spec/target-spec.md#L145)
(target tier), which goes on: "Margins hold at the P-T tolerance corners
(L ±20 %, Ceff 4.7 – 12 µF, ESR 5 – 10 mΩ)". Its corner set, `C-full ×
tolerance corners`, also spans Vin 4.5–5.5 V. Stage B put the amplifier into
the nominal plant alone, so this record carries the limits at that plant and
leaves the tolerance clause out. §3.7 shows that the clause asks for much
more.

## 3. Derivation

No Stage B loop margin and no worst-corner value is an input to the contour
of §3.4, which is the requirement. Its inputs are C4, the committed load and
nominal plant, and the committed nominal response of the amplifier in the
load. Reading the contour at one corner takes that corner's φ_x from
Stage B, so the 659 kHz figure is an evaluation. The recorded margins are
consulted once, afterwards, to check the arithmetic (§4.2); that check sets
the allowance of §3.5 and nothing else. The appendix reproduces every
number.

### 3.1 Amplifier response and loop margins are different quantities

Stage B forms the consumer loop as `T = −Gc_real · Gvd`
([`loop_gain`](../../sim/buck-load-gbw-pm/run_stage_b.py)): `Gvd` is the
consumer's averaged plant and `Gc_real = v(vc)/v(vbuck)` is its compensator
with this amplifier in it. With `Gc_ideal = −Zf/Zi`, the ideal-op-amp
type-III transfer:

```
T(f) = T_ideal(f) · ρ(f)      T_ideal = −Gc_ideal · Gvd      ρ = Gc_real / Gc_ideal
```

- **ρ is the amplifier response**: complex and dimensionless, reported as
  dB and degrees. It is Stage B quantity 1. An ideal amplifier has ρ = 1.
- **Crossover, PM and GM are consumer loop margins**: properties of `T`,
  read with the consumer's own definitions
  ([`loop_metrics`](../../sim/buck-load-gbw-pm/run_stage_b.py)). C4 is
  stated on them, and they move with the consumer's plant and modulator as
  well as with this block.
- **`T_ideal` contains no amplifier.** It is closed form in the committed
  load and plant values. On the record's frequency grid it gives 149.972 kHz,
  62.36° and 30.05 dB, which is the record's own integrity check
  "consumer's published loop".

The amplifier enters the loop only through ρ, so C4 is a condition on ρ that
can be written down before any amplifier is simulated.

### 3.2 C4 restated on the amplifier response (exact)

Two curves follow from `T_ideal` alone: the **phase budget**
`φ_b(f) = 180° + ∠T_ideal(f)` and the **magnitude allowance**
`M(f) = −10 dB − |T_ideal(f)|`. Both are closed form, evaluated at each
frequency.

| f (kHz) | \|T_ideal\| (dB) | phase budget φ_b (°) | allowance M (dB) |
|---:|---:|---:|---:|
| 100 | +4.48 | 61.95 | −14.48 |
| 150 | −0.01 | 62.40 | −9.99 |
| 200 | −2.95 | 60.34 | −7.05 |
| 250 | −5.23 | 57.25 | −4.77 |
| 300 | −7.13 | 53.70 | −2.87 |
| 400 | −10.30 | 46.15 | +0.30 |
| 450 | −11.69 | 42.38 | +1.69 |
| 500 | −13.00 | 38.70 | +3.00 |
| 550 | −14.24 | 35.13 | +4.24 |
| 600 | −15.43 | 31.71 | +5.43 |
| 700 | −17.69 | 25.33 | +7.69 |
| 1000 | −23.83 | 10.21 | +13.83 |

C4 then reads, with no approximation:

- **Crossover 100–250 kHz.** The loop crosses where `|ρ| = 1/|T_ideal|`, so
  the magnitude error of ρ around crossover must stay between −4.48 dB and
  +5.23 dB.
- **PM ≥ 45°.** The lag of ρ at the crossover must not exceed
  `φ_b − 45°`: 17.4° at 150 kHz, 17.2° at 159 kHz.
- **GM ≥ 10 dB.** Wherever the lag of ρ reaches the budget (`∠T = −180°`),
  its magnitude must not exceed the allowance: `|ρ(f)| ≤ M(f)` in dB.

### 3.3 From ρ to the amplifier in its load

With the stimulus on `vbuck` the passive network gives
`v(fbn) = γ·v(vbuck) + β·v(vc)` and the amplifier returns
`v(vc) = −A·v(fbn)`. Eliminating `v(fbn)`, with `Gc_ideal = −γ/β` (the
record's "passive Gc_ideal" check), gives `ρ = A·β/(1 + A·β)`.

`A` is the amplifier's gain in that drive. Quantity 2 measures `Aol` with
the stimulus on `vinp`, where the network is driven from `VC` alone. With
the stimulus on `vbuck` the network also feeds current into `VC` through
`Zf`, and the amplifier absorbs it through its short-circuit
transconductance `K/s`. In terms of the measured `Aol`:

```
ρ = T_i / (1 + T_i) · (1 − s / (K · Zf))      T_i = Aol · β
```

`T_i` is the compensator's own inner loop: the amplifier's gain in the load
over the network's noise gain `1/β`. It is Stage B quantity 2 and the
hypothesis of [0008](0008-buck-compensation-load-gbw-pm-row.md) §2.2 item 2.
The second factor is the feed-forward correction.

`K = 3.3 × 10⁴ S/s` is one constant, fitted to the three nominal-point
values of the record's §3 table that it moves. It is a fit to the amplifier
response at the nominal point. No loop margin and no corner enters it.
[`design/opamp_sizing.md`](../../design/opamp_sizing.md) §7 gives
`gm1` = 58.64 µS and `gm6` = 505.55 µS; the two-stage relation
`K = gm1·gm6/(CC + C1)` would then need a first-stage node capacitance near
0.32 pF, which is not measured. `K` between 2.9 and 3.7 × 10⁴ moves the
contour of §3.4 by +2.9 / −2.3 kHz.

Check at the nominal point, typical / 27 °C / 3.30 V, from the committed
Stage A trace
[`ac_nominal.dat`](../../sim/buck-load-gbw-pm/corners/20261112-230854-c12a109/ac_nominal.dat),
which the Stage B batch reproduced to 3.9 × 10⁻¹⁰:

| Quantity | This record's arithmetic | Corrected Stage B record |
|---|---|---|
| ρ at 150 kHz | +0.40 dB, −2.8° | +0.38 dB, −2.8° |
| ρ at 1 MHz | −2.65 dB, −65.4° | −2.69 dB, −65.4° |
| ρ at 2 MHz | −7.28 dB, −69.5° | −7.39 dB, −69.7° |
| Loop crossover / PM / GM | 156.3 kHz / 59.29° / 12.04 dB | 156 kHz / 59.29° / 12.06 dB |

### 3.4 The requirement

**Which criterion binds.** The gain-margin condition does. The inner loop
crosses unity below about 1 MHz, so ρ peaks and lags on the way there, and
its lag meets the shrinking budget of §3.2 near 0.47–0.49 MHz. Everywhere on
the GM = 10 dB contour below, the loop still crosses at 158–159 kHz with a
phase margin of 57.8–58.5°, far inside the other two limits.

**The bound.** Take the committed nominal response and move it with two
scalars: gain × `g` and frequency axis × `s`, so `Aol(f) → g·Aol_nom(f/s)`
and `K → g·s·K`. §4.2 checks that these two describe each of the 45 points.
For each `s`, solve `g` for GM = 10.00 dB. Each solution is a point on the
C4 boundary, expressed in the two amplifier-side numbers Stage B §2
tabulates at every point: the inner-loop crossing `f_x` (first downward
`|T_i| = 1`) and the inner-loop phase margin there,
`φ_x = 180° + ∠T_i(f_x)`.

| `s` | `g` | φ_x (°) | **f_req (kHz)** | loaded Aol 0 dB (MHz) | loop phase crossover (kHz) | ρ there | T_i there (dB) |
|---:|---:|---:|---:|---:|---:|---|---:|
| 0.700 | 1.145 | 55.3 | **665.0** | 3.651 | 489 | +2.74 dB, −39.4° | +4.21 |
| 0.750 | 1.048 | 56.1 | **659.9** | 3.717 | 486 | +2.65 dB, −39.7° | +4.18 |
| 0.781 | 0.996 | 56.6 | **656.9** | 3.757 | 484 | +2.61 dB, −39.8° | +4.16 |
| 0.850 | 0.896 | 57.4 | **651.0** | 3.844 | 481 | +2.52 dB, −40.1° | +4.12 |
| 0.900 | 0.835 | 58.0 | **647.1** | 3.906 | 479 | +2.46 dB, −40.2° | +4.09 |
| 1.000 | 0.736 | 58.9 | **640.5** | 4.024 | 475 | +2.37 dB, −40.5° | +4.05 |
| 1.100 | 0.657 | 59.6 | **635.1** | 4.134 | 472 | +2.29 dB, −40.7° | +4.01 |
| 1.200 | 0.594 | 60.2 | **630.6** | 4.238 | 470 | +2.23 dB, −40.9° | +3.98 |
| 1.300 | 0.542 | 60.7 | **626.8** | 4.336 | 468 | +2.18 dB, −41.0° | +3.95 |

**Requirement (proposed, nominal plant only).** In the load and at the
conditions of §2.2, at every PVT point:

```
f_x ≥ f_req(φ_x)        f_x in kHz, φ_x in degrees
```

with `f_req` read from the table by linear interpolation in φ_x. Outside the
table:

- **Below 55.3° `f_req` is not defined** and the loop itself decides (§3.5
  item 3). The contour keeps rising there, to 670.9 kHz at 54.4° and
  677.5 kHz at 53.3°, so holding the end value would understate the need.
- **Above 60.7° the last value is held.** The contour keeps falling there,
  to 610.8 kHz at 62.8°, so holding overstates the need.

What it amounts to:

- **Evaluated at the worst of the 45 points**, as
  [0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 1 prescribes
  (ss / 125 °C / 2.97 V, φ_x = 56.2°): **f_x ≥ 659 kHz**. This is the
  contour read at the present design's φ_x, not a fixed target. It falls
  between `s` = 0.750 and 0.781, below the 0.83–1.20 over which the 45
  points check the arithmetic, so it is a mild extrapolation. More gain at
  that corner also raises φ_x: at the corner's own `s` of 0.83 the boundary
  is 652.5 kHz at 57.2°, inside the checked range.
- **The same boundary in the terms of
  [0008](0008-buck-compensation-load-gbw-pm-row.md) §2.2 item 2:** at the
  loop's phase crossover, 0.47–0.49 MHz, the amplifier's gain in the load
  must clear the network's noise gain by **4.0–4.2 dB**. That figure holds
  along the whole contour.

The limiting corner contributes only its φ_x, which says where on the
contour the bound is read. Its own crossing, 631.3 kHz, is not an input.

### 3.5 Margin policy

1. **C4's limits are the consumer's; their scope here is narrower.** The
   10 dB and 45° are already the consumer's margin against instability, and
   this block adds nothing to them. R13 also requires them at its tolerance
   corners. This requirement does not carry that clause (§2.3, §3.7).
2. **Every point counts.** The requirement holds at each of the 45 points
   and binds at the one with the smallest `f_x / f_req`. Nothing is
   averaged and no point is dropped.
3. **A translation allowance of 0.10 dB of gain margin.** The amplifier-side
   form reproduces the record's gain margin within 0.10 dB at all 45 points
   (§4.2). In `f_x` that is the distance from the contour to the 9.90 dB and
   10.10 dB contours at the same φ_x: −1.46 % and +1.52 % at most over the
   table, taken as **±1.6 %**. `f_x` decides a point only when it is at least
   1.6 % above `f_req` (meets), or at least 1.6 % below it with φ_x inside
   the table (misses). Every other point, including any below 55.3°, is
   decided by the loop comparison itself. A re-size is designed for at least
   10.10 dB in the loop arithmetic, not for a ratio of `f_x`.
4. **No margin stands in for an axis the grid does not cover.** Passive
   corners, plant spread (which R13 asks for), modulator gain, mismatch and
   layout are conditions of the requirement (§7). Each needs evidence or a
   stated consumer assumption, not a number added here.
5. **The requirement does not follow the measurement.** A measured maximum
   plus a margin is not a derivation
   ([0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 1), and the
   0.35 dB shortfall of §4 is not the reason for any number in this section.

### 3.6 Why this is not a single GBW number

- **The ratified GBW is a different measurement.** It is the 0 dB frequency
  of `Aol` into 2 pF. In this load the same amplifier reaches 0 dB at
  4.822 MHz against 16.403 MHz into 2 pF at the nominal point, and at
  3.775 MHz against 11.910 MHz at the limiting corner. Around 1 MHz the
  network loads the output stage with an impedance of order 4–5 kΩ
  ([0008](0008-buck-compensation-load-gbw-pm-row.md) §2.2), against `1/gm6`
  near 2 kΩ. The ratio between the two figures is not set by GBW and moves
  with PVT.
- **The loop needs gain and phase near 0.48 MHz, not a 0 dB frequency.**
  Along the contour of §3.4 the loaded 0 dB frequency runs from 3.65 to
  4.34 MHz, a 19 % spread for one and the same gain margin, while `f_x`
  moves by 6 %. Over the 45 recorded points gain margin is monotonic in
  `f_x` and not in the loaded 0 dB frequency.
- **A single-pole stand-in is a third number.** By the same arithmetic, an
  amplifier with one pole and no output impedance gives GM = 10 dB at a GBW
  of 5.71 MHz, with `f_x` = 551 kHz. At 8 MHz it gives GM 12.22 dB and PM
  58.67° in this loop. This amplifier has at least 11.910 MHz into 2 pF and
  still misses at three points. A GBW figure is therefore neither necessary
  nor sufficient for C4. The consumer's "about 8 MHz" came from such a
  stand-in on its own bench and is not reproduced here.
- **The contour belongs to this amplifier's response shape.** It is
  validated over the range the 45 points span, `g` 0.87–1.13 and `s`
  0.83–1.20; the rows of §3.4 outside that `s` range are extrapolation. A
  different topology or a re-sized output stage needs its own contour from
  the exact form of §3.2.
- **It moves with the modulator gain.** §4.3 shows the same derivation under
  the consumer's simulated ramp.

### 3.7 Open: what R13's tolerance corners would ask

The plant is closed form, so the same arithmetic can move it. Below, the 45
points as rebuilt in §4.2 are put into the plant at R13's tolerance values.
**These are model sensitivities, not evidence**: no simulation has put this
amplifier into these plants. The last column is the limiting corner,
ss / 125 °C / 2.97 V: the factor on its loaded gain that gives GM = 10 dB,
and the crossing that results.

| Vin, L, Ceff, ESR | GM ≥ 10 dB | Worst GM (dB) | Lowest PM (°) | Gain needed, `f_x` |
|---|---:|---:|---:|---|
| 5 V, nominal, 6 µF, 5 mΩ (§3.4) | 42 / 45 | 9.69 | 57.96 | × 1.05, 653 kHz |
| 5 V, −20 %, 6 µF, 5 mΩ | 27 / 45 | 7.77 | 54.65 | × 1.40, 801 kHz |
| 5 V, nominal, 4.7 µF, 5 mΩ | 18 / 45 | 7.37 | 52.99 | × 1.51, 847 kHz |
| 5 V, −20 %, 4.7 µF, 10 mΩ | 12 / 45 | 5.90 | 47.52 | × 1.81, 981 kHz |
| **5 V, −20 %, 4.7 µF, 5 mΩ** | **0 / 45** | **5.45** | 45.32 | **× 2.04, 1.09 MHz** |
| 5.5 V, −20 %, 4.7 µF, 5 mΩ | 0 / 45 | 4.62 | 40.29 | × 2.33, 1.23 MHz |

- **By this arithmetic, meeting §3.4 does not meet R13.** The nominal amplifier point crosses at
  799 kHz, well clear of the contour, and still gives only 7.74 dB at
  L −20 %, 4.7 µF, 5 mΩ. At Vin 5.5 V phase margin is missed too, at 15
  points.
- **The shortfall there is the amplifier's.** In the consumer's own sweep of
  this box with an ideal amplifier
  ([`20261203T065018Z-781e1a29003d`](https://github.com/2AMLogic/gf180-buck/blob/100ae78656dc7ada9195010a297acdb2d2e77a2b/design/averaged/records/20261203T065018Z-781e1a29003d.json),
  simulated) all 162 points meet PM and GM.
- **The crossover window is not.** 48 of those 162 points, all at 12 µF,
  cross below 100 kHz with an ideal amplifier. No amplifier requirement can
  correct that.
- **The size is indicative only.** A factor of two in gain is far outside the
  range in which §4.2 checks the arithmetic.

**Open item: the tolerance-corner requirement.** Owner: `gf180-buck`, which
must say under C4 whether this amplifier is graded at R13's tolerance corners
and over which Vin; then the operator, for disposition (§6). No bound is
proposed for it here.

## 4. Measured comparison (evidence; not a verdict)

Simulated, pre-layout, at the conditions of §2.2, so at the consumer's
nominal plant only; no count here speaks to R13's tolerance corners. Every
figure in §4.1 and §4.3 is recounted from §5 of the
[corrected record](../../sim/buck-load-gbw-pm/records/20270101-193055-113250f.md#5-quantity-4-the-consumer-level-loop-gain-gc_real-inserted-into-the-published-plant).

### 4.1 The consumer loop with the published 1.0 V ramp: all 45 points

All 45 points are valid operating points.

| Consumer loop quantity | Assumed C4 limit | Recorded range | Points meeting the limit |
|---|---|---|---|
| Crossover frequency | 100–250 kHz | 154.3–158.9 kHz | 45 / 45 |
| Phase margin | ≥ 45° | 57.97–60.08° | 45 / 45 |
| Gain margin | ≥ 10 dB | 9.65–14.15 dB | **42 / 45** |
| All three together | | | **42 / 45** |

| Temperature | Points | Gain margin (dB) | Meet GM ≥ 10 dB |
|---|---:|---|---:|
| −40 °C | 15 | 13.32–14.15 | 15 |
| 27 °C | 15 | 11.63–12.48 | 15 |
| 125 °C | 15 | 9.65–10.53 | 12 |

The three misses are the `ss` / 125 °C points: 9.65 dB at 2.97 V, 9.67 dB
at 3.30 V and 9.68 dB at 3.63 V, short by 0.35, 0.33 and 0.32 dB. The worst
is **ss / 125 °C / 2.97 V, 0.35 dB**, which is also the point of lowest
phase margin. The same three points miss at VC_bias − 0.15 V and + 0.15 V.
Every 125 °C point lies within 0.53 dB of the limit.

### 4.2 The amplifier-side requirement at the 45 points

| | |
|---|---|
| Recorded `f_x` over the 45 points | 631.3 kHz – 1.024 MHz |
| Recorded φ_x | 56.2° – 77.7° |
| Points below the contour | 3: ss / 125 °C at 2.97, 3.30 and 3.63 V, with `f_x` of 631.3, 632.6 and 633.5 kHz against 659.4, 659.4 and 658.8 kHz (ratios 0.957, 0.959, 0.962) |
| Points on or above it | 42, ratios 1.007–1.634. 38 are decided by `f_x`. Four lie inside the ±1.6 % band of §3.5 and are decided by their recorded gain margin: sf / 125 °C at 2.97, 3.30 and 3.63 V (10.04, 10.05, 10.06 dB) and typical / 125 °C / 2.97 V (10.09 dB). The closest is sf / 125 °C / 2.97 V, 652.3 kHz against 647.8 kHz |
| **Limiting corner** | **ss / 125 °C / 2.97 V**: 631.3 kHz against 659.4 kHz required, 4.3 % short |

The contour picks out the same three points as the recorded gain margins,
and no others.

**Check of the translation.** Each point was rebuilt from its own recorded
`f_x` and φ_x alone (`g` and `s` solved from those two numbers) and put
through §3.1–§3.3. Against the record's loop margins at all 45 points the
rebuilt values differ by at most 0.10 dB in GM (mean −0.03 dB), 0.03° in PM
and 0.39 kHz in crossover. At the limiting corner the rebuilt loop reads GM
9.69 dB, PM 57.96°, crossover 159.2 kHz against the recorded 9.65 dB,
57.97° and 158.9 kHz. There the loop phase reaches −180° at 472 kHz, where
the budget is 40.7° and the allowance +2.29 dB, and the compensator stands
at +2.60 dB. By this arithmetic, a loaded gain 4.9 % (0.42 dB) higher at
that corner reaches 10.00 dB, and 6.6 % (0.55 dB) higher reaches 10.10 dB.

### 4.3 The 0.613 V ramp sensitivity, kept apart

The record repeats the loop with the modulator gain the consumer's simulated
0.613 V p-p ramp implies, 4.25 dB above the published plant. It is a
sensitivity on the consumer's own number. It is not a second result, and it
is not the plant §3 and §4.1 use.

| Consumer loop quantity | Assumed C4 limit | Recorded range | Points meeting the limit |
|---|---|---|---|
| Crossover frequency | 100–250 kHz | 243.6–265.3 kHz | 18 / 45 |
| Phase margin | ≥ 45° | min 45.02° | 45 / 45 |
| Gain margin | ≥ 10 dB | min 5.40 dB (ss / 125 °C / 2.97 V), 4.60 dB short | 0 / 45 |
| All three together | | | **0 / 45** |

With an ideal amplifier that plant gives 227.2 kHz, 58.72° and 25.79 dB, so
the shortfall comes from the amplifier here too. By the arithmetic of §4.2
the limiting corner would need twice the loaded gain (+6.0 dB, `f_x` near
1.07 MHz) to reach 10 dB. No requirement is proposed for this case: which
modulator gain applies is the consumer's to state under C3.

## 5. Routing under [0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 3

### 5.1 Which item applies

Under the assumptions of §2.3 the amplifier does not give the loop what C4
needs at all 45 points, so item 2 (open the row as met, no re-size) does not
apply and **item 3 does**. Item 4 (out of scope) is not invoked: the
operator declined it on 2026-11-11 and `ROADMAP.md` lists it as not planned.
That ruling's "not re-sized" answered the 0.6 V common-mode question.
Whether this block is re-sized for the gain-margin gap is the operator's
decision (§6).

### 5.2 The candidate change, for the nominal plant only

**Reduce `CC` from 0.578 pF to about 0.52 pF (−10 %).** `RZ` stays at
11.23 kΩ unless the 2 pF phase-margin row needs it co-tuned. No transistor
changes. The drawn size is for a sizing study to fix.

**This addresses §3.4 and not R13's tolerance corners.** At L −20 %, 4.7 µF,
5 mΩ the estimate below gives 5.93 dB at the limiting corner, where about
twice the loaded gain is needed (§3.7). If the consumer confirms that clause,
`CC` −10 % is the wrong size of change and the choice moves to the larger
levers under "Alternatives considered" or to the consumer's network. The open
item of §3.7 should be answered before a sizing study starts.

Why this lever:

- **It acts on what C4 needs.** In band the inner loop gain is `gm1/(s·CC)`
  reduced by the output stage's loading, so `T_i` rises as `CC` falls.
- **It reaches the bound to first order, with little to spare.** The
  committed 2 pF study already holds `CC` × 0.9 at every PVT point (its
  `CC` "best" cells). At ss / 125 °C / 2.97 V that raises GBW by 7.9 %.
  Taking the loaded gain to rise by the same 7.9 % is an assumption. Under
  it the arithmetic of §4.2 gives 10.18 dB, against 10.00 dB for C4 and
  10.10 dB with the allowance. An ideal `1/CC` scaling (11.1 %) gives
  10.36 dB. −10 % is the smallest round step whose first-order effect clears
  the bound with the allowance.
- **It clears the bound at typical MIM only.** At the slow MIM corner (1.1 ×)
  the redrawn capacitor is 0.99 × today's typical value, and the same
  estimate gives 9.73 dB: the gap returns. Covering that corner needs a
  deeper cut, which the 2 pF phase-margin row below does not leave room for.
- **It leaves the DC operating point alone.** `CC` and `RZ` carry no DC
  current, as in the #42 retune. Power and swing did not respond to `CC` in
  the committed studies ([0009](0009-per-figure-passive-scope.md)).
- **The 2 pF phase-margin row caps the step.** With `RZ` typical, `CC` × 0.9
  costs 3.93–5.08° of PM (worst 67.91° at fs / 125 °C / 2.97 V). With `RZ`
  also at its fast corner the worst committed cell is 64.47°. A part redrawn
  at 0.9 × `CC` has its own fast-capacitor corner at 0.81 × today's value,
  outside every committed cell. Carrying the same 4.08° step once more from
  64.47° gives about 60.4° against the ratified 60°. That is a linear
  extrapolation, not a result, and it is why a deeper cut is not proposed.

### 5.3 Rows the change would re-open

| Row | Ratified bound | Why `CC` re-opens it | Committed indication at `CC` × 0.9 |
|---|---|---|---|
| GBW into 2 pF | ≥ 10 MHz [DR-3] | `gm1/CC` sets it | +5.0 to +8.0 %; worst 12.845 MHz with `RZ` typical. Favourable |
| Phase margin into 2 pF | ≥ 60° [DR-3] | GBW moves toward the non-dominant pole | −3.93 to −5.08°; worst 67.91° (`RZ` typical), 64.47° (`RZ` fast). **The row at risk**: the redrawn part's own passive corners are not covered, and its `RZ`-tracking obligation ([0003](0003-target-spec-ratification.md) §(d)) is owed again |
| Slew rate | ≥ 10 V/µs [DR-3] | `Itail/CC` | 15.50 → 16.82 V/µs at ss / 125 °C / 2.97 V. Favourable |

Not re-opened, because `CC` does not enter them: DC gain, output swing,
quiescent power, and the offset limit of [0012](0012-offset-limit.md). Their
evidence is tied to the present netlist, so a re-size campaign re-runs them
as regression.

Also touched, outside the ratified set: the proposed CMRR and PSRR bounds at
1 kHz and 10 kHz ([0006](0006-cmrr-psrr-bounds.md)) are frequency-dependent
and would be re-measured; the noise row is `[TBD]` and its band is unset;
the input-common-mode row ([0005](0005-input-common-mode-range-row.md)) is
DC and is not touched. The Miller capacitor is a layout cell, so layout,
DRC, LVS and post-layout verification are owed again for the changed cell.
Stage B itself must be re-run on the re-sized netlist.

### 5.4 What this section does not establish

Nothing in §5 is simulated. It does not show that a −10 % `CC` meets C4,
that the 2 pF rows still pass, or that any re-size succeeds. §3.7 indicates
that it would not meet R13 at its tolerance corners. The comparison of §4 is
against assumed limits and certifies neither compliance nor a redesign.

## 6. Ratification (pending)

- **What ratifies:** the operator's approval of the PR carrying this
  record, after both non-author spec reviews, the
  [EE key](../../ratification/ee-key/SKILL.md) and the
  [market key](../../ratification/market-key/SKILL.md), and Judge review.
  The Builder ratifies nothing.
- **What ratification would do:** make §3.4, at the conditions of §2.2
  (the consumer's nominal plant) and with the margin policy of §3.5, this
  block's design-to requirement for a new load-specific row. It would not
  record that an amplifier meeting §3.4 is sufficient for R13. It would not
  ratify the row as met (§4 stands), and it would not relax or replace the
  2 pF rows.
- **What it would not do:** approve the re-size of §5, re-open any row, or
  authorize any simulation. Each is a separate operator decision.
- **Reserved for the operator and the consumer:** confirmation of C1–C4,
  above all C4 itself and the modulator gain under C3; whether the
  requirement may be ratified before they are confirmed; the
  tolerance-corner requirement of §3.7, which is open and may supersede the
  nominal-plant bound; and whether the gap is closed in this block (§5), in
  the consumer's network, or left as recorded.

## 7. What remains unverified

- **C1–C4.** All four are assumed. The consumer has not said that C4 is the
  criterion, nor which ramp amplitude sets its modulator gain.
- **The re-size.** Its effect on the loaded gain, on the loop and on the
  2 pF rows at the redrawn part's own passive corners.
- **Passive corners in this load.** This block's `RZ` and `CC` and the
  consumer's seven parts were all typical or ideal.
- **The plant, and with it R13 as published.** One operating point of an
  averaged model. R13 requires its margins over spreads of inductance, output
  capacitance, ESR and input voltage that Stage B did not run; §3.7 is model
  arithmetic and no substitute. Load was not spread either. Switching,
  comparator delay and ramp dynamics are not modelled.
- **The comparator input on `VC`.** An approximation by one gate.
- **Mismatch, layout parasitics, start-up and 5 V operation.** All are
  Stage C scope in [0008](0008-buck-compensation-load-gbw-pm-row.md) §4.
- **The translation outside the observed range.** The contour rests on the
  nominal response's shape and one fitted constant, checked to 0.10 dB over
  the 45 points and nowhere else.

## Alternatives considered

- **A GBW bound of about 8 MHz, the consumer's figure.** Rejected: it comes
  from a single-pole stand-in, carries no approval as a target, and §3.6
  shows a GBW figure is neither necessary nor sufficient.
- **A bound at the measured worst value plus a margin, or a bound the
  present design just meets.** Rejected:
  [0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 1 bars it.
- **Treating 42 of 45, or a 0.35 dB shortfall, as met.** Rejected: C4 is the
  criterion as assumed, the misses are disclosed, and nothing is relaxed to
  make a result pass.
- **Stating this block's requirement as the loop margins themselves.**
  Rejected: they move with the consumer's plant and modulator, which this
  block does not control. They stay the consumer's criterion; §3.4 is what
  this block can design to.
- **More output-stage current, to raise `gm6`.** It addresses the loading
  directly. Set aside as the first step: the worst quiescent power is
  310.98 µW against the ratified 350 µW, which leaves 10.7 µA at 3.63 V,
  about one more unit of the 10 µA mirror. It would re-open power at its
  bound, and gain, swing, phase margin and the mirror balance with it. It is
  the lever a larger gap, such as that of §3.7, would need. Whether it could
  supply a factor of two inside the power row is not examined here.
- **More `gm1`, by tail current or a wider input pair.** Set aside as the
  first step: it meets the same 2 pF phase-margin cap as `CC` and also
  touches the proposed input-common-mode low edge (11.1 mV of margin at
  1.20 V), the offset limit, noise and the mirror balance. The offset closure study
  ([`offset-closure-plan.md`](../offset-closure-plan.md)) may change the
  input pair for its own reasons. Any such change moves `gm1` and so this
  requirement's compliance, and the two should be planned together.
- **`RZ` alone.** In band `ω·RZ·CC` is about 0.02 at 0.5 MHz, so to first
  order it does not move the inner loop. It is the lever for the 2 pF
  phase-margin row.
- **A change in the consumer's network or criterion.** A valid outcome under
  [0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 4, and the
  consumer's decision. This block takes no position on it.
- **Deriving the bound over R13's tolerance corners now.** Not done: the
  evidence covers one plant, the answer lies outside the range in which the
  arithmetic is checked, and whether the clause grades this amplifier is the
  consumer's to state. §3.7 sizes it and leaves it open.
- **A requirement for the 0.613 V ramp.** Not proposed: §4.3 is a
  sensitivity, and the plant of record uses 1.0 V.

## Consequences

- [`spec/README.md`](../README.md) indexes this record as proposed. No
  other file changes.
- `spec/target-spec.md` is unchanged and no row is added. If the operator
  ratifies §3.4, a follow-up adds the load-specific row as a new row with
  its own load and conditions (nominal plant, 1.0 V ramp, the loop margins
  that result and the three misses), and decides then whether `gf180-buck`
  joins the Consumers section. [0008](0008-buck-compensation-load-gbw-pm-row.md)
  §6 left that decision to this record. It is deferred because the section
  follows `2AMLogic/2am` `repos.yml`, which was not read or changed here.
- The consumer's standing moves from `unknown`
  ([0008](0008-buck-compensation-load-gbw-pm-row.md) §5 item 5) to: under
  assumed C4 and the published nominal plant, met at 42 of 45 PVT points and
  not met at 3, by at most 0.35 dB of gain margin; not certified either way.
  Against R13 over its tolerance corners it stays `unknown`, with §3.7
  indicating a shortfall of several dB.
- [0008](0008-buck-compensation-load-gbw-pm-row.md) §6 kept #295 open until
  this record existed. A sizing study, a Stage B re-run on a re-sized
  netlist and the consumer's confirmations are separate work, each with its
  own issue and approval.
- No simulation, fleet submission, spend or Stage C work is authorized.

## Sources

This repository at `9cc17d3f`:

- [0008](0008-buck-compensation-load-gbw-pm-row.md) §§2–7;
  [0003](0003-target-spec-ratification.md);
  [0009](0009-per-figure-passive-scope.md);
  [`spec/target-spec.md`](../target-spec.md) §2;
  [`ROADMAP.md`](../../ROADMAP.md).
- Stage A records `20261110-084324-e8a2a7b` and `20261112-230854-c12a109`
  under `sim/buck-load-gbw-pm/records/`, and the retained nominal traces
  under `sim/buck-load-gbw-pm/corners/20261112-230854-c12a109/`.
- Stage B corrected record
  `sim/buck-load-gbw-pm/records/20270101-193055-113250f.md` (§2, §3, §5 and
  its integrity checks), superseding `20261222-203555-16ec880`.
- [`run_stage_b.py`](../../sim/buck-load-gbw-pm/run_stage_b.py):
  `gc_ideal`, `gvd`, `loop_gain`, `loop_metrics`, `meets_c4`, `TARGET`,
  `RAMP_SIMULATED_VPP`; the load
  `testbench/consumer_load_cm1p5.inc` and the plant
  `testbench/consumer_buck_avg.spice`.
- 2 pF passive-corner studies
  [`20261018-220338-119ceb4`](../../sim/gain-gbw-pm/records/20261018-220338-119ceb4.md)
  (phase margin and GBW, 405 cells) and
  [`20261123-213924-a25bbbc`](../../sim/slew-swing-power/records/20261123-213924-a25bbbc.md)
  (slew, swing, power); graded grid records
  [`20261018-215225-119ceb4`](../../sim/gain-gbw-pm/records/20261018-215225-119ceb4.md)
  and
  [`20261018-215237-119ceb4`](../../sim/slew-swing-power/records/20261018-215237-119ceb4.md).
- [`design/opamp_sizing.md`](../../design/opamp_sizing.md) §4, §5, §7.

Consumer, read-only, as pinned by the bench files above: `gf180-buck`
PR #132 (merge `003fe17f`) for the load and main `100ae786` for the plant.
Read at `100ae786` for §2.3 and §3.7:
[`spec/target-spec.md`](https://github.com/2AMLogic/gf180-buck/blob/100ae78656dc7ada9195010a297acdb2d2e77a2b/spec/target-spec.md) §0.1, §0.2
and R13 (the R13 row is identical at `003fe17f`), and the averaged-loop
record named in §3.7. No consumer file was changed.

## Appendix: reproducing §3 and §4

The script below is arithmetic on committed files. It runs no simulator and
needs no PDK and no network, only Python 3 with numpy. It takes the
definitions of `run_stage_b.py`, the load and plant of record, the retained
nominal trace and the tables of the corrected record. From the repository
root:

```bash
awk '/^```python$/{p=1;next} /^```$/{p=0} p' \
  spec/decision-records/0013-buck-load-amplifier-requirement.md | python3 -
```

Its output items 1 to 11 give, in order: the ideal-amplifier loop (§3.1);
the table of §3.2; the nominal check of §3.3; the contour of §3.4, its
continuation outside the table and the ±1.6 % band of §3.5, whose decision
rule is asserted over a grid of `g` and `s`; the counts of §4.1 and §4.3,
with the monotonicity of §3.6; the translation check and the contour
comparison of §4.2; the limiting corner and the first-order figures of §5.2
(the last of them at the slow MIM corner); the 0.613 V figures of
§4.3; the sensitivity to `K`; the single-pole figures of §3.6; and the
tolerance-corner sensitivities of §3.7.

```python
import importlib.util, math, re, sys
from pathlib import Path
import numpy as np

bench = Path("sim/buck-load-gbw-pm")
sys.path[:0] = ["sim", str(bench)]
spec = importlib.util.spec_from_file_location("run_stage_b", bench / "run_stage_b.py")
B = importlib.util.module_from_spec(spec); sys.modules["run_stage_b"] = B; spec.loader.exec_module(B)
lv = B.load_values((bench / "testbench/consumer_load_cm1p5.inc").read_text())    # load of record
plant = B.parse_params(B.consumer_plant_text())                                  # plant of record (sha-pinned)
d = np.loadtxt(bench / "corners/20261112-230854-c12a109/ac_nominal.dat")         # nominal Aol in the load
f, aol0 = d[:, 0], d[:, 1] + 1j * d[:, 2]                                        # the record's grid: ac dec 20 0.1 1e9
K0 = 3.3e4                                                                       # feed-forward constant, S/s (section 3.3)

s_ = 2j * np.pi * f
zi = 1 / (1 / lv["rtop"] + 1 / (lv["r3"] + 1 / (s_ * lv["c3"])))
zf = 1 / (1 / (lv["r2"] + 1 / (s_ * lv["c1"])) + s_ * lv["c2"])
zg = 1 / (1 / zi + 1 / lv["rbot"])
beta, ideal = zg / (zg + zf), B.gc_ideal(f, lv)
db = lambda x: 20 * math.log10(abs(x))
deg = lambda x: math.degrees(np.angle(x))

def at(y, fq):                       # complex y(f) at fq: log-magnitude and unwrapped phase against log f
    x = np.log10(fq)
    return np.exp(np.interp(x, np.log10(f), np.log(np.abs(y))) + 1j * np.interp(x, np.log10(f), np.unwrap(np.angle(y))))

def down(y):                         # first downward |y| = 1 crossing: frequency, unwrapped phase there
    m, ph = np.abs(y), np.degrees(np.unwrap(np.angle(y)))
    i = next(i for i in range(len(f) - 1) if m[i] >= 1 > m[i + 1])
    w = -math.log(m[i]) / (math.log(m[i + 1]) - math.log(m[i]))
    return f[i] * (f[i + 1] / f[i]) ** w, ph[i] + (ph[i + 1] - ph[i]) * w

def loop(g, s, vramp=None, a=None, k=None):
    """The nominal response with gain x g and frequency axis x s, in the load and the plant."""
    a = g * at(aol0, f / s) if a is None else a
    ti = a * beta                                                    # the compensator's inner loop
    rho = ti / (1 + ti) * (1 - s_ / ((K0 * g * s if k is None else k) * zf))
    t = B.loop_gain(f, ideal * rho, plant, vramp)                    # T = T_ideal * rho
    m = B.loop_metrics(f, t)                                         # the consumer's own definitions
    ph = np.array(B.unwrap_deg(np.degrees(np.angle(t)))) + 180
    j = next(j for j in range(len(f) - 1) if ph[j] * ph[j + 1] < 0)
    f180 = f[j] * (f[j + 1] / f[j]) ** (ph[j] / (ph[j] - ph[j + 1]))
    fx, th = down(ti)
    return dict(fc=m["fc_hz"], pm=m["pm_deg"], gm=m["gm_db"], fx=fx, th=th, fu=down(a)[0], f180=f180, rho=rho, ti=ti)

def solve(fn, lo, hi, target):       # fn increasing
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        lo, hi = (mid, hi) if fn(mid) < target else (lo, mid)
    return math.sqrt(lo * hi)

t_id = B.loop_gain(f, ideal, plant)
print("1. ideal-amplifier loop:", {k: round(v, 3) for k, v in B.loop_metrics(f, t_id).items() if k != "n_unity"})
print("2. C4 on rho:  f kHz | |T_ideal| dB | phase budget deg | magnitude allowance dB")
for fk in (100, 150, 159, 200, 250, 300, 400, 450, 500, 550, 600, 700, 1000):
    t = B.loop_gain([fk * 1e3], B.gc_ideal([fk * 1e3], lv), plant)[0]            # closed form, exact at f
    print(f"   {fk:5d} {db(t):8.2f} {180 + deg(t):8.2f} {-10 - db(t):8.2f}")
n = loop(1, 1)
print("3. nominal point from the committed trace: rho", [f"{fq/1e3:g} kHz {db(at(n['rho'], fq)):+.2f} dB {deg(at(n['rho'], fq)):+.1f} deg" for fq in (1.5e5, 1e6, 2e6)],
      f"| fc {n['fc']/1e3:.1f} kHz PM {n['pm']:.2f} GM {n['gm']:.2f} | f_x {n['fx']/1e3:.1f} kHz theta_x {n['th']:.1f} f_u {n['fu']/1e6:.3f} MHz f180 {n['f180']/1e3:.0f} kHz")

print("4. GM = 10 dB contour:  s | g | theta_x | phi_x | f_x kHz | f_u MHz | f180 kHz | rho there | T_i there | loop fc kHz, PM deg")
contour = []
for s in (0.70, 0.75, 0.781, 0.85, 0.90, 1.00, 1.10, 1.20, 1.30):
    g = solve(lambda g: loop(g, s)["gm"], 0.3, 3, 10.0)
    r = loop(g, s); contour.append((180 + r["th"], r["fx"]))
    rv, tv = at(r["rho"], r["f180"]), at(r["ti"], r["f180"])
    print(f"   {s:.3f} {g:.3f} {r['th']:7.1f} {180 + r['th']:5.1f} {r['fx']/1e3:6.1f} {r['fu']/1e6:.3f} {r['f180']/1e3:6.1f}  {db(rv):+.2f} dB {deg(rv):+.1f}  {db(tv):+.2f} dB {deg(tv):+.1f}  {r['fc']/1e3:.1f} {r['pm']:.2f}")
contour.sort()
PHI, FX = zip(*contour)
def f_req(phi):                      # None below the table: the contour still rises there, so f_x decides nothing
    return None if phi < PHI[0] else float(np.interp(phi, PHI, FX))

BAND = 0.016                         # section 3.5 item 3: the 0.10 dB allowance as a band in f_x
def decide(fx, phi):                 # "loop" = decided by the loop comparison, not by f_x
    if f_req(phi) is None: return "loop"
    q = fx / f_req(phi)
    return "meets" if q >= 1 + BAND else "misses" if q <= 1 - BAND and phi <= PHI[-1] else "loop"

def edge(s, gm):                     # the point of the GM = gm contour at this s
    r = loop(solve(lambda g: loop(g, s)["gm"], 0.2, 5, gm), s)
    return 180 + r["th"], r["fx"]
print("   outside the table:", ", ".join(f"s {s:g} phi_x {edge(s, 10.0)[0]:.1f} f_x {edge(s, 10.0)[1]/1e3:.1f} kHz" for s in (0.60, 0.65, 1.50, 2.00)))
for gm in (9.90, 10.10):
    q = [fx / f_req(phi) - 1 for phi, fx in (edge(s, gm) for s in np.linspace(0.65, 1.35, 71)) if PHI[0] <= phi <= PHI[-1]]
    print(f"   GM {gm:.2f} dB contour against f_req: {100 * min(q):+.2f} to {100 * max(q):+.2f} %")
for s in np.geomspace(0.5, 3, 40):   # the rule never decides a point whose GM is within 0.10 dB of the limit
    g = solve(lambda g: loop(g, s)["gm"], 0.2, 5, 10.0)
    for x in (loop(g * m, s) for m in np.linspace(0.9, 1.1, 81)):
        v = decide(x["fx"], 180 + x["th"])
        assert v == "loop" or (v == "meets" and x["gm"] > 10.10) or (v == "misses" and x["gm"] < 9.90), (s, x["gm"], v)
x = loop(0.908, 0.85)
print(f"   decision rule holds on the (g, s) grid; e.g. g 0.908, s 0.85: f_x {x['fx']/f_req(180 + x['th']):.3f} of f_req, GM {x['gm']:.2f} dB -> {decide(x['fx'], 180 + x['th'])}")

rec = (bench / "records/20270101-193055-113250f.md").read_text()
num = lambda c: float(re.search(r"[-+]?\d+(?:\.\d+)?", c).group(0))
def table(head):
    body = re.search(r"^## " + re.escape(head) + r".*?$(.*?)(?=^## )", rec, re.S | re.M).group(1)
    return {c[0]: c for c in ([x.strip() for x in ln.strip("|").split("|")] for ln in body.splitlines() if re.match(r"\| (typical|ff|ss|fs|sf) / ", ln))}
q2, q4 = table("2. Quantity 2"), table("5. Quantity 4")
assert len(q2) == len(q4) == 45 and all(c[1] == "valid" for c in q2.values())
T = B.TARGET
ok = lambda fc, pm, gm: (T["fc_hz_min"] <= fc <= T["fc_hz_max"], pm >= T["pm_deg_min"], gm >= T["gm_db_min"])
pub = {k: (num(c[2]) * 1e3, num(c[3]), num(c[4])) for k, c in q4.items()}
alt = {k: tuple(num(x) * (1e3 if i == 0 else 1) for i, x in enumerate(c[8].split("/"))) for k, c in q4.items()}
for name, v in (("published 1.0 V ramp", pub), ("0.613 V sensitivity", alt)):
    c4 = [ok(*x) for x in v.values()]
    w = min(v, key=lambda k: v[k][2])
    print(f"5. {name}: fc {sum(x[0] for x in c4)}/45, PM {sum(x[1] for x in c4)}/45, GM {sum(x[2] for x in c4)}/45, all three {sum(all(x) for x in c4)}/45;"
          f" fc {min(x[0] for x in v.values())/1e3:.1f}-{max(x[0] for x in v.values())/1e3:.1f} kHz; PM min {min(x[1] for x in v.values()):.2f} deg;"
          f" GM min {v[w][2]:.2f} dB at {w} (deficit {10 - v[w][2]:.2f} dB)")
print("   GM misses, published plant:", {k: f"{v[2]:.2f} dB, deficit {10 - v[2]:.2f}" for k, v in pub.items() if v[2] < 10})
for temp in ("-40 C", "27 C", "125 C"):
    gms = [v[2] for k, v in pub.items() if f"/ {temp} /" in k]
    print(f"   {temp}: {len(gms)} points, GM {min(gms):.2f}-{max(gms):.2f} dB, {sum(x >= 10 for x in gms)} meet")
side = [tuple(num(x) for x in c[7].split("/")) for c in q4.values()]
amp_side = {k: (num(c[4].split(",")[0]) * (1e6 if "MHz" in c[4].split(",")[0] else 1e3), num(c[3]) * 1e6, num(c[5])) for k, c in q2.items()}
for name, i in (("f_x", 0), ("loaded Aol 0 dB frequency", 1)):
    o = sorted(q2, key=lambda k: (amp_side[k][i], pub[k][2]))
    print(f"   GM against {name}: {sum(pub[b][2] < pub[a][2] - 0.011 for a, b in zip(o, o[1:]))} inversions over the 45 points")
print(f"   f_x {min(v[0] for v in amp_side.values())/1e3:.1f}-{max(v[0] for v in amp_side.values())/1e3:.1f} kHz, phi_x {180 + min(v[2] for v in amp_side.values()):.1f}-{180 + max(v[2] for v in amp_side.values()):.1f} deg")
print("   GM at VC_bias -0.15 / +0.15 V: misses", sum(x[0] < 10 for x in side), "/", sum(x[1] < 10 for x in side), "of 45")

print("6. every point rebuilt from its own f_x and theta_x (record section 2):")
err, ratio, gs = [], {}, []
for k, c in q2.items():
    fx, _, th = amp_side[k]
    s = solve(lambda s: deg(at(aol0, fx / s) * at(beta, fx)), 0.3, 3, th)       # phase of T_i at f_x
    g = 1 / abs(at(aol0, fx / s) * at(beta, fx))                                 # |T_i(f_x)| = 1
    r, rr = loop(g, s), loop(g, s, B.RAMP_SIMULATED_VPP)
    err.append((r["gm"] - pub[k][2], r["pm"] - pub[k][1], (r["fc"] - pub[k][0]) / 1e3, rr["gm"] - alt[k][2], rr["pm"] - alt[k][1]))
    ratio[k] = (fx / f_req(180 + th), fx, f_req(180 + th), 180 + th, r["gm"]); gs.append((g, s))
    if k == "ss / 125 C / 2.97 V": lim = (g, s, r)
e = np.abs(np.array(err))
tol = math.ceil(e[:, 0].max() * 100) / 100
print(f"   max |dGM| {e[:, 0].max():.3f} dB (mean {np.array(err)[:, 0].mean():+.2f}), max |dPM| {e[:, 1].max():.2f} deg, max |dfc| {e[:, 2].max():.2f} kHz;"
      f" 0.613 V: max |dGM| {e[:, 3].max():.2f} dB, max |dPM| {e[:, 4].max():.2f} deg; g {min(x[0] for x in gs):.2f}-{max(x[0] for x in gs):.2f}, s {min(x[1] for x in gs):.2f}-{max(x[1] for x in gs):.2f}")
print("   below the contour:", {k: f"f_x {v[1]/1e3:.1f} < f_req {v[2]/1e3:.1f} kHz at phi_x {v[3]:.1f} (ratio {v[0]:.3f}), rebuilt GM {v[4]:.2f}" for k, v in ratio.items() if v[0] < 1})
above = {k: v for k, v in ratio.items() if v[0] >= 1}
kmin = min(above, key=lambda k: above[k][0])
print(f"   on or above: {len(above)} points, ratio {above[kmin][0]:.3f} ({kmin}: f_x {above[kmin][1]/1e3:.1f} vs {above[kmin][2]/1e3:.1f} kHz) to {max(v[0] for v in above.values()):.3f}")
call = {k: decide(v[1], v[3]) for k, v in ratio.items()}
print("   decided by f_x:", {c: sum(x == c for x in call.values()) for c in ("meets", "misses", "loop")}, "; by the recorded GM:", {k: pub[k][2] for k in call if call[k] == "loop"})
g, s, r = lim
rv, tv = at(r["rho"], r["f180"]), at(r["ti"], r["f180"])
print(f"7. limiting corner ss / 125 C / 2.97 V: g {g:.3f}, s {s:.3f}: GM {r['gm']:.2f} dB, PM {r['pm']:.2f} deg, fc {r['fc']/1e3:.1f} kHz, f180 {r['f180']/1e3:.0f} kHz;"
      f" rho there {db(rv):+.2f} dB {deg(rv):+.1f} deg; T_i there {db(tv):+.2f} dB; budget {180 + deg(at(t_id, r['f180'])):.1f} deg, allowance {-10 - db(at(t_id, r['f180'])):+.2f} dB")
for tgt in (10.0, 10.0 + tol):
    m = solve(lambda m: loop(g * m, s)["gm"], 1, 3, tgt); x = loop(g * m, s)
    print(f"   loaded gain x{m:.3f} ({db(m):+.2f} dB) gives GM {tgt:.2f} dB: f_x {x['fx']/1e3:.1f} kHz, phi_x {180 + x['th']:.1f}")
x = loop(solve(lambda q: loop(q, s)["gm"], 0.3, 3, 10.0), s)
print(f"   contour at this corner's own s: f_x {x['fx']/1e3:.1f} kHz, phi_x {180 + x['th']:.1f}")
slow = 1.079 ** (math.log(0.99) / math.log(0.9))                                # CC x 0.9 at the slow MIM corner (x 1.1)
for m in (1.079, 1.111, slow):
    x = loop(g * m, s); print(f"   loaded gain x{m:.3f}: GM {x['gm']:.2f} dB, PM {x['pm']:.2f} deg, fc {x['fc']/1e3:.1f} kHz")
R = B.RAMP_SIMULATED_VPP
m = solve(lambda m: loop(g * m, s, R)["gm"], 1, 5, 10.0)
print(f"8. 0.613 V sensitivity: ideal-amplifier loop", {k: round(v, 2) for k, v in B.loop_metrics(f, B.loop_gain(f, ideal, plant, R)).items() if k != "n_unity"},
      f"; limiting corner needs loaded gain x{m:.2f} ({db(m):+.1f} dB), f_x {loop(g * m, s, R)['fx']/1e3:.0f} kHz, for GM 10 dB")
for kk in (2.9e4, 3.7e4):
    gg = solve(lambda q: loop(q, 0.781, k=kk * q * 0.781)["gm"], 0.3, 3, 10.0)
    print(f"9. K {kk:g}: contour at s = 0.781 reads f_x {loop(gg, 0.781, k=kk * gg * 0.781)['fx']/1e3:.1f} kHz; nominal GM {loop(1, 1, k=kk)['gm']:.2f} dB")
sp = lambda gbw: loop(1, 1, a=gbw / (1j * f), k=1e99)
gb = solve(lambda q: sp(q)["gm"], 1e5, 1e8, 10.0)
print(f"10. single-pole stand-in, no output impedance: GM 10 dB at GBW {gb/1e6:.2f} MHz (f_x {sp(gb)['fx']/1e3:.0f} kHz, phi_x {180 + sp(gb)['th']:.1f});"
      f" at 8 MHz: GM {sp(8e6)['gm']:.2f} dB, PM {sp(8e6)['pm']:.2f} deg, fc {sp(8e6)['fc']/1e3:.1f} kHz")
print("11. plant moved over R13's ranges, the 45 rebuilt points of item 6 (model arithmetic, not evidence):")
amp, nom = dict(zip(q2, gs)), dict(plant)
g, s = amp["ss / 125 C / 2.97 V"]
for vin, lf, ce, es in ((5, 1, 6, 5), (5, 1, 4.7, 5), (5, 0.8, 6, 5), (5, 0.8, 4.7, 10), (5, 0.8, 4.7, 5), (5.5, 0.8, 4.7, 5), (5, 1, 12, 5), (5, 1.2, 12, 5)):
    plant.update(vin=vin, lfac=lf, ceff=ce * 1e-6, esr=es * 1e-3)
    i, a = B.loop_metrics(f, B.loop_gain(f, ideal, plant)), {k: loop(*v) for k, v in amp.items()}
    w = min(a, key=lambda k: a[k]["gm"]); m = solve(lambda m: loop(g * m, s)["gm"], 0.1, 5, 10.0); x = loop(g * m, s)
    print(f"   Vin {vin} V, L x{lf}, Ceff {ce} uF, ESR {es} mOhm: ideal fc {i['fc_hz']/1e3:.1f} kHz PM {i['pm_deg']:.2f} | GM {sum(v['gm'] >= 10 for v in a.values())}/45, PM {sum(v['pm'] >= 45 for v in a.values())}/45,"
          f" GM {a[w]['gm']:.2f} ({w}) to {max(v['gm'] for v in a.values()):.2f} dB, PM min {min(v['pm'] for v in a.values()):.2f} | nominal point {loop(1, 1)['gm']:.2f} dB"
          f" | limiting corner needs x{m:.2f} ({db(m):+.1f} dB): f_x {x['fx']/1e3:.0f} kHz, phi_x {180 + x['th']:.1f}, fc {x['fc']/1e3:.0f} kHz; with x1.079: {loop(g * 1.079, s)['gm']:.2f} dB")
plant.update(nom)
```
