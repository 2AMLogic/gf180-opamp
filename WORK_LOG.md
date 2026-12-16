# Work Log

Merged pull requests and closed issues recorded by Guide.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-16

- **PR #539**: chore(loom): resync installed Loom to v0.20.144
- **PR #533**: chore(loom): resync installed Loom to v0.20.136
- **PR #537**: docs: consolidate the layout regeneration setup
- **Issue #536** (closed): Consolidate the layout regeneration setup in one README

### 2026-12-13

- **PR #532**: chore(loom): resync installed Loom to v0.20.125

### 2026-12-08

- **PR #531**: chore(loom): resync installed Loom to v0.20.112

### 2026-12-07

- **PR #529**: chore(loom): resync installed Loom to v0.20.108
- **PR #528**: fix(layout): checker compares the full producer-derived gen_params dict
- **Issue #527** (closed): layout/pilot: check_consistency.py compares only a subset of gen_params, so producer drift in the unnamed keys still passes signoff
- **PR #523**: refactor(layout): drop the checker's mirror of the pilot producer
- **Issue #517** (closed): layout/pilot: drop check_consistency.py's mirror of tools/pilot.py and import the producer's derivation
- **PR #522**: chore(loom): resync installed Loom to v0.20.103
- **PR #521**: refactor(layout): share the schematic-to-generator parameter builders
- **PR #518**: ci(selftest): drop python3-matplotlib from the selftest install and refresh the hash pins
- **PR #514**: chore(loom): resync installed Loom to v0.20.101
- **Issue #519** (closed): Share schematic-to-generator parameters across the three layout producers
- **Issue #485** (closed): Drop the Matplotlib package from selftest CI
- **PR #516**: perf: narrow the report drift-view mutations to the OffsetDriftView tests
- **Issue #513** (closed): ci: run only the drift-view tests for the report mutations in ci_regression_check.sh (~9 min per selftest job)

### 2026-12-05

- **Issue #451** (closed): Guide docs ticks omit the machine-recorded WORK_PLAN check: receipt, permanently disabling the docs-only fast path
- **PR #508**: chore(loom): resync installed Loom to v0.20.92

### 2026-12-04

- **PR #507**: Install Repo Skills 0.27.8
- **Issue #503** (closed): Share AC trace writing and replay in the gain/GBW/PM driver
- **PR #505**: refactor(sim): share AC trace writer and replay in gain/GBW/PM driver
- **PR #502**: chore(loom): resync installed Loom to v0.20.87

### 2026-12-03

- **PR #493**: test(layout): exercise production stage callbacks in the offline pipeline
- **Issue #492** (closed): Use the production pitch and LVS control functions in the offline stage pipeline tests
- **PR #489**: perf(test): reuse the default report across content assertions
- **Issue #487** (closed): Build the default characterization report once for seven content tests

### 2026-12-02

- **PR #482**: test(report): consolidate duplicate report reproducibility check
- **Issue #481** (closed): Consolidate the duplicate report reproducibility test for offset drift
- **PR #476**: refactor: hoist parse_ascii_real_raw into sim/harness, drop dead slew driver loads
- **Issue #475** (closed): Hoist parse_ascii_real_raw into sim/harness.py and drop dead slew_swing_power_driver loads

### 2026-11-30

- **PR #441**: sim: scope slew-swing-power passive axes per figure (DR-0009)
- **Issue #322** (closed): Scope the passive RZ x CC matrix per figure: slew-swing-power re-runs 660 provably identical SPICE cells per full-scope study
- **PR #465**: chore(loom): resync installed Loom to v0.20.59

### 2026-11-29

- **PR #464**: refactor: hoist shared cmrr-mc/psrr-mc bench guard into harness
- **Issue #462** (closed): Consolidate duplicated guard and switch-off helpers between cmrr-mc and psrr-mc drivers
- **PR #461**: refactor(sim): dedupe process_axis and fmt_key into harness
- **Issue #459** (closed): Dedupe fmt_key, process_axis and cmrr/psrr-mc control checks in sim runners
- **Issue #460** (closed): Unify cmrr-mc/psrr-mc control checks (check_switch_off, check_imbalance, clamp_floor)
- **PR #457**: refactor(sim): unify PSRR MC record writer and runner across grids
- **Issue #453** (closed): Collapse the duplicated nominal and full-grid record writers and runners in sim/psrr-mc/run_psrr_mc.py
- **PR #455**: perf(test): build each report scratch copy on first self.root access
- **Issue #452** (closed): Skip unused scratch copies in characterization report tests
- **PR #449**: chore: resync installed Loom surfaces

