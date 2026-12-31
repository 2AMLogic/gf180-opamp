# Work Log

Merged pull requests and closed issues recorded by Guide.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-30

- **PR #643**: Run the characterization report unit suite once per CI event
- **PR #642**: Share the full-grid offset sample CSV serializer with Stage 0
- **Issue #631** (closed): Run the characterization report unit suite once per CI event
- **Issue #636** (closed): Share the full-grid offset sample CSV serializer with Stage 0

### 2026-12-29

- **PR #640**: chore(loom): resync installed Loom to v0.20.203
- **PR #639**: chore(loom): resync installed Loom to v0.20.200
- **PR #638**: chore(loom): resync installed Loom to v0.20.199

### 2026-12-28

- **PR #615**: docs(spec): plan the input-offset closure study for DR-0012
- **Issue #614** (closed): Plan an input-offset closure study for the DR-0012 limit
- **PR #619**: docs(spec): record the DR-0012 offset limit as ratified and grade it (FAIL)
- **PR #635**: chore(loom): resync installed Loom to v0.20.196
- **PR #634**: refactor(sim): share one snapshot writer for both offset Monte Carlo modes
- **Issue #633** (closed): Share one snapshot writer for nominal and full-grid offset Monte Carlo

### 2026-12-26

- **PR #628**: chore(loom): resync installed Loom to v0.20.187
- **PR #627**: chore(loom): resync installed Loom to v0.20.186

### 2026-12-25

- **PR #626**: chore(loom): resync installed Loom to v0.20.184
- **PR #623**: test(sim): share the klt/ngspice/PDK setUpClass across six suites
- **PR #624**: Remove four unused function parameters in gain-GBW-PM drivers and pilot check
- **Issue #621** (closed): Share the klt/ngspice/PDK setUpClass that six sim test suites each copy
- **Issue #620** (closed): Remove four unused function parameters in the gain-GBW-PM drivers and the pilot consistency check
- **PR #617**: refactor(sim): remove the write-only Edge.reversal_pct and Edge.peak_v fields
- **PR #602**: docs(spec): propose consumer-derived input offset 3-sigma limit
- **Issue #613** (closed): Remove two write-only Edge fields in sim/step-response: reversal_pct and peak_v

### 2026-12-24

- **PR #612**: refactor(sim): remove the write-only dwell_s, vout_peak, component_strict and nbytes
- **PR #610**: test(sim): remove the unreferenced high_phase_of and OLD_GAIN_REC
- **PR #608**: test(sim): merge the duplicate SanitiseReportTests classes
- **PR #606**: chore: remove leftover unused constants, helper, parameters and imports (#605)
- **Issue #611** (closed): Remove four write-only dataclass fields in sim/: dwell_s, vout_peak, component_strict, nbytes
- **Issue #609** (closed): Remove two unreferenced test definitions: high_phase_of and OLD_GAIN_REC
- **Issue #607** (closed): Merge the two SanitiseReportTests classes in sim/test_harness.py (the first is shadowed and never runs)
- **Issue #605** (closed): Remove leftover unused constants, a helper, parameters and imports in sim/ and layout/
- **PR #603**: chore(loom): resync installed Loom to v0.20.176

### 2026-12-23

