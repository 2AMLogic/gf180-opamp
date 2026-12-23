# Roadmap

gf180-opamp is a two-stage Miller-compensated op-amp on GF180MCU (3.3 V
primary, 5 V as an unopened stretch row), built to carry a full, reproducible
evidence trail and to expose klayout-tools gaps along the way. The deliverable
it is driving toward is T1 ("sim-validated") on the klayout-tools
design-evidence ladder: all 11 T1 items rendered `met` by `klt signoff` against
a ratified spec, with a composed core layout and post-layout verification.
Today the signoff record renders 9 of 11.

Status as of 2026-12-23, `main` @ `a6530c6f` plus the post-layout record (#279).
This file orders the work; it is not evidence. The verdict of record is
[`manifests/gf180-opamp.signoff.json`](manifests/gf180-opamp.signoff.json),
tracked in [#7](https://github.com/2AMLogic/gf180-opamp/issues/7); the spec of
record is [`spec/target-spec.md`](spec/target-spec.md) with its
[decision records](spec/README.md); measured results are the append-only
records under [`sim/`](sim/README.md).

## Where it stands

**Schematic-level characterization is broad; the full core is laid out and
passes DRC, LVS and ERC; the ratified rows pass post-layout at their binding
corners; the block is below T1 (9 of 11 items met).**

| T1 item | Status in the signoff record | What it waits on |
|---|---|---|
| 1 Design sources | met | — |
| 2 Layout | met | — |
| 3 DRC clean | met | — |
| 4 LVS clean | met | — |
| 5 Full corner verification vs a ratified spec | unmet, `no_evidence` | per-row citation, #242 |
| 6 Statistical claims carry Monte Carlo evidence | unmet, `no_evidence` | a ratified statistical row (#62, DR-0006); no issue of its own yet |
| 7 Post-layout verification | met | — |
| 8 Characterization report | met | — |
| 9 Testbenches shipped | met | — |
| 10 Repo hygiene | met | — |
| 11 Power delivery (structural) | met | — |

Done and evidenced:

- **Spec.** `spec/target-spec.md` is ratified in part (DR-0003). Gain, GBW,
  phase margin, slew, swing and power are ratified targets. Noise, offset and
  area are `[TBD]`; the CMRR and PSRR bounds (DR-0006) and the input
  common-mode row (DR-0005) are proposed, not ratified. DR-0007 (noise and
  offset basis) and DR-0008 (load-specific GBW/PM row) are preparation drafts
  with no numbers. The 5 V stretch row is unopened.
- **Ratified rows measured.** All six pass at 45/45 PVT points on the
  gm/ID-sized schematic with typical passives. The selected `f6eeac7` records
  (`20261018-215225-119ceb4`, `20261018-215237-119ceb4`) reproduce the graded
  values from `20261010-161514-0127eb7` and `20261010-161852-0127eb7`. The
  supplementary full-envelope studies cover 405 cells each for gain/GBW/PM
  and PSRR and 585 cells for the DR-0009 per-figure slew/swing/power study.
- **Open rows measured, no verdict.** Noise, offset, CMRR, PSRR and their
  mismatch Monte Carlos, input common-mode range and step response. The
  full-grid CMRR and PSRR mismatch records (#98, #190) are committed; the
  report selects the nominal ones ([`sim/README.md`](sim/README.md)).
- **DR-0007 Stage 0.** The offline offset and 0.1 to 10 Hz noise tables are
  committed (#525, #547). Worst random 3 sigma offset on the retained VDD/2
  grid is 14.839 mV
  ([stage 0 record](sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md)).
- **PDK re-pin.** `sim/harness.py` pins open_pdks `f6eeac7` and the cited
  experiments were re-run under it (PRs #243 to #294). PR #526 moved
  `sim/report/selection.json`, the characterization report and the signoff
  record to the re-pin set.
- **Full core layout.**
  [`layout/opamp_two_stage/`](layout/opamp_two_stage/README.md) (#241) places and
  routes all ten devices in one cell. It is curated-deck DRC clean, LVS matched
  and ERC clean, each with a control that fails. The PDK's own DRC deck reports
  only density rules, and its LVS deck matches.
  [DR-0011](spec/decision-records/0011-metal-stack-and-mim-orientation.md)
  records the metal stack and the MIM plate orientation.
- **Pilot and sub-block layouts.** [`layout/pilot/`](layout/pilot/README.md)
  holds seven device cells with LVS negative controls in `regen.sh`.
  [`layout/first_stage/`](layout/first_stage/README.md) (XM1 to XM5, #328) and
  [`layout/output_stage/`](layout/output_stage/README.md) (XM6, XM7, XMB1,
  XCC, XRZ, #424) are routed, curated-deck DRC clean and LVS match against
  their schematic cuts, each with a negative control. Neither is block layout
  and neither makes an area or T1 claim.
- **Post-layout verification.** [`sim/post-layout/`](sim/post-layout/README.md)
  (#279) re-runs the six ratified rows on the netlist `klt pex` extracts from
  the core, against the schematic, at their binding corners. All 24 delta rows
  pass; `body_bias` is `biased`. The deltas are explained leg by leg: a device
  representation effect (an `nf` card is not its fingers to ngspice at
  `nf = 12` and `nf = 24`) accounts for the whole shift of gain, swing and
  power, and the extracted capacitance for the rest of GBW, phase margin and
  slew. The signoff record cites the envelope; 9 of 11 items are met.
- **Consumer load probe.** [`sim/buck-load-gbw-pm/`](sim/buck-load-gbw-pm/README.md)
  holds two Stage A records of this amplifier in the gf180-buck compensation
  network, the second at the consumer's raised 1.50 V common mode. No row is
  opened.

## Now

1. **Stage B of the buck-load probe** (#295). The 45-point PVT batch of
   DR-0008 section 4 was approved on 2026-12-20 at its pre-submit estimate.
   Done when a Stage B record is committed. It sets no row by itself: a
   derived row, and any re-size, still needs its own ratified record
   (DR-0008).
2. **Offset working proposal for DR-0007** (#62, PR #548). Option (a) was
   selected on 2026-12-19: prepare a consumer-derived offset record with the
   measured gap, noise left pending. PR #548 carries the working proposal and
   ratifies nothing. Done when the proposal is on `main` and its DR-0007
   section 7 readiness table names what still blocks a numbered record.

## Next

- **Per-row citation for T1 item 5** (#242). Unblocked: #240 is closed. Done
  when the manifest declares the full row set, cites one `klt sim` envelope
  per covered row, and lists the unratified rows as declared gaps.
- **Post-layout beyond the binding corners.** The item-7 citation (#279) covers
  the six ratified rows at the schematic records' binding corners. A 45-point
  post-layout grid, the unratified rows post-layout, and passive corners on
  the extracted netlist are not measured; each needs its own decision once
  #242 and #62 settle what the rows are.

## Later

- **A numbered offset record, then noise.** DR-0007 section 7 sets when the
  numeric record may open. Noise waits on the consumer threshold, share and
  transfer (DR-0007 Q5).
- **T1 item 6.** Needs a ratified statistical row and Monte Carlo evidence
  cited for it. It has no issue; one is split out of #7 once a statistical
  row is ratified.
- **Area row.** `[TBD]`. The core measures 0.002267 mm² without fill; area is
  ratified by the usual spec process
  ([`layout/pilot/README.md`](layout/pilot/README.md)).
- **Load-specific GBW/PM row for gf180-buck.** Follows the Stage B record, by
  its own record.
- **5 V stretch row.** Opens only by its own decision record.

## Blocked and waiting

| Item | Waits on |
|---|---|
| PR #548 (#62) | A hold on the PR; see its Champion comment. |
| #62 numeric noise and offset bounds | DR-0007 section 7 opening conditions; execution approval for any Stage 1 or 2 run. |
| DR-0005, DR-0006 rows | Ratification; both records read `proposed`. |
| #274 live `klt artifact verify` | The first recorded campaign on a worker with artifact-store access (operator ruling on the issue, 2026-10-24). |

The labelled backlog has ready items; list them with
`gh issue list --label loom:issue --state open`.

## Not planned

- Relaxing a ratified bound to make a result pass, or hand-looped `ngspice`
  grids ([`CLAUDE.md`](CLAUDE.md), [`README.md`](README.md)).
- Mixing 3.3 V and 5 V device flavours in one variant without a record
  ([`CLAUDE.md`](CLAUDE.md)).
- An input-stage re-size for a 0.6 V common mode, or ruling gf180-buck out of
  scope as a consumer (operator ruling on #295, 2026-11-11).
- Any T1 claim before the signoff record renders it.

## Open direction questions

1. Issue #62 records option (a) as selected on 2026-12-19 but "not an operator
   ruling". Does the operator confirm option (a) as the direction for DR-0007?
2. The consumer-derived offset candidate named on #62 is the gf180-bandgap
   slot allocation, 0.5319 mV random 3 sigma. The measured 14.839 mV random
   3 sigma is 27.9 times that, but all 45 points of the retained grid are at
   VCM = VDD/2 (1.65 V at the worst point), so the comparison establishes a
   gap at the measured condition only. Offset at the consumer common mode is
   unmeasured
   ([stage 0 record](sim/offset-mc/records/20261010-185141-e4be1ac-stage0/stage0.md),
   section 6), so ratifying the candidate alone would leave compliance there
   unknown. With a gap shown at VDD/2 and compliance at the consumer common
   mode unknown, is an offset-reduction change to the amplifier in scope for
   this block, or does the consumer slot change?
3. DR-0005 (input common-mode row) and DR-0006 (CMRR and PSRR bounds) have
   read `proposed` since October. Are they to be ratified as written, revised,
   or left open until post-layout results exist?
4. Noise, offset, CMRR and input common-mode are measured at typical passives
   only. Do they need RZ x CC sweeps before T1 item 5 is claimed, or does a
   written argument do?