### 2026-11-26

- **Issue #214** (closed): Remove Loom guard/sweep docs and scripts unrelated to opamp design (~1,060 LOC)

### 2026-11-24

- **PR #446**: layout: hoist the shared 7-step stage pipeline into pilot/tools
- **Issue #445** (closed): Hoist the duplicated 7-step layout stage pipeline shared by first_stage and output_stage
- **PR #443**: refactor: share the layout regen pin gate and stage-tool helpers
- **Issue #439** (closed): Consolidate layout regen.sh pin wrappers and remaining duplicated stage-tool helpers

### 2026-11-23

- **PR #437**: sim/harness: gzip-aware save_point_data/rederive_dat with .dat/.dat.gz round-trip tests
- **Issue #334** (closed): Adopt .dat.gz in the five direct-np.savetxt sim drivers (the deferred ~312 MB half of #321)
- **Issue #321** (closed): Make harness save_point_data/rederive_dat gzip-aware, with a .dat/.dat.gz round-trip test
- **PR #430**: refactor: dedupe run/klt/sha256_file/cut_ref helpers into pilot module
- **PR #436**: layout/output_stage: align the klt pin with pilot and first_stage (1ad4a837f657) and regenerate its evidence
- **PR #435**: sim/report: stage only exercised sample tables and step traces in the test fixture
- **PR #433**: feat: route the first-stage sub-block at a widened diff_pair pitch (DRC clean, LVS match) and bump the klt pin to 1ad4a837f657
- **Issue #429** (closed): Dedupe run/klt/sha256_file/cut_ref helpers across layout stage tools
- **Issue #432** (closed): layout/output_stage: bump the klt pin to 1ad4a837f657 with pilot and first_stage, and regenerate its evidence
- **Issue #434** (closed): Limit report-test sample tables and step-response traces to exercised runs
- **Issue #328** (closed): layout: compose the first-stage sub-block (XM1 to XM5) from the pilot generators with klt DRC and LVS evidence
- **PR #426**: layout: add routed output-stage + compensation sub-block with DRC/LVS evidence
- **Issue #424** (closed): layout: compose the output-stage and compensation sub-block (XM6, XM7, XMB1, XCC, XRZ) from the pilot generators with klt DRC and LVS evidence
- **Issue #340** (closed): Consolidate 8 duplicate claim_record_paths append-only tests into sim/test_harness.py

### 2026-11-19

- **PR #421**: refactor: hoist corner point key/label/stem helpers into sim harness
- **Issue #420** (closed): Remove the gain-driver import from corner indexing in the shared simulation harness
- **Issue #422** (closed): Untracked .loom/account-ranking.codex makes every main-checkout cleanliness check report dirty
- **PR #352**: docs: index DR-0006 and name the PSRR full-envelope study as supplementary evidence
- **Issue #331** (closed): docs: index DR-0006 in spec/README.md and correct the README's passive-corner coverage statement
- **PR #417**: perf(test): stage only the selected PSRR study in report scratch roots
- **Issue #416** (closed): Copy only the selected PSRR study into report-test scratch directories
- **PR #410**: build: gate Loom preflight on offline evidence freshness checks
- **Issue #341** (closed): Run the offline evidence freshness checks in Loom preflight
- **PR #413**: fix: use the bundled signoff checklist
- **Issue #411** (closed): Read the T1 checklist from the pinned klayout-tools wheel

### 2026-11-18

- **PR #406**: ci: report required checks on merge-queue trial merges; fail the evidence gate closed on a missing merge-group base
- **Issue #405** (closed): Merge queue: add the merge_group trigger and adapt the PR-metadata gates

### 2026-11-17

