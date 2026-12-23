# Work Plan

Current Loom label state. Tracking and blocked items do not constitute ready work.

<!-- guide:plan-body:start -->
_Generated: 2026-12-23T14:19:51Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#548**: docs(spec): add offset working proposal and DR-0007 readiness table *(held: champion ratification hold)*
- **#568**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#62**: spec: ratify noise band/bound and offset 3-sigma bound via a decision record (DR-3 residuals e1, e2)
- **#242**: T1 item 5: cite the retained klt sim reports per spec row, with declared gaps for rows not yet covered
- **#279**: T1 item 7 (post-layout verification): klt pex delta report for the op-amp core on the ratified rows
- **#295**: Raise the unity-gain bandwidth target to >= 8 MHz for a type-III compensator load

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#62**: spec: ratify noise band/bound and offset 3-sigma bound via a decision record (DR-3 residuals e1, e2)
- **#242**: T1 item 5: cite the retained klt sim reports per spec row, with declared gaps for rows not yet covered
- **#279**: T1 item 7 (post-layout verification): klt pex delta report for the op-amp core on the ratified rows
- **#295**: Raise the unity-gain bandwidth target to >= 8 MHz for a type-III compensator load
- **#588**: docs(spec): stop calling the slew, swing and power benches remaining

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#584**: feat: grade T1 item 5 per spec row from klt sim envelopes with limits

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#548**: docs(spec): add offset working proposal and DR-0007 readiness table *(held: champion ratification hold)*
- **#568**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#62**: spec: ratify noise band/bound and offset 3-sigma bound via a decision record (DR-3 residuals e1, e2) *(curated)*
- **#242**: T1 item 5: cite the retained klt sim reports per spec row, with declared gaps for rows not yet covered *(curated)*
- **#279**: T1 item 7 (post-layout verification): klt pex delta report for the op-amp core on the ratified rows *(curated)*
- **#295**: Raise the unity-gain bandwidth target to >= 8 MHz for a type-III compensator load *(curated)*
- **#588**: docs(spec): stop calling the slew, swing and power benches remaining *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 5 |
| Held, no other bucket | 1 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 2 |
| Curated | 5 |
| Architect / Hermit proposals | 0 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
