# Work Plan

Current Loom label state. Tracking and blocked items do not constitute ready work.

<!-- guide:plan-body:start -->
_Generated: 2026-12-22T00:13:45Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#526**: sim(report): verify store-only evidence by manifest sha256 and select the f6eeac7 re-pin set *(held: champion ratification hold)*
- **#548**: docs(spec): add offset working proposal and DR-0007 readiness table *(held: champion ratification hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#240**: Re-pin open_pdks to f6eeac7 via ciel, with a revision-checked PDK search, before minting layout evidence
- **#562**: main is red: Stage A test_stage_a.py calls classify() with the pre-#557 signature

## Important

`loom:important`; taken before unlabelled work.

- **#62**: spec: ratify noise band/bound and offset 3-sigma bound via a decision record (DR-3 residuals e1, e2)
- **#241**: T1 items 2, 3, 4, 11: compose the full op-amp core layout from the pilot cells and mint klt DRC, LVS and ERC evidence *(held)*
- **#242**: T1 item 5: cite the retained klt sim reports per spec row, with declared gaps for rows not yet covered *(held)*
- **#279**: T1 item 7 (post-layout verification): klt pex delta report for the op-amp core on the ratified rows *(held)*
- **#295**: Raise the unity-gain bandwidth target to >= 8 MHz for a type-III compensator load

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#295**: Raise the unity-gain bandwidth target to >= 8 MHz for a type-III compensator load

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#240**: Re-pin open_pdks to f6eeac7 via ciel, with a revision-checked PDK search, before minting layout evidence — open PR #526 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#62**: spec: ratify noise band/bound and offset 3-sigma bound via a decision record (DR-3 residuals e1, e2)
- **#559**: Share instance-scoped LVS negative-control reference mutation
- **#562**: main is red: Stage A test_stage_a.py calls classify() with the pre-#557 signature

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#563**: fix(sim): pass region check arguments in Stage A isolation tests

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#526**: sim(report): verify store-only evidence by manifest sha256 and select the f6eeac7 re-pin set — closes #240 *(held: champion ratification hold)*
- **#548**: docs(spec): add offset working proposal and DR-0007 readiness table *(held: champion ratification hold)*

## Proposed

Issues carrying `loom:curated`.

- **#62**: spec: ratify noise band/bound and offset 3-sigma bound via a decision record (DR-3 residuals e1, e2) *(curated)*
- **#240**: Re-pin open_pdks to f6eeac7 via ciel, with a revision-checked PDK search, before minting layout evidence *(curated)*
- **#295**: Raise the unity-gain bandwidth target to >= 8 MHz for a type-III compensator load *(curated)*
- **#562**: main is red: Stage A test_stage_a.py calls classify() with the pre-#557 signature *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 2 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 2 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 2 |
| Curated | 4 |
| Architect / Hermit proposals | 0 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