- **PR #401**: chore(loom): resync installed Loom to v0.19.1306
- **PR #399**: fix(sim): discriminate non-done klt job states beneath the psrr execution-log table
- **Issue #375** (closed): sim/psrr: execution-log table renders a bare klt `state` column, outside #365's AC2 grep
- **PR #398**: fix: join state_phrase segments so a units-only exit_reason has no leading separator
- **Issue #394** (closed): sim/harness.py: state_phrase renders a leading `; ` when exit_reason carries only unit counts

### 2026-11-16

- **PR #383**: chore(loom): resync installed Loom to v0.19.1302
- **PR #393**: test: assert cmrr-mc check_plan's off-grid and duplicate-tag branches
- **Issue #385** (closed): sim/cmrr-mc: check_plan's 'chunked but not in the grid' and 'duplicate chunk tags' branches have no test assertions
- **PR #369**: fix(sim): render klt's exit_reason next to state in record execution lines
- **Issue #365** (closed): sim: record/probe exec lines print klt job `state: failed` with no exit-reason context
- **PR #390**: docs: replace ROADMAP backlog enumeration with the loom:issue label query
- **Issue #381** (closed): docs: ROADMAP 'Blocked and waiting' status paragraph enumerates loom:issue numbers that go stale within the hour
- **PR #387**: docs: state in sim/README.md psrr-mc bullet that the nominal record is the selected one
- **Issue #386** (closed): docs: sim/README.md's psrr-mc bullet says the nominal PSRR MC record is "not selected", but selection.json selects it
- **PR #368**: test: pin add_batch_args dest contract for batch_block and submit_request
- **Issue #350** (closed): sim/test_harness.py: pin the add_batch_args dest contract that batch_block()/submit_request() read
- **PR #374**: test: add cmrr-mc mutation entries for chunk-plan and merge guards
- **Issue #366** (closed): sim/ci_regression_check.sh: no deliberate-regression entry proves the cmrr-mc chunk-planner and merge guards have teeth
- **PR #380**: docs: reconcile cmrr-mc prose with the committed-but-unselected 45-point grid record
- **Issue #373** (closed): report: decide whether the full-grid CMRR mismatch record (45 points x N=300) supersedes the nominal record in the characterization report
- **PR #379**: docs: refresh ROADMAP 'Blocked and waiting' status to live backlog state
- **Issue #378** (closed): docs: refresh the stale ROADMAP 'Blocked and waiting' status paragraph (#190 closed, ready issue exists, Now item range out of date)
- **PR #363**: refactor: hoist the CMRR driver's bench-agnostic half into harness and rejection_bench
- **Issue #337** (closed): Stop four benches importing sim/cmrr/run_cmrr.py as a library: hoist its bench-agnostic half into a shared module
- **PR #382**: fix: align pilot consistency mirror's sharing guard and negctl nf pinning with tools/pilot.py
- **Issue #367** (closed): Tighten check_consistency.py's mirror of tools/pilot.py (sharing guard, negctl nf, unknown-schema message)
- **PR #354**: fix: require layout_sha256 present before the pilot negative-control gate trusts it
- **Issue #338** (closed): layout/pilot: negative-control gate's layout_sha256 half is vacuously true if klt stops emitting the field
- **PR #371**: docs: prune completed ROADMAP Now items and cite tracked issues
- **Issue #355** (closed): docs: drop the completed ROADMAP 'Documentation corrections' item once #331 lands
- **PR #362**: refactor: hoist the transient-grid run flow into harness.run_transient_grid
- **Issue #358** (closed): Hoist the duplicated main() orchestration shared by step-response and overdrive-recovery into harness
- **PR #376**: test: pin MODULE_REL to the loaded module in Contract.test_module_contract
- **Issue #360** (closed): MODULE_REL is the one INTERFACE_CONSTANTS entry its own rule does not actually pin

### 2026-11-15