- **PR #598**: docs: note that schematic nf-card figures differ from drawn fingers
- **PR #548**: docs(spec): add offset working proposal and DR-0007 readiness table
- **PR #568**: Bump Repo Skills 0.29.20 -> 0.29.29
- **PR #595**: feat: add klt pex post-layout verification on the ratified rows
- **Issue #597** (closed): docs: state in the sizing notes and sim README that schematic nf-card figures differ from the drawn fingers
- **Issue #279** (closed): T1 item 7 (post-layout verification): klt pex delta report for the op-amp core on the ratified rows
- **PR #593**: fix(spec): correct the [TBD] legend's tracker item-5 routing and title
- **PR #584**: feat: grade T1 item 5 per spec row from klt sim envelopes with limits
- **Issue #592** (closed): docs(spec): stop routing the Area row under tracker item 5 and fix the stale item-5 title in the [TBD] legend
- **Issue #242** (closed): T1 item 5: cite the retained klt sim reports per spec row, with declared gaps for rows not yet covered
- **PR #590**: fix(spec): describe the slew, swing and power benches as committed
- **Issue #591** (closed): ci flake: hosted runner lost communication during 'Cache the gf180mcu PDK' on selftest (45 min hang, no log)
- **Issue #588** (closed): docs(spec): stop calling the slew, swing and power benches remaining
- **PR #587**: fix(spec): describe the committed core layout in the Area row
- **PR #586**: fix(design): run check_dc_op.py at ngspice defaults on any host
- **PR #585**: fix(sim): basename only string artifact values in sanitise_report
- **PR #583**: feat(layout): compose the full op-amp core with DRC, LVS and ERC evidence
- **Issue #582** (closed): spec/target-spec.md still says no layout exists
- **Issue #579** (closed): design: refresh opamp_sizing.md §7 at ngspice defaults and record the wnflag binning behind the output-sink mirror excess
- **Issue #581** (closed): sim/harness: sanitise_report crashes on klt reports with a non-string artifact value (raw_bytes)
- **Issue #241** (closed): T1 items 2, 3, 4, 11: compose the full op-amp core layout from the pilot cells and mint klt DRC, LVS and ERC evidence
- **PR #526**: sim(report): verify store-only evidence by manifest sha256 and select the f6eeac7 re-pin set
- **Issue #274** (closed): Live-verify klt artifact verify on a fleet worker for stored sim evidence (follow-up to #271 / PR #272)
- **Issue #240** (closed): Re-pin open_pdks to f6eeac7 via ciel, with a revision-checked PDK search, before minting layout evidence

### 2026-12-22

- **PR #576**: refactor(sim): hoist the complex rawfile parser into sim/harness
- **PR #575**: refactor: remove four unreferenced constants shadowing live values
- **PR #571**: refactor(layout): run LVS negative controls from the positive request
- **PR #570**: chore(loom): resync installed Loom to v0.20.165
- **PR #567**: chore(loom): resync installed Loom to v0.20.164
- **PR #566**: refactor(layout): share the LVS request builder across layout tools
- **PR #563**: fix(sim): pass region check arguments in Stage A isolation tests
- **PR #561**: refactor(layout): share the negative-control reference mutation
- **Issue #573** (closed): Read buck-load AC traces without loading the gain experiment
- **Issue #572** (closed): Remove four unreferenced constants that shadow live values in the sim drivers and the layout pilot
- **Issue #569** (closed): Run layout LVS negative controls from a copy of the positive request
- **Issue #565** (closed): Share the KLayout LVS request builder across layout regeneration tools
- **Issue #562** (closed): main is red: Stage A test_stage_a.py calls classify() with the pre-#557 signature
- **Issue #559** (closed): Share instance-scoped LVS negative-control reference mutation

### 2026-12-21

- **PR #558**: test: bind routed stage GDS to its committed DRC/LVS evidence in CI
- **PR #557**: fix(sim): classify a missing Stage A operating point as bench fault
- **PR #556**: fix(sim): report a missing or unusable buck-load isolation control
- **PR #555**: fix: select the Stage A case as a unit and render C2 from its sweeps
- **PR #550**: docs: refresh the roadmap to 2026-12-21
- **Issue #554** (closed): Select the buck-load Stage A configuration and its provenance together
- **Issue #553** (closed): Verify the routed sub-block GDS against its committed DRC and LVS evidence in CI
- **Issue #552** (closed): Require a measured plateau rejection for the buck-load isolation control
- **Issue #551** (closed): Classify a missing buck-probe operating point as a bench fault
- **Issue #166** (closed): [title redacted]

### 2026-12-18

- **PR #547**: docs(sim): add offline 0.1-10 Hz noise table and DR-0007 finding note
- **PR #525**: feat(sim): add non-ratifying Stage 0 offline offset evidence
- **Issue #545** (closed): Reconcile offset and noise ratification findings for DR-0007

### 2026-12-17

- **PR #543**: refactor(layout): share compose-request mechanics across stage tools
- **PR #541**: Bump Repo Skills 0.27.8 -> 0.29.20
- **Issue #542** (closed): Share composed-layout routing request assembly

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

