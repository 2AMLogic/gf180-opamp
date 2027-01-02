# spec/

Target specification and decision records. Spec changes require a decision record.

- [`target-spec.md`](target-spec.md) — the block's single consolidated
  target-spec table (**RATIFIED (partial)** via
  [`decision-records/0003-target-spec-ratification.md`](decision-records/0003-target-spec-ratification.md)),
  including the non-normative **Consumers** section naming the fleet blocks
  that consume this one, the requirement rows they impose, and the
  structured integrator view (`manifests/integrator.json`).
- [`porting-plan.md`](porting-plan.md) — same-PDK architecture survey against
  `gf180-bandgap`/`gf180-ldo`, and the open-items tracker for topology/CL/
  device-characterization work; §5 records where findings about a consumer's
  own block live (the consumer's tracker, not this repo).
- [`decision-records/`](decision-records/) — one file per decision, following
  [`gf180-bandgap`'s `NNNN-<slug>.md` numbering and
  template](https://github.com/2AMLogic/gf180-bandgap/blob/main/spec/decision-records/TEMPLATE.md)
  (Status / Context / Decision / Alternatives considered / Consequences).
  Currently holds
  [`0001-topology-and-cl.md`](decision-records/0001-topology-and-cl.md)
  (input-pair polarity, output-stage class, cascode-or-not, and `CL`),
  [`0002-performance-target-bounds.md`](decision-records/0002-performance-target-bounds.md)
  (recommended bounds for the performance rows),
  [`0003-target-spec-ratification.md`](decision-records/0003-target-spec-ratification.md)
  (the ratification record and its residual register), and
  [`0004-ngspice-reltol-policy.md`](decision-records/0004-ngspice-reltol-policy.md)
  (the ngspice solver-tolerance convention, mirroring `sg13g2-opamp`'s
  DR-0005; sets no spec row), and
  [`0005-input-common-mode-range-row.md`](decision-records/0005-input-common-mode-range-row.md)
  (**proposed**, issue #60: adds the input common-mode range row from the
  measured 45-point follower-biased ICMR; not ratified before the operator's
  approval of its carrying PR),
  [`0006-cmrr-psrr-bounds.md`](decision-records/0006-cmrr-psrr-bounds.md)
  (**proposed — not ratified**, issue #61: numeric CMRR and PSRR bounds with
  a stated frequency and statistical basis, for two rows DR-3 left `[TBD]`;
  ratified only by the operator's approval of its carrying PR),
  [`0007-noise-offset-requirement-basis.md`](decision-records/0007-noise-offset-requirement-basis.md)
  (**proposed preparation draft**, issue #62: consumer-derived noise/offset
  requirement basis and a bounded validation plan; proposes no number and
  changes no row),
  [`0008-buck-compensation-load-gbw-pm-row.md`](decision-records/0008-buck-compensation-load-gbw-pm-row.md)
  (**proposed preparation draft**, issue #295: states `gf180-buck`'s actual
  type-III compensation load and a bounded validation bench for a
  load-specific GBW/PM row; proposes no number and changes no row, the
  10 MHz / 2 pF row is untouched),
  [`0009-per-figure-passive-scope.md`](decision-records/0009-per-figure-passive-scope.md)
  (**decided**, issue #322, operator ruling 2026-11-23: scopes the
  `slew-swing-power` passive RZ x CC matrix per figure — slew 3 x 3, swing RZ
  only, power neither; changes no spec row),
  [`0010-f6eeac7-evidence-rebase.md`](decision-records/0010-f6eeac7-evidence-rebase.md)
  (**proposed**, PR #526: records the move of 11 rows' cited evidence to the
  `f6eeac7` records and the measured basis for the 350 µW power bound; moves
  no bound), and
  [`0011-metal-stack-and-mim-orientation.md`](decision-records/0011-metal-stack-and-mim-orientation.md)
  (**proposed**, issue #241: the layout's metal stack, `gf180mcuD`, and the
  Miller capacitor's bottom plate on `nz`; changes no spec row), and
  [`0012-offset-limit.md`](decision-records/0012-offset-limit.md)
  (limit **ratified** by the
  [operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944)
  of PR #602; the record's own status line still reads *proposed*; issue #62: the consumer-derived
  input-referred random 3σ limit for the offset row DR-3 left `[TBD]`,
  derived under DR-0007 §4 from the `gf180-bandgap` slot allocation, with
  the measured gap reported as not met and not loosened), and
  [`0013-buck-load-amplifier-requirement.md`](decision-records/0013-buck-load-amplifier-requirement.md)
  (**proposed — not ratified**, issue #295: the later record DR-0008 §§5–7
  call for. From the committed Stage B evidence it derives the
  amplifier-side requirement `gf180-buck`'s type-III loop places on this
  block in that load **at the consumer's nominal plant only**, with the
  consumer's criteria C1–C4 taken as assumptions; reports 42 of 45 PVT
  points meeting them there with the published 1.0 V ramp, three missing
  gain margin by at most 0.35 dB; and names a candidate `CC` re-size for
  that plant with the ratified rows it would re-open. It is not sufficient
  for the consumer's R13, which asks for the margins at L / Ceff / ESR
  tolerance corners: that requirement is left open. It
  changes no row, runs and authorizes no simulation, and the 10 MHz / 2 pF
  row is untouched).
- [`dr0007-offset-proposal.md`](dr0007-offset-proposal.md) — **working
  proposal, pending review and numeric ratification** (issue #62): the
  consumer-derived input-offset candidate for the row DR-3 residual (e2)
  left `[TBD]`, the measured gap at the retained grid's conditions, and the
  dated DR-0007 §7 readiness checklist. It sits outside the numbered
  decision-record index above: it is not a decision record, ratifies no
  number and changes no row. The numbered record it prepared has since
  opened as [`0012-offset-limit.md`](decision-records/0012-offset-limit.md),
  whose offset limit is ratified by the
  [operator's approval](https://github.com/2AMLogic/gf180-opamp/pull/602#pullrequestreview-6502864944);
  the noise row stays `[TBD]`.
- [`offset-closure-plan.md`](offset-closure-plan.md) — **plan — written,
  not executed** (issue #614): the closure study that
  [`0012`](decision-records/0012-offset-limit.md) §6 and the operator's
  ruling of 2026-12-24 call for, toward a superseding sizing record for the
  offset row. It states the limit, the measured 14.839 mV and the 27.9× gap
  with their conditions; how the study will attribute σ among the matched
  groups; the sizing levers and the rows each must hold, with their status;
  a rule fixed before any result for concluding *sizing closes the gap* or
  *a technique record is needed*, the limit unchanged in both; the
  consumers' common modes (1.20 V unmeasured; ≈ 0.705 V unsupported as
  drawn); and every step's estimated cost, each **not yet authorized**. It
  is not a decision record or a sizing record, ratifies nothing, and
  authorizes no simulation, spend or sizing change.