- **PR #370**: sim(cmrr-mc): full-grid mismatch MC record over the 45-point T/VDD grid
- **Issue #98** (closed): sim: CMRR mismatch Monte Carlo over the T/VDD grid (45 points x N=300)
- **PR #357**: test: collapse the three StaleDutTests copies into a shared StaleDutMixin
- **Issue #347** (closed): Collapse 3 duplicate StaleDutTests and fake_pdk copies in runner tests into sim/test_harness.py
- **PR #353**: test: offline layout/pilot consistency check binding evidence to the schematic
- **Issue #330** (closed): test: offline consistency check tying layout/pilot to the schematic netlist and its evidence
- **PR #361**: sim(cmrr-mc): chunk --grid full under the 3600 s fleet job limit with the measured partition-stable seed contract
- **Issue #140** (closed): cmrr-mc: full grid as a single batch request exceeds the 3600 s fleet job limit
- **PR #359**: test: scope measurement-config fingerprint exemptions by (experiment, constant)
- **PR #345**: sim: drop six unread parameters and the unraised GateError from the drivers
- **Issue #351** (closed): Scope NOT_FINGERPRINTED by (experiment, constant) so a shared constant name cannot silently exempt a second module
- **Issue #320** (closed): Remove dead parameters and an unraised exception class in the sim drivers
- **PR #349**: layout: place the first-stage sub-block (XM1-XM5) with clean DRC and a filed routing gap
- **PR #332**: refactor: give every measurement_config one bench/inputs shape
- **Issue #325** (closed): Unify the measurement_config interface: one bench/inputs shape, drop the two shape adapters

### 2026-11-14

- **PR #348**: refactor(sim): collapse 11 hand-rolled --backend/--batch-* CLI blocks into harness.add_batch_args
- **PR #344**: refactor(sim): collapse 12 copied report-test fixtures into one base class
- **PR #342**: test: consolidate the claim_record_paths append-only guard into sim/test_harness.py
- **PR #333**: layout/pilot: run one LVS negative control per device kind from regen.sh
- **Issue #343** (closed): Collapse 12 hand-copied test fixtures in sim/report/test_report.py into one base class
- **Issue #339** (closed): Collapse 11 hand-rolled copies of the --backend/--batch-* CLI block into the harness helper that already exists
- **Issue #329** (closed): layout/pilot: run the LVS negative controls from regen.sh and record them
- **Issue #324** (closed): Remove 8 duplicate copies of the claim_record_paths append-only test; one parameterised copy in sim/test_harness.py
- **Issue #190** (closed): sim: extend PSRR mismatch characterization to the full temperature and supply grid
- **PR #336**: chore: delete the scaffold package.json with its exit-0 test targets
- **PR #327**: docs: roadmap as of 2026-11-13
- **PR #323**: docs: replace the "no grid record" PSRR mismatch status with the landed campaign
- **Issue #335** (closed): Remove the scaffold package.json: its test/check:ci targets exit 0 claiming no tests exist
- **PR #310**: sim: add full-grid PSRR mismatch record and accept display-tied binding corners

### 2026-11-12

- **PR #317**: docs: remove Loom guard/sweep material transferred upstream
- **PR #316**: feat(sim): Stage A re-run at 1.50 V consumer common mode with DC input sweep
- **Issue #313** (closed): Remove Loom guard/sweep orchestration docs and scripts from the opamp repo (~945 LOC)

### 2026-11-10

- **PR #312**: sim: Stage A probe of the op-amp into the gf180-buck compensation load
- **PR #307**: docs(spec): add DR-0008 preparation record for load-specific GBW/PM row

### 2026-11-06

- **PR #305**: refactor(sim): hoist corner-axes dict into harness.corner_axes
- **PR #303**: test(sim): run passive-corner suite in selftest and add mutation check
- **Issue #304** (closed): Hoist the repeated corner-axes dict in sim/*/measurement_config.py into harness
- **Issue #302** (closed): Run sim/test_passive_corners.py in selftest.sh and give passive_corners.py its own teeth check

### 2026-11-04

- **PR #299**: refactor(sim): hoist shared step-response/overdrive-recovery runner skeleton into harness
- **Issue #297** (closed): Consolidate duplicated runner skeleton in step-response and overdrive-recovery into harness

### 2026-11-02

- **PR #294**: sim: re-mint input-common-mode under f6eeac7 as sharded fleet requests
- **PR #293**: sim: add f6eeac7 staged-model re-mints of the single-experiment fleet records
- **PR #291**: sim: re-mint offset-mc full grid under open_pdks f6eeac7
- **PR #290**: sim: psrr-mc manifest names only objects not already tracked in git

### 2026-10-30

- **PR #287**: fix(layout): regenerate pilot evidence under klt 0.8.0 on the curated gf180mcu deck
- **Issue #282** (closed): Regenerate layout/pilot evidence under klt 0.8.0

