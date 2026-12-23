# Roadmap

gf180-opamp is a two-stage Miller-compensated op-amp on GF180MCU (3.3 V
primary, 5 V as an unopened stretch row), built to carry a full, reproducible
evidence trail and to expose klayout-tools gaps along the way. The deliverable
it is driving toward is T1 ("sim-validated") on the klayout-tools
design-evidence ladder: all 11 T1 items rendered `met` by `klt signoff` against
a ratified spec, with a composed core layout and post-layout verification.
Today the signoff record renders 4 of 11.

Status as of 2026-12-21, `main` @ `bd4455bb`. This file orders the work; it is
not evidence. The verdict of record is
[`manifests/gf180-opamp.signoff.json`](manifests/gf180-opamp.signoff.json),
tracked in [#7](https://github.com/2AMLogic/gf180-opamp/issues/7); the spec of
record is [`spec/target-spec.md`](spec/target-spec.md) with its
[decision records](spec/README.md); measured results are the append-only
records under [`sim/`](sim/README.md).

## Where it stands

**Schematic-level characterization is broad; two routed sub-blocks exist but
no composed core; the block is below T1 (4 of 11 items met).**

| T1 item | Status in the signoff record | What it waits on |
|---|---|---|
| 1 Design sources | met | — |
| 2 Layout | unmet, `no_evidence` | core layout, #241 |
| 3 DRC clean | unmet, `no_evidence` | #241 |
| 4 LVS clean | unmet, `no_evidence` | #241 |
| 5 Full corner verification vs a ratified spec | unmet, `no_evidence` | per-row citation, #242 (parked on #240) |
| 6 Statistical claims carry Monte Carlo evidence | unmet, `no_evidence` | a ratified statistical row (#62, DR-0006); no issue of its own yet |
| 7 Post-layout verification | unmet, `no_evidence` | `klt pex` on the core, #279 (after #241) |
| 8 Characterization report | met | — |
| 9 Testbenches shipped | met | — |
| 10 Repo hygiene | met | — |
| 11 Power delivery (structural) | unmet, `no_evidence` | `klt erc` on the core, #241 |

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
  experiments were re-run under it (PRs #243 to #294). PR #526 updates
  `sim/report/selection.json`, the characterization report and the signoff
  record to use the re-pin set.
- **Layout.** [`layout/pilot/`](layout/pilot/README.md) holds seven device
  cells with LVS negative controls in `regen.sh`.
  [`layout/first_stage/`](layout/first_stage/README.md) (XM1 to XM5, #328) and
  [`layout/output_stage/`](layout/output_stage/README.md) (XM6, XM7, XMB1,
  XCC, XRZ, #424) are routed, curated-deck DRC clean and LVS match against
  their schematic cuts, each with a negative control. Neither is block layout
  and neither makes an area or T1 claim.
- **Consumer load probe.** [`sim/buck-load-gbw-pm/`](sim/buck-load-gbw-pm/README.md)
  holds two Stage A records of this amplifier in the gf180-buck compensation
  network, the second at the consumer's raised 1.50 V common mode. No row is
  opened.

## Now

1. **Close the PDK re-pin** (#240, PR #526). The operator ruled on 2026-12-06
   that the report verifies store-only evidence by manifest sha256. PR #526
   implements it and switches the report, selection and signoff record to the
   `f6eeac7` records. It is approved and held for the EE ratification key.
   Done when #240 closes; that releases #241 and #242.
2. **Stage B of the buck-load probe** (#295). The 45-point PVT batch of
   DR-0008 section 4 was approved on 2026-12-20 at its pre-submit estimate.
   Done when a Stage B record is committed. It sets no row by itself: a
   derived row, and any re-size, still needs its own ratified record
   (DR-0008).
3. **Offset working proposal for DR-0007** (#62, PR #548). Option (a) was
   selected on 2026-12-19: prepare a consumer-derived offset record with the
   measured gap, noise left pending. PR #548 carries the working proposal and
   ratifies nothing. Done when the proposal is on `main` and its DR-0007
   section 7 readiness table names what still blocks a numbered record.

## Next

- **Full core layout with DRC, LVS and ERC evidence** (#241; T1 items 2, 3, 4,
  11). Compose `layout/opamp_two_stage/` from the two routed sub-blocks and the
  shared generator mappings. Done when the signoff record renders those four
  items `met` and the PDK runset DRC result is recorded beside the
  curated-deck one, as #241's acceptance criteria require (open question 5).
  Carries two decisions the sub-blocks left open: the MIM plate
  orientation (inherited, not decided, per
  [`layout/output_stage/README.md`](layout/output_stage/README.md)) and a
  metal-stack record for `gf180mcuD` in `spec/`.
- **Per-row citation for T1 item 5** (#242). Unblocked when #240 closes. Done
  when the manifest declares the full row set, cites one `klt sim` envelope
  per covered row, and lists the unratified rows as declared gaps.
- **Post-layout delta report** (#279; T1 item 7). Unblocked by #241. Done
  when a `klt pex` report with a delta row per ratified row is cited and its
  `body_bias` status is stated in `manifests/README.md`.

## Later

- **A numbered offset record, then noise.** DR-0007 section 7 sets when the
  numeric record may open. Noise waits on the consumer threshold, share and
  transfer (DR-0007 Q5).
- **T1 item 6.** Needs a ratified statistical row and Monte Carlo evidence
  cited for it. It has no issue; one is split out of #7 once a statistical
  row is ratified.
- **Area row.** `[TBD]` until a composed core exists; area is ratified by the
  usual spec process ([`layout/pilot/README.md`](layout/pilot/README.md)).
- **Load-specific GBW/PM row for gf180-buck.** Follows the Stage B record, by
  its own record.
- **5 V stretch row.** Opens only by its own decision record.

## Blocked and waiting

| Item | Waits on |
|---|---|
| PR #526 (closes #240) | The EE ratification key on its head. Also holds #241 and #242. |
| PR #548 (#62) | A hold on the PR; see its Champion comment. |
| #62 numeric noise and offset bounds | DR-0007 section 7 opening conditions; execution approval for any Stage 1 or 2 run. |
| DR-0005, DR-0006 rows | Ratification; both records read `proposed`. |
| #241 core layout | #240. |
| #242 per-row citation | #240. |
| #279 post-layout delta | #241 and #240. |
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
   or left open until the layout exists?
4. Noise, offset, CMRR and input common-mode are measured at typical passives
   only. Do they need RZ x CC sweeps before T1 item 5 is claimed, or does a
   written argument do?
5. #241's acceptance criteria require DRC clean on the curated deck with its
   coverage gaps quoted, and the PDK runset DRC result recorded beside it.
   [`layout/pilot/README.md`](layout/pilot/README.md) also calls for
   PDK-runset DRC on the whole block, and says the PDK runset is unavailable
   on the workers and is no longer run there. Curated-deck evidence alone
   does not finish #241 as written. Where does the PDK deck run for the core,
   or is #241's acceptance criterion revised?