### 2026-10-29

- **Issue #31** (closed): README: embed the fleet burndown chart (one line)

### 2026-10-27

- **PR #281**: chore(klt): bump pinned klayout-tools to 0.8.0 and regenerate signoff record
- **Issue #280** (closed): Bump klayout-tools pin 0.7.0 → 0.8.0

### 2026-10-23

- **PR #276**: ci: raise selftest job timeout to 60 minutes
- **Issue #275** (closed): ci: selftest 'Prove the selftest can fail' step cancelled at ~30m on docs-only PR #273
- **PR #272**: feat(sim): store new run evidence in the artifact store, commit manifests
- **Issue #271** (closed): Adopt the common artifact store for sim evidence (manifests in git, bytes via klt artifact)

### 2026-10-20

- **PR #269**: refactor(sim): share the MC mismatch-switch guard in harness
- **Issue #226** (closed): Consolidate duplicated sw_stat_mismatch switch guard across four MC runners into sim/harness.py
- **PR #267**: docs(spec): add noise/offset consumer-derived requirement basis (DR-0007 draft)

### 2026-10-19

- **PR #264**: sim: staged-model f6eeac7 re-runs of gain-gbw-pm-mc and cmrr; stage client models inside run_klt_retrying

### 2026-10-18

- **PR #261**: refactor: share retained-CSV loading and CMRR/PSRR figure compare across report crosschecks
- **Issue #260** (closed): Hoist duplicated retained-CSV preamble from five report crosschecks into report_common
- **PR #259**: sim: cmrr-mc Monte Carlo re-run under f6eeac7 with client models staged
- **PR #257**: fix(sim): stage client model files on batch submits and correct the staging note
- **PR #256**: docs(sim): record c6d73a3 vs f6eeac7 model-file comparison and the staging blocker
- **PR #254**: sim: new-pin ICMR, step-response and passive-corner study records (f6eeac7)
- **PR #252**: sim: nominal offset Monte Carlo re-run under open_pdks f6eeac7
- **PR #251**: docs: Guide document maintenance update
- **PR #250**: sim: re-run five cited experiments under open_pdks f6eeac7

### 2026-10-17

- **PR #244**: refactor: hoist MC snapshot writer, request sanitiser and sha256 into harness
- **Issue #238** (closed): Hoist duplicated MC snapshot writer and request sanitiser into sim/harness.py
- **PR #245**: refactor: hoist per-bench fingerprint wrappers into harness.fingerprint_api
- **Issue #237** (closed): Collapse 14 copy-pasted fingerprint wrappers in sim/*/measurement_config.py into a harness factory
- **PR #243**: build: re-pin open_pdks to f6eeac7 via ciel, search ~/.ciel before ~/.volare
- **PR #236**: refactor(sim): hoist corner indexing, point persistence and re-derivation into harness
- **Issue #235** (closed): Hoist transient-runner corner indexing, point persistence and re-derivation loops into sim/harness
- **PR #234**: refactor(sim): hoist MC submit wrapper and scalar parser into harness
- **Issue #232** (closed): Hoist duplicated MC submit() and parse_scalars() into sim/harness
- **PR #230**: refactor(sim): hoist duplicated transient and MC runner helpers into harness
- **Issue #229** (closed): Consolidate remaining byte-identical runner helpers (step-response/overdrive-recovery, MC runners) into sim/harness.py
- **PR #228**: refactor(sim): hoist describe_backend and fmt_finite into harness, use remote_of
- **Issue #225** (closed): Consolidate triplicated describe_backend/_fmt and inline remote lookups into sim/harness.py
- **PR #224**: refactor(sim): remove unused helpers, imports and locals
- **Issue #223** (closed): Remove dead code in sim/: unused helpers, imports, locals
- **PR #220**: refactor(sim): share Ibias/CL testbench override helpers via harness
- **Issue #218** (closed): Consolidate duplicated Ibias/CL testbench override helpers into sim/harness.py
- **PR #221**: refactor: split characterization_report.py into sibling modules
- **Issue #219** (closed): Split sim/report/characterization_report.py (4,915 lines) into sibling modules
- **PR #216**: docs: add owner-mapped handoff for guard-confinement evidence

