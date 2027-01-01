# sim/

ngspice testbenches and append-only results.

## One-command driver

- `./characterize.sh` — regenerates every testbench's full PVT-cornered
  evidence (mints new append-only records). Multi-corner grids go through
  `klt sim`, so they run on whichever backend `klt` selects (the Spot batch
  fleet on a dispatch worker via `KLT_SIM_BACKEND=batch`); never hand-loop
  `ngspice -b` over a grid. The offset-mismatch step is pinned to the full
  grid (`--grid full`, issue #167): 45 points × N = 300 = 13 500 units —
  9× the standalone nominal run's 1500 — sharded over 3 fleet jobs.
- `./selftest.sh` — fast check (no records written): the extraction and
  source-guard unit tests plus a single local nominal point.

Mirrors `gf180-comparator`'s `characterize.sh`/`selftest.sh` split. See
`gain-gbw-pm/README.md` for what each currently drives.

## CI selftest

`.github/workflows/selftest.yml` runs `./selftest.sh` on every push to `main`
and every PR: ngspice (apt, `ubuntu-24.04` = ngspice 42), the selftest klt and
the pinned gf180mcu PDK are provisioned, `ci_prereqs.py` fails naming any
missing tool (`klt`, `ngspice`, `xschem`), an xschem other than the pinned
release, or the PDK with every path searched, and
`SIM_REQUIRE_PREREQS=1` turns the suites' skip-when-unavailable paths (PDK /
klt / ngspice / committed gain dataset) into failures; local runs without the
variable still skip. `ci_regression_check.sh` then breaks a copy of a testbench source guard
and an extraction in each simulator-free experiment (including
`ibias-cl-sensitivity`) and in the shared `harness.py` and `passive_corners.py`
modules (each via its own suite, `test_harness.py` and
`test_passive_corners.py`) on purpose, and requires the relevant unit suite to fail. The selftest also runs `report/spec_citation_check.py` (issue #112,
no simulator): every record cited in the Status column of
`spec/target-spec.md` §2 must exist, and must be the record
`report/selection.json` selects for that row's experiment unless its clause
labels it `superseded`/`historical` or the `passive-corner` study (records of
another experiment, such as the CMRR row's `cmrr-mc` record, are checked for
existence only); `ci_regression_check.sh` proves it can fail. The job fails if it leaves any file modified or created (no
`records/`). It never runs a PVT/Monte Carlo grid and needs no credentials.

The selftest also runs `ci_netlist_check.py` (issue #76): it exports
`design/opamp_two_stage.sch` with xschem into a scratch temp dir and compares
it with the committed `design/netlist/opamp_two_stage.spice`, ignoring only the
checkout-specific `** sch_path:` comment. Missing xschem, a failed or empty
export, a missing symbol or an empty subcircuit fail it. Reproduce locally
with `python3 sim/ci_netlist_check.py` (tests: `python3 sim/test_netlist_check.py`);
a mismatch means regenerate the netlist per `design/README.md`.

It also runs `python3 ../design/check_dc_op.py` (issue #96), the schematic
bias/convergence smoke check (one nominal local ngspice point; the selftest
fails if it exits non-zero). It writes nothing unless `--deck` is passed, which
the selftest does not do, so the checkout stays clean.

**xschem pin: 3.4.7**, built from upstream commit
`92dd8fe5f4d5c1057489710d8a22f18fdc9d7ed0` (what tag `3.4.7` points at),
not from apt (ubuntu-24.04 ships 3.4.4, which formats the export differently).
Three places hold it and must agree: `selftest.yml` `SELFTEST_XSCHEM_VERSION`
(plus `XSCHEM_COMMIT` for the source build, cached on that commit), and
`ci_netlist_check.py` `PINNED_XSCHEM_VERSION`. `ci_prereqs.py` fails if the
workflow variable disagrees with the constant or if `xschem --version` on
PATH is not `XSCHEM V3.4.7`; `ci_netlist_check.py` also stops with exit 2 on
a version mismatch instead of reporting a diff. `test_netlist_check.py`
checks the workflow pin statically and the version gate with fake xschem
binaries. To get the pinned xschem locally (build deps as in the workflow;
installs to `/usr/local` unless you pass `--prefix`):

```bash
git init xschem-src && cd xschem-src
git remote add origin https://github.com/StefanSchippers/xschem.git
git fetch --depth 1 origin 92dd8fe5f4d5c1057489710d8a22f18fdc9d7ed0
git checkout FETCH_HEAD
./configure && make -j2 && sudo make install     # or ./configure --prefix=$HOME/xschem-3.4.7
xschem --no_x -q --version | head -1             # must print XSCHEM V3.4.7
```

**Two distinct klt pins** (do not conflate):

| Where | Pin | Role |
|---|---|---|
| `selftest.yml` `SELFTEST_KLT_VERSION` | `klayout-tools==0.8.0` | client that runs the smoke simulations |
| `signoff.yml` | `klayout-tools==0.8.0` | grader whose output must reproduce `manifests/gf180-opamp.signoff.json` |

Bump each independently; the signoff pin moves only with a regenerated record
(`manifests/README.md`). **The 0.8.0 client no longer runs on the batch
fleet** (2026-12-23): the fleet's runner now reports `artifacts.raw_bytes`
beside each artifact path, and a 0.8.0 client stops on that integer while
collecting a finished job (fixed in klt after 0.8.0). Multi-corner requests
from this repo therefore need a later `klt` as the submitting client;
`sim/post-layout/` uses `klayout-tools==0.10.0` for its `klt sim` requests
while `klt pex`, `klt extract` and the signoff grading stay on the 0.8.0 pin.
`harness.sanitise_report` passes the `raw_bytes` entry through. The PDK pin is `GF180_PDK_REV`, which must equal
`harness.py`'s `PINNED_PDK_REV`. The `~/.ciel` cache is keyed on that
revision, but the key is not trusted as proof of the contents:
`ci_prereqs.py` reads the selected PDK's `SOURCES` file and fails, with
expected/actual hashes, unless its `open_pdks` revision is exactly the
pinned full hash (a missing `SOURCES` or one without an `open_pdks` line is
unknown provenance and also fails). `ci_pdk_rev_check.sh` proves that gate
on scratch fixtures in the ciel layout (pinned passes; wrong revision,
pinned-named dir with wrong contents, and unknown provenance fail; a stale
`~/.volare` tree at the old revision never shadows the pinned `~/.ciel`
tree) and in the legacy volare layout, without needing the real PDK. ciel
itself is pinned (`CIEL_VERSION`, 2.6.1, root `~/.ciel`).

Reproduce locally (needs `klt`, `ngspice`, xschem 3.4.7 (above), numpy, and the PDK; the selftest
does not plot, so only the full characterization runs need matplotlib, issue #485):

```bash
ciel enable --pdk-family gf180mcu -l gf180mcu_fd_pr f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7
python3 sim/ci_prereqs.py
sim/ci_pdk_rev_check.sh
SIM_REQUIRE_PREREQS=1 sim/selftest.sh
sim/ci_regression_check.sh
git status --porcelain   # must be empty
```

## Evidence append-only guard

`CLAUDE.md` says `sim/` results are append-only. `harness.py` enforces that at
write time; `sim/ci_evidence_append_only.py` (stdlib only, issue #159) enforces
it on committed history. Any file under `sim/<exp>/` with a directory component
`records`, `corners`, `netlist-snapshots` or `probes` (any depth, so
`gain-gbw-pm/fixed-vcm/*` is covered) may only appear with git status `A`; `M`,
`D`, `T`, `U` (and renames, via `--no-renames`) fail naming the file. PRs diff
`origin/<base>...HEAD` (`--base`); pushes diff `<before>..HEAD` (`--before`,
all-zero falls back to `HEAD~1`). Unresolvable history exits 2, never passes.
A legitimate correction needs one line in `sim/evidence_append_only_allowlist.txt`:
`<exact path>  #<authorizing issue>` (malformed or issue-less entries fail).
Run locally: `python3 sim/ci_evidence_append_only.py --base origin/main`.

## Evidence bytes go to the artifact store (issue #271)

New runs no longer commit `corners/<run-id>/`. Drivers claim a run with
`harness.claim_run_paths` (which fails closed before any simulation if
`$KLT_ARTIFACT_BROKER` is unset, `klt artifact put` is missing or the broker
refuses), write their corner files to the git-ignored scratch path it returns
(`sim/build/<bench>-<run-id>/`), write `records/<id>.md` and the netlist
snapshot as before, and then call `harness.finalize_run_evidence`. That stores
the scratch tree with `sim/evidence_store.py`, commits
`manifests/artifacts/<bench>-<run-id>.manifest.json` and appends a "Stored
evidence" table to the record. If the store fails, the record, snapshot and
plots the run wrote are removed, the scratch bytes are kept, and the driver
exits nonzero. `sim/ci_artifact_manifests.py` checks the manifests in CI (see
[`manifests/artifacts/README.md`](../manifests/artifacts/README.md)); the
append-only guard above still covers the committed records and snapshots.

## Shared harness module

`harness.py` is the one master copy of the cross-experiment sim-harness
helpers — gf180mcu PDK discovery (`find_pdk`), ngspice version provenance,
append-only record-id allocation, and the per-corner ngspice deck executor.
Since issue #58 it also holds the `klt sim` wrapper every experiment driver
uses — `KltError`, `run_klt` (optional `env`), `run_klt_retrying` (re-submits
only a capacity-refused batch submit; never changes backend), `remote_of`,
`klt_version`, `batch_block`, `sanitise_report` — plus `claim_record_paths`
(append-only record paths; `plots=False` for an experiment without plots)
and `load_dut_text` (the committed DUT export, wrapper-normalised).
Every runner (`design/check_dc_op.py`, every `sim/<experiment>/run_*.py`)
imports it; deck composition, testbench guards, extraction and plotting stay
per-experiment. Since issue #337 it also carries the bench-agnostic
frequency-domain extraction helpers every AC bench validates with —
`ExtractionError`, `check_axis`, `same_axis`, `finite`, `db`, `interp_db` —
and the grid-run plumbing `run_grid_modes` / `require_plotting` / `work_dir`,
hoisted out of the CMRR driver, which the psrr and input-common-mode drivers
previously loaded as a library to reach them. `run_grid_modes` takes its
corner axes and its bench collaborators (`materialise`, `with_servo`,
`ac_request`, testbench, guard) as explicit parameters, so a bench supplies
its own axes instead of running CMRR's. It also holds the bench-agnostic
ngspice ASCII real rawfile parser `parse_ascii_real_raw` (`.tran` / `.dc`;
deferred `numpy` import) that `read_raw` calls, so `read_raw` loads no bench
driver; `run_slew_swing_power.py` re-imports the name unchanged. Its complex
(`.ac`) counterpart `parse_ascii_complex_raw` sits next to it since issue #573
(same deferred import): `run_gain_gbw_pm.py` re-imports the name unchanged for
the CMRR and input-common-mode drivers, and the buck-load Stage A reader calls
it directly instead of loading the gain driver to reach it. Since issue #648
it also holds `run_klt_resubmitting`, the loop that re-submits a sharded
request whole while its report says a shard's fleet launch was refused
(`lost_shard_refusals`): the offset-mc and psrr-mc `--grid full` paths call it
instead of each carrying a copy, and each still decides for itself what an
exhausted `--batch-submit-retries` budget means (offset-mc keeps the report
and lets extraction reject the missing samples; psrr-mc raises `KltError`).

This **reverses the earlier copy-not-import convention** (each runner
carrying its own copy of these helpers) per issue #30 and its operator
ruling of 2026-10-02: the copies had drifted — `find_pdk`'s failure
guidance lost the pinned PDK revision in two of three copies — and the
per-bench copying would have multiplied that drift across every future
classic-row testbench. The canonical variants kept in `harness.py` resolve
both recorded drifts. Per REUSE.md (rule 9) no fleet-level harness master
exists to take by pinned reference (`gf180-bandgap/sim/harness` is
single-consumer in-tree; no `reuse.lock.json` pins it), so this repo's
module is the master — and a fact-check for stamped copies in the twin
repos found none to stamp: `sky130-opamp` already extracted its own
`sim/lib/spice_harness.py`, `sg13g2-opamp` has no Python PDK-discovery
layer, and the PDK-discovery core is gf180mcu-specific (per-PDK harness
material is per-repo by design under REUSE.md's two-PDKs rule).

## Shared rejection-bench library

`rejection_bench.py` (issue #337) is the shared library of the
frequency-domain **rejection** benches (CMRR, PSRR, and input-common-mode's
PDK/execution record lines): the record-writing helpers
(`worst_case`, `fmt_db`, `klt_pdk_version`, `pdk_lines`, `execution_lines`,
`save_mode_point`, `save_local_runs`, `save_mode_point_vec`,
`request_comment`, `write_snapshot`, `build_plots_rejection`) and the table
emitters (`figure_table`, `worst_table`). They are rejection-bench
machinery, not cross-experiment harness material, so they live here rather
than in `harness.py`; the grid axes, nominal point and point formatting are
sourced from the gain driver exactly as the benches source them. They lived
in `sim/cmrr/run_cmrr.py` since issue #39, which forced the psrr and
input-common-mode drivers to load the CMRR driver as a library to reach
generic plumbing — a change to the CMRR bench could not be reasoned about
from `sim/cmrr/` alone. `load_sibling` itself is retained for *measurement*
reuse (issue #68); what stopped is benches reaching into another bench for
plumbing. Unit tests: `sim/test_rejection_bench.py`.

## Solver tolerance convention

Every deck under `sim/` runs at ngspice's default solver tolerance — no
`reltol`, `abstol`, or `vntol` override line in any `.spice` file or
`.spiceinit`. See
[`spec/decision-records/0004-ngspice-reltol-policy.md`](../spec/decision-records/0004-ngspice-reltol-policy.md)
(mirrors `sg13g2-opamp`'s DR-0005) for the rationale and the screen any
future tightening proposal must clear before a deck may add one.

## Characterization report

`report/characterization_report.py` aggregates the committed records into one
report per spec row (`reports/characterization-report.md` and `.json`). It
reads only committed Markdown records and `spec/target-spec.md`; it never runs
a simulator or touches the network, and its output is byte-identical for
identical inputs (sorted keys, no timestamps/hostnames/absolute paths).

- Selection is explicit: `report/selection.json` lists one record per
  experiment. `slew-swing-power` may instead name a record per row
  (`{"power": ..., "slew": ..., "swing": ...}`), because a record of it can
  judge a subset of its three rows (`--figures`); a record selected for a row
  it did not judge is an error. A record that a sibling record `**Supersedes**` is rejected
  (opt in knowingly with `allow_superseded`); records measuring different DUT
  versions (compared on the 16-hex normalised-netlist prefix) are rejected
  with exit 2.
- Every row of `spec/target-spec.md` Sec. 2 appears, plus a post-layout line.
  Status is `measured-verdict` (ratified bound + a record that judged it),
  `measured-no-bound` (worst value shown, bound open, never a verdict),
  `not-measured` (no committed record) or `proposed-not-graded` (the row's
  bound is tagged in-row "proposed, not ratified" by a decision record, e.g.
  DR-5's input common-mode range; no verdict, counted neither as judged nor as
  not measured, the spec's status text is reproduced verbatim). Coverage, limitations, per-source
  sha256, DUT hash, PDK revision and tool versions are listed.
- Existing records have no structured sidecars, so the verdict/worst-case
  lines are extracted from the Markdown (cross-checked against each record's
  own per-point table); historical records are never modified.
- Input common-mode range (issue #90): the selected `input-common-mode`
  record is attached to DR-5's `proposed-not-graded` row as information only
  (no verdict, no worst value beside the proposed bound, still outside the
  ratified counts). The report re-derives the conservative common interval
  (every disjoint component kept apart, never bridged), its edge-binding
  corners and brackets, the transition resolution, the explicit 1.20 V sample
  at every point and the smallest 1.20 V saturation margin from the record's
  per-point tables. It cross-checks the figures, including the worst gain and
  margin inside the common interval, against the retained
  `input-common-mode/corners/<rid>/samples.csv` wherever the bytes are
  available and reports the file's sha256. A disagreement, a malformed or
  overlapping interval, or a missing CSV without a pin is an error.
  Without a selected ICMR record the row stays explicitly missing. The
  report never infers measurements from the spec status text. ICMR is
  instrumented for measurement-configuration freshness since issue #180 (the
  selected record, the issue #240 re-pin `20261102-223808-79ec73a`, carries
  the fingerprint and is current; a record without one is reported as
  unknown). If DR-5 is ratified (the in-row tag removed) while an
  ICMR record is selected, generation fails until the report learns to grade
  the row.
- Retained evidence and how it is pinned (issue #240, operator ruling
  2026-12-06 option a): a cross-check reads a record's retained bytes
  from the cited path in the checkout or a tracked copy the record declares
  byte-identical. Every resolved file must match any SHA-256 explicitly
  stated for it in the record's `## Stored evidence` section. A file listed
  as stored needs a matching manifest entry. Local bytes at a cited path
  must match the manifest entry or declared tracked copy when applicable.
  Matching local copies keep the same evidence citation. The report
  re-derives its cross-checks where bytes are available. For a store-only
  file it verifies the manifest pin
  and discloses that verification where the file is used. The JSON report
  lists standalone files and aggregate study directories under
  `retained_evidence` with its `pinned_by` (`committed bytes`, `tracked
  byte-identical copy` or `artifact manifest`), the Markdown carries the
  one-line count, and the report text follows the pin, so a checkout that
  fetched the stored bytes renders the same bundle. `--require-retained`
  refuses any store-only file whose bytes are not in the checkout: the full
  byte re-derivation for a host that fetched the missing files. From the
  repository root, run the command printed for each missing object,
  `mkdir -p "<cited-path-parent>" && klt artifact get "<manifest>#<name>" -o "<cited-path>"`.
- Derived offset temperature drift (issue #184): the report section
  "Offset temperature drift and systematic-vs-statistical split" is computed
  offline from the selected offset-MC record's per-point table at its
  published precision, including the independently rounded 3 sigma and
  |mean| + 3 sigma columns. The report cross-checks that table against the
  per-sample CSV wherever the sample bytes are available. For committed
  samples and declared tracked copies, it checks whether a sample index
  reuses a mismatch seed across temperatures at the same process corner and
  supply. A manifest pin leaves seed independence unknown. For each corner
  and supply the report lists the mean offset at each temperature with its
  standard error sigma/sqrt(N), the end-to-end, least-squares and per-segment
  drift in uV/C with standard errors
  (a drift within 2 standard errors is labelled *unresolved*, not a number to
  quote), sigma versus temperature, and the worst |mean| + 3 sigma split into
  its systematic (|mean|) and statistical (3 sigma) parts. The grid has only
  three temperatures (-40/27/125 C), so the drift is a two-segment description
  of the measured points: it is never extrapolated, and curvature inside a
  segment is not resolved. The input CSV and record hashes are in the report
  JSON and the evidence sidecar, and `--check` covers the section.
- Measurement-configuration freshness (issue #85), additive to the DUT gate:
  a record may carry a versioned `**Measurement fingerprint**` header line
  plus the canonical inputs it hashes (`## Measurement fingerprint inputs`).
  The report verifies the inputs hash to the stated value, recomputes the
  CURRENT effective inputs offline (`sim/<experiment>/measurement_config.py`
  plus the committed bench) and rejects a mismatch like a stale DUT, naming
  the experiment to rerun and the input groups that changed (`--archival`
  downgrades it to a disclosed limitation). Normalisation (`harness.py`,
  `canonical_bench_lines`): comments, blank lines, whitespace, case and
  `.include` paths are ignored; values are not numerically re-parsed. Excluded:
  record IDs, workspace paths, backend/retry options, extraction code. Instrumented
  experiments (issues #85, #89, #180): `gain-gbw-pm`, `noise`, `offset-mc`,
  `cmrr`, `psrr`, `slew-swing-power` and `input-common-mode`, each with a stdlib
  `sim/<experiment>/measurement_config.py` that its runner imports its
  fingerprinted constants from (one source; per-experiment tests compare the
  runner's klt request with the fingerprint inputs, and
  `sim/test_measurement_config.py` fails when a configuration constant does
  not move the fingerprint). Beyond the bench and corner/model axes each
  fingerprints what is specific to its figure: noise bands, spot frequencies
  and fit window; offset-MC sample count, seed, `vary` mode and the
  `sw_stat_mismatch` switch; CMRR/PSRR excitation modes, servo and isolation
  settings and the operating-point print; slew/swing/power timing, sweep and
  criterion settings **per figure** (the record retains only the figures it
  measured, so a power-only record never certifies slew or swing
  configuration, and the report recomputes exactly that figure set);
  input-common-mode the 0.1–10 Hz `.ac` stop plus its appended operating-point
  print (with device currents) and the coarse VCM scan / refinement policy
  (its excitation, servo, isolation and device set are the CMRR config's
  objects, and its grid start/density the gain config's — one source per
  shared bench). The ICMR bench-validity / range-grading settings (plateau
  band and flatness tolerance, saturation and follower-output tolerances,
  input-current floor, control tolerances, the 60 dB bound) are read only
  after a simulation and stay outside the fingerprint: an extraction-only fix
  needs no new simulation. Records
  written before the migration, and every older record, are reported as
  "measurement-configuration freshness unknown" (per source, per row and in
  the report limitations), never as current. Every
  `measurement_config.py` now exposes the same interface (issue #325 finished
  the migration and removed the single-bench adapters). To add a further
  experiment, give it a `measurement_config.py` exposing `EXPERIMENT`,
  `FINGERPRINT_VERSION`, `MODULE_REL`, `TESTBENCHES_REL` and
  `inputs(texts, retained)` (see `noise/measurement_config.py`), emit the
  header line and inputs block from its driver
  (`harness.fingerprint_header_lines` / `fingerprint_inputs_section`), add it
  to `EXPERIMENTS` in `test_measurement_config.py` (enforced: the contract and
  completeness tests must see every module on disk), and register it in
  `MEASUREMENT_CONFIG`.
  Historical
  records are never edited and no historical fingerprint is fabricated.
- CMRR-MC and gain/GBW/PM-MC (issue #197) are registered in `MEASUREMENT_CONFIG`
  with `sim/cmrr-mc/measurement_config.py` and
  `sim/gain-gbw-pm-mc/measurement_config.py`, which their runners import
  (conditions, Monte Carlo count/seed/`vary`, the mismatch switch, the
  control-language tail, figures and floor, inherited bench/sweep/corner/model
  inputs). New records of either carry the versioned fingerprint; the
  committed records predate it, are not edited, and stay reported as
  freshness unknown (no fingerprint is back-filled). Tolerances, probe sizes
  and backend/retry options stay outside. Rerunning the campaigns to obtain
  fingerprinted records is a separate decision.
- Supplementary passive-corner studies (issue #121): the RZ x CC side
  studies (`run_gain_gbw_pm.py --passive-corners`,
  `run_slew_swing_power.py --passive-corners`) are selected explicitly under
  `supplementary` in `selection.json`
  (`gain-gbw-pm-passive-corners`, `slew-swing-power-passive-corners`), never
  under `experiments`. The report hashes each selected study, checks it is a
  study record of its experiment (title), not superseded, of the same DUT as
  the selected records and the current netlist, and judged against the
  current ratified bounds; it parses every RZ x CC table (a missing,
  duplicate or malformed cell, or a per-cell PASS/FAIL that contradicts its
  value beyond display precision, is an error) and re-derives each figure's
  pass count, worst cell and range, which must agree with the study's verdict
  header. The derived observations appear in a separate "Supplementary
  passive-corner studies" section and as row-detail notes of the rows they
  inform; they never change a row's verdict, points or the ratified-row
  summary, and the stated scope is part of every observation: the limited
  keys (3 MOS/T/VDD points x 3 RZ x 3 CC = 27 cells) are not a full
  passive-by-PVT cross product, while the `-full` keys (issue #150,
  `gain-gbw-pm-passive-corners-full`, `slew-swing-power-passive-corners-full`;
  `--passive-scope full`) are the 5 x 3 x 3 x 9 = 405-cell envelope. A record
  selected under a key of the other scope is an error. Measurement-configuration
  freshness follows the same policy as selected records (stale: error unless
  `--archival`; unknown: disclosed).
- Bound-free PSRR passive study (issue #173): the full 405-cell PSRR RZ x CC
  study (`run_psrr.py --passive-corners --passive-scope full`, issue #155) is
  selected explicitly under `psrr-passive-corners-full` and attached to the
  PSRR row as measured information with NO verdict: the row's DR-6 bound is
  proposed, not ratified, so the adapter reads no bound (if the row is ever
  ratified while the study is selected, generation fails until the report
  learns to grade it). The population comes from the record's hash-verified
  fingerprint inputs (`passive_study`, so the passive section map and factors
  follow the freshness policy); the per-cell table must hold exactly those
  405 cells (missing, duplicate, unexpected, malformed or nonfinite cells are
  errors) and `corners/<rid>/partitions.json` must cover them exactly per
  excitation. PSRR+ / PSRR- at 1 kHz and 10 kHz are re-derived from the
  retained `<cell>.psrr.dat` curves (aggregate sha256 reported), checked
  against the rounded table, the binding-cell and delta tables (a misnamed or
  wrong extremum is an error; ties at retained precision are accepted) and
  the selected 45-point PSRR record's typical-passive worst values. The
  report shows worst / best cells, the worst over the typical-passive cells,
  the passive shift of the worst case and the deltas versus typical passives,
  plus the study's own limitations (matched devices, bias-generator supply
  sensitivity excluded, no passive mismatch or layout parasitics,
  client-versus-fleet provenance); the evidence sidecar lists it under
  `report_supplementary` as ungraded. The primary PSRR selection and the
  graded counts are unchanged.
- Ungraded follower step-response study (issue #198): the retuned follower
  step record (`step-response/`, issue #113) is selected explicitly under
  `step-response-follower` (optional; omitting it only adds a limitation).
  Settling and overshoot have NO spec row, so the study informs no row and
  carries no verdict; it is shown in its own ungraded section. The report
  checks the record's DUT (the pre-retune record fails as a stale/mismatched
  DUT) and its step measurement fingerprint (a changed bench, timing, band or
  tolerance is stale). The population comes from the hash-verified
  fingerprint corner axes; the per-point table must hold exactly those 45
  points (missing, duplicate or unexpected points are errors). Rising and
  falling overshoot, settling to the 1 % and 0.1 % bands, monotonicity and
  validity are re-derived offline from the retained `corners/<rid>/*.dat`
  transients (aggregate sha256 reported) with the runner's rules and checked
  against the rounded per-point table, the result summary and the worst-points
  table. A not-settled result stays the named status `not settled` (counted
  and listed, never zero or omitted); invalid points are counted and excluded
  from the worsts. The sidecar lists it under `report_supplementary` as
  ungraded with no rows.
- Regenerate: `python3 sim/report/characterization_report.py` (after editing
  `selection.json`); verify the committed copy: `... --check` (exit 1 if
  stale). `characterize.sh` ends with `--latest --update-manifest`, selecting
  the newest record of each experiment (for `slew-swing-power`, the newest
  record that judged each row; side-study records such as the gain-gbw-pm, slew-swing-power and PSRR
  `--passive-corners` studies are never selected by recency, and the manifest's
  explicit `supplementary` selection is carried over unchanged); `selftest.sh` runs
  `report/test_report.py` and `--check`.

## Experiments

- [`gm-id-characterization/`](gm-id-characterization/README.md) — gf180mcu
  3.3 V MOS (`nfet_03v3`, `pfet_03v3`) gm/ID, gm/gds and fT vs overdrive,
  across the `typical/ff/ss/fs/sf` process corners at −40/27/125 °C. The
  first characterization study for this block (`CLAUDE.md`'s "gm/ID first"
  ordering, issue #10) — fed the topology/sizing decisions
  ([DR-0001](../spec/decision-records/0001-topology-and-cl.md),
  [`design/opamp_sizing.md`](../design/opamp_sizing.md)) and
  `spec/target-spec.md` §1's corner-grid row. (Predates
  `characterize.sh`/`selftest.sh`; still run directly per its own README.)
- [`gain-gbw-pm/`](gain-gbw-pm/README.md) — open-loop DC gain, GBW and phase
  margin of the **committed sized schematic**
  (`design/netlist/opamp_two_stage.spice`, instantiated as
  `opamp_two_stage`; the testbench declares no transistor) across the full
  ratified grid — `typical/ff/ss/fs/sf` × −40/27/125 °C × 2.97/3.30/3.63 V,
  45 points expressed as one `klt sim` request — with a per-row verdict and
  binding corner against the ratified bounds in `spec/target-spec.md` §2, a
  feedback-isolation study and deterministic negative controls. The repo's
  first circuit-level spec-row evidence (issues #19, #38; tracker #7
  items 5 and 9). Selected record
  [`20261018-215225-119ceb4`](gain-gbw-pm/records/20261018-215225-119ceb4.md),
  the open_pdks `f6eeac7` re-pin counterpart of `20261010-161514-0127eb7`
  (issue #240; measured on the #42 compensation retune, RZ 11.23 kOhm / CC 0.578 pF):
  gain, GBW and phase margin pass at 45/45 points (worst 93.79 dB, 11.910 MHz,
  71.99 degrees, unchanged from the `c6d73a3` record). The pre-retune design missed PM at 30/45 points (worst 57.34
  degrees; records `20261009-055759-2524b3e`, `20261010-020141-1e51d1c`,
  retained unchanged).
  Opt-in `--vcm-fixed 1.20` re-runs the 45 points with the input common mode
  held at the LDO consumer's 1.20 V instead of VDD/2 (issue #125; diagnostic
  record under `gain-gbw-pm/fixed-vcm/`, default records untouched; evidence for
  #42, no consumer contract).
- [`offset-mc/`](offset-mc/README.md) — mismatch Monte Carlo of the
  **input offset** of the committed sized schematic (unity follower, DC):
  `typical/ff/ss/fs/sf` × N = 300 at 27 °C / 3.30 V, one `klt sim`
  `monte_carlo` request (1500 units on the batch fleet; the standalone
  default — `characterize.sh` pins `--grid full` for the 45-point × 300 =
  13 500-unit grid, issue #106/#167), per-corner mean,
  sigma, 3 sigma and worst corner, with a switch-off control, an imbalance
  control and the PDK mismatch-model audit. Statistical basis for the offset
  row; proposes no bound (issue #45; DR-3 residual (e2)).
- [`noise/`](noise/README.md) — **input-referred noise** of the committed sized
  schematic (closed-DC-loop / open-AC-loop, as the gain bench) across the full
  45-point grid as one `klt sim` `.noise` request: spot densities
  (10 Hz–100 kHz), integrated rms over 100 Hz–1 MHz and three alternative
  bands, thermal floor and 1/f corner, the PDK flicker-model audit and
  extraction validation against ngspice's totals and the gain bench. Measured
  only: no verdict, no bound or band proposed (issue #46; DR-3 residual (e1)).
- [`cmrr-mc/`](cmrr-mc/README.md) — **mismatch-aware CMRR** of the committed
  sized schematic: `typical/ff/ss/fs/sf` × N = 300 (the `offset-mc/` population
  and seed) at 27 °C / 3.30 V, one `klt sim` `monte_carlo` request with an AC
  analysis carrying both excitations of each sample in ONE deck, per-corner
  mean / sigma / mean−3σ / min / p5 of CMRR at DC, 1 kHz–1 MHz and f_u, with
  switch-off, process-only and mirror-imbalance controls. Statistic only: the
  record itself proposes no bound; decision record 0006 does (DR-6, proposed,
  not ratified) (issue #61; DR-3 residual (e3)). The `--grid full` campaign
  (issue #98) is committed beside it as
  [`20261115-185812-3ece683`](cmrr-mc/records/20261115-185812-3ece683.md)
  (the same five corners × T −40 / 27 / 125 °C × VDD 2.97 / 3.30 / 3.63 V
  with VCM = VDD/2 and typical passives everywhere = 45 points × N = 300 =
  13 500 samples, seed 45; worst lin 3σ 77.25 dB at the DC plateau and
  77.19 dB at 10 kHz, both sf / −40 °C / 2.97 V, every bounded statistic at
  or above the DR-6 proposed 60 dB and ungraded — at f_u, reported but not
  bounded, it measures 58.46 dB at ss / −40 °C / 3.63 V against the nominal
  record's 60.32 dB, so it is not uniformly the stronger evidence). That grid
  record is **not** selected by the characterization report — no `cmrr-mc`
  grid extractor exists, its per-sample `samples.csv` is store-only (artifact
  store, issue #271), and `report/characterization_report.py` lists it in
  `DEFERRED_RECORDS` so `--latest` never picks it by recency — so `selection.json` keeps the
  nominal record (see the `cmrr-mc --grid full` note at the end of this file).
- [`cmrr/`](cmrr/README.md) — **CMRR** of the committed sized schematic across
  the full 45-point grid: differential and common-mode excitations (two
  `klt sim` requests) on a DC-servo bench that admits equal AC drive on both
  inputs, Ad and Acm solved jointly from the actual input phasors, CMRR at the
  verified 0.1–1 Hz plateau, 1 kHz–1 MHz and at the differential unity-gain
  frequency, worst-case corner per figure, isolation/numerical-floor studies
  and a load-mirror-imbalance negative control. Systematic-only (matched
  devices); measured, no verdict (issue #39; DR-3 residual (e3)).
- [`psrr/`](psrr/README.md) — **PSRR+ and PSRR−** (input-referred) of the
  committed sized schematic across the full 45-point grid: differential, `vdd`
  and `vss` excitations (three `klt sim` requests) with the DUT's `vss` port
  driven, the same summaries and worst-case corners, output feedthrough
  reported separately, rail-to-output feedthrough negative controls. Measured,
  no verdict (issue #39; DR-3 residual (e4)).
- [`psrr-mc/`](psrr-mc/README.md) — **mismatch-aware PSRR+ and PSRR−** of the
  committed sized schematic: `typical/ff/ss/fs/sf` × N = 300 (the `offset-mc/`
  and `cmrr-mc/` population and seed) at 27 °C / 3.30 V, one `klt sim`
  `monte_carlo` request with an AC analysis carrying the differential, `vdd`
  and `vss` excitations of each sample in ONE deck (per-sample dm/vdd/vss
  parity checked), per-corner mean / sigma / linear 3σ / min of PSRR+ and
  PSRR− at DC, 1 kHz–1 MHz and f_u beside the DR-6 proposed bounds, with
  switch-off, process-only and mirror-imbalance controls. Reported, not graded
  (issue #99; follow-up of #61 / DR-6). It carries its own
  `measurement_config.py` fingerprint (#89 convention); it is the record the
  characterization report selects for `psrr-mc` (`report/selection.json`):
  [`20261102-164715-66ddda7`](psrr-mc/records/20261102-164715-66ddda7.md),
  the open_pdks `f6eeac7` re-pin counterpart (issue #240) of the full record
  [`20261011-145434-286b06c`](psrr-mc/records/20261011-145434-286b06c.md)
  (five corners × N = 300, all validity gates and controls passing; every
  mismatch-inclusive statistic at or above the DR-6 proposed bounds — worst
  PSRR− lin 3σ 82.59 dB at DC, PSRR+ 63.59 dB at 10 kHz, both vs 60/50 dB;
  both records' statistics and control CSVs are identical).
  The `--grid full` campaign (issue #190) is committed beside it as
  [`20261108-220319-bb1a6a0`](psrr-mc/records/20261108-220319-bb1a6a0.md)
  (the same five corners × T −40 / 27 / 125 °C × VDD 2.97 / 3.30 / 3.63 V
  with VCM = VDD/2 and typical passives everywhere = 45 points × N = 300 =
  13 500 samples, seed 45, one `klt sim` request over eight fleet jobs on klt
  client `0.9.2.dev299`; worst PSRR+ lin 3σ 61.90 dB at 10 kHz and PSRR−
  77.57 dB at DC, every statistic at or above the DR-6 proposed bounds and
  ungraded). That grid record is **not** selected by the characterization
  report: it is a new campaign, not a re-pin counterpart, and
  `report/characterization_report.py` lists it in `DEFERRED_RECORDS` so
  `--latest` never picks it by recency; `selection.json` keeps the
  nominal record.
  The N=3 fleet probe `20261010-234232-efa5c81` remains as capability
  evidence.
- [`slew-swing-power/`](slew-swing-power/README.md) — slew rate (unity-gain
  follower, CL = 2 pF, slower of rise/fall, 20–80 % slope), output swing
  (inverting unity gain; first of −3 dB gain collapse or M6/M7 leaving
  saturation, per DR-2 §(b)) and quiescent power (total supply power, no load)
  of the **committed sized schematic** across the same 45-point grid, each as
  one `klt sim` request, with a verdict and binding corner per figure against
  the ratified bounds (≥ 10 V/µs, ≥ 2.3 Vpp, ≤ 350 µW) (issue #44; tracker #7
  item 5).
- [`input-common-mode/`](input-common-mode/README.md) — **follower-biased input
  common-mode range** of the committed sized schematic: a VCM scan 0..VDD
  (≤ 50 mV, refined to 5 mV at transitions) inside each of the 45 PVT points on
  the CMRR bench's DC-servo, Ad/Acm solved from the actual input phasors,
  per-device saturation margins from the retained operating-point log, every
  contiguous passing interval per point, the 45-point intersection and the
  explicit 1.20 V sample. Two `klt sim` requests per scan/refinement round
  (paired `vdd`/`vcm` axes on the batch fleet); measured evidence for the ICMR
  row proposed by decision record 0005 (issue #60).
- [`ibias-cl-sensitivity/`](ibias-cl-sensitivity/README.md) — **sensitivity
  data** (no verdict, no spec change) of GBW, PM, slew and quiescent power to
  the external bias current (8–12 µA around 10 µA) and the load capacitance
  (1, 2, 4, 10 pF) at the nominal and PM-/GBW-/slew-/power-binding corner
  points, one small `klt sim` request per sweep value, reusing the
  `gain-gbw-pm` and `slew-swing-power` benches; the 10 µA / 2 pF points are
  controls against the committed records (issue #114; evidence for #42).
- [`step-response/`](step-response/README.md) — **closed-loop follower step
  response** of the committed sized schematic: unity-gain follower, CL = 2 pF,
  a 100 mV step about VCM (rising and falling edge), overshoot, 1 % and 0.1 %
  settling time and monotonicity across the same 45-point grid as one
  `klt sim` request, worst points identified, alongside the gain record's PM.
  Evidence only: no spec row exists for settling/overshoot and none is
  proposed (that would need a `spec/` decision record) (issue #113; context
  #42).
- [`overdrive-recovery/`](overdrive-recovery/README.md) — **input-overdrive /
  output-saturation recovery** of the same follower: the input driven beyond
  the rails so the output clips at each output-stage limit in turn, the
  overdrive removed, and the recovery time to ±1 % of the linear output
  measured across the same 45-point grid as one `klt sim` request, with an
  explicit latch check (not back inside the band at window end, drifting
  within it, or settled at a wrong level) and worst points identified.
  Evidence only: no spec row exists for overload recovery and none is
  proposed (that would need a `spec/` decision record) (issue #183).
- [`enable-acquisition/`](enable-acquisition/README.md) — **supply and
  external-bias enable acquisition** of the same follower, starting from a
  true unpowered / unbiased state: simultaneous rail+bias enable, supply-first
  with a delayed bias, and bias disable / re-enable at fixed supply, each with
  a fast / slow diagnostic ramp pair across the same 45-point grid (one
  `klt sim` request per case). Last-exit acquisition to a ±1 % diagnostic band
  about a separately derived powered steady level, with unresolved windows kept
  censored ("not acquired") and re-run over a 10x longer window. Evidence of
  schematic behaviour only: no startup spec row exists and none is proposed,
  and the ramp conditions are not consumer guarantees (issue #191).
- [`post-layout/`](post-layout/README.md) — **post-layout verification** of
  the same design: the six ratified rows re-run against the netlist `klt pex`
  extracts from the committed core layout
  ([`layout/opamp_two_stage/`](../layout/opamp_two_stage/README.md)), against
  the schematic, at each row's binding corner, through the committed
  `gain-gbw-pm` and `slew-swing-power` benches driven by a `--measure-command`
  harness. The `klt pex` envelope is the signoff citation for T1 item 7
  (#279); four attribution legs separate the device representation (`nf`
  cards against the fingers the layout draws) from the extracted capacitance
  and resistance. All 24 delta rows pass; the record tabulates every leg. The
  unratified rows are not re-run and are not claimed.
- [`signoff-item5/`](signoff-item5/README.md) — **ratified spec rows graded by
  `klt sim` itself**, for T1 item 5: the committed gain, slew, swing and power
  benches on the same 45-point grid, with each ratified bound attached as
  `limits` + `spec_row`. Its four envelopes are committed and cited by
  `manifests/gf180-opamp.json`. No new bench or bound, and not a source for
  margins; the selected records of the two drivers stay that (issue #242).

## Coverage and gaps

As of the records selected in `report/selection.json`, benches exist for gain,
GBW, phase margin, slew rate, output swing, quiescent power, noise, offset
(mismatch Monte Carlo), CMRR (systematic, plus a mismatch Monte Carlo) and
PSRR. Slew rate (worst 15.50 V/us), output swing (worst 2.465 Vpp) and
quiescent power (worst 310.98 uW) pass their ratified bounds at 45/45 points
in the selected record
[`slew-swing-power/records/20261018-215237-119ceb4.md`](slew-swing-power/records/20261018-215237-119ceb4.md)
(the issue #240 re-pin of `20261010-161852-0127eb7`; after the #42 retune; historical pre-retune record
`20261009-142137-1dab1db`: slew worst 14.51 V/us, same swing and power
worst values); the slew and power binding corners
(ss / 125 C / 2.97 V and ff / -40 C / 3.63 V) differ in temperature from the
spec's predicted SS / -40 C / low VDD and FF / 125 C / 3.63 V (see
`slew-swing-power/README.md`). Common
limitations: each selected record is at typical passives (RZ/CC); gain/GBW/PM and
slew/swing/power have separate 27-cell passive-corner studies at three PVT
points and full-envelope studies as well (issue #150: all PASS; the
slew/swing/power full study is the DR-0009 per-figure-scope record, 585 cells)
([`gain-gbw-pm/records/20261018-220333-119ceb4.md`](gain-gbw-pm/records/20261018-220333-119ceb4.md):
PM 27/27 pass, worst 64.47 deg; GBW 27/27 pass, worst 10.726 MHz;
[`slew-swing-power/records/20261018-220343-119ceb4.md`](slew-swing-power/records/20261018-220343-119ceb4.md):
27/27 per row, slew worst 14.25 V/us); offset covers the full 45-point
T/VDD grid x 300 samples per point
([`offset-mc/records/20261102-180605-ce516ce.md`](offset-mc/records/20261102-180605-ce516ce.md):
worst |mean| + 3 sigma 15.458 mV at typical / 27 C / 3.30 V; the earlier
five-corner x 300-sample record at 27 C / 3.30 V only, `20261009-072205-96bf3cc`,
worst 15.635 mV at sf, is kept as a historical record); the CMRR mismatch
Monte Carlo
([`cmrr-mc/records/20261018-185100-2cee40d.md`](cmrr-mc/records/20261018-185100-2cee40d.md):
worst linear 3-sigma DC CMRR 82.71 dB at typical / 27 C / 3.30 V) samples
five process corners x 300 at 27 C / 3.30 V only (no temperature or supply
axis); mismatch CMRR across temperature and supply is measured by the
committed 45-point grid record
([`20261115-185812-3ece683.md`](cmrr-mc/records/20261115-185812-3ece683.md):
worst linear 3-sigma DC CMRR 77.25 dB at sf / -40 C / 2.97 V), but that
record is not selected (see the `cmrr-mc --grid full` note at the end of
this file), so the selected CMRR-versus-temperature/supply evidence is
still systematic-only (matched devices); PSRR likewise keeps its nominal
mismatch record selected (its committed grid record is documented above). Noise, offset, CMRR and
PSRR are measured without a verdict because their numeric bounds are not
ratified. Post-layout, the six ratified rows also pass at their binding
corners on the extracted netlist ([`post-layout/`](post-layout/README.md),
issue #279), with the device representation and the parasitics separated in
its record. The 5 V stretch row is
not opened. These records are schematic-level evidence below the T1 tier.

**Schematic-bench records are `nf`-card figures.** They state their figures
through the committed schematic, whose M6 is one `nf = 24` card and whose M7
one `nf = 12` card; at those `nf` values the card is not the same device to
ngspice as the fingers the layout draws (identical at `nf = 2`). The
post-layout record
[`20261223-145432-a6530c6.md`](post-layout/records/20261223-145432-a6530c6.md)
measured both forms on these benches: the `nf` card against its fingers is
the whole schematic-to-extracted shift of gain, swing and power (power
−5.24 % at ff / −40 °C / 3.63 V, against −0.23 % at ss / 125 °C / 2.97 V)
and 23 to 44 % of the GBW, phase-margin and slew shifts at their binding
corners; the rest of those three is the extracted capacitance, less a
little back from the series resistance. That was measured at the binding
corners of the six ratified rows, with the nominal point as a reference,
and by a single-device probe at its stated bias (+3.4 % Id at M7's
geometry, +1.6 % at M6's), not across the PVT grid or in Monte Carlo. Every
ratified bound is met either way, so no verdict changes; read a
schematic-level figure as the `nf`-card figure, not the drawn device's.
[`post-layout/README.md`](post-layout/README.md) has the leg-by-leg split.

## PDK re-pin re-runs (issue #240)

The pin moved from open_pdks `c6d73a3` (volare) to `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(ciel 2.6.1). Records minted under `c6d73a3` are unchanged, true statements about the
revision they ran under. New-pin counterparts, minted with the unmodified drivers through
`klt sim` (batch fleet), record id `20261018-*-afc17a1`:

| Experiment | Counterpart of | Headline vs `c6d73a3` record |
|---|---|---|
| `gain-gbw-pm` | `20261010-161514-0127eb7` | unchanged (93.79 dB, 11.910 MHz, 71.99 deg) |
| `noise` | `20261010-163507-0127eb7` | unchanged (table formatting only) |
| `cmrr` | `20261010-163601-0127eb7` | unchanged |
| `psrr` | `20261010-163854-0127eb7` | unchanged |
| `slew-swing-power` | `20261010-161852-0127eb7` | unchanged (15.5 V/us, 2.465 Vpp, 311 uW) |
| `offset-mc` (nominal 5-corner, seed 45) | `20261009-072205-96bf3cc` | unchanged (worst \|mean\|+3 sigma 15.635 mV at `sf`); record `20261018-130136-fbdbf60` |
| `input-common-mode` | `20261010-164310-0127eb7` | unchanged (intersection [1.185, 2.705] V; 1.20 V meets at 45/45); record `20261018-012726-517c6bb` |
| `step-response` (follower study) | `20261011-140956-cb03235` | unchanged (0.90 % overshoot, 47.1 ns / 72.2 ns settling); record `20261018-030154-517c6bb` |
| `gain-gbw-pm` passive-corner study, 27 and 405 cells | `20261010-161720-0127eb7`, `20261011-042113-c635487` | unchanged (PM worst 64.47 deg, GBW worst 10.726 MHz, both 27/27 and 405/405); records `20261018-030626-517c6bb`, `20261018-030719-517c6bb` |
| `slew-swing-power` passive-corner study, 27 and 405 cells | `20261010-162823-0127eb7`, `20261011-052206-c635487` | unchanged (slew 14.25 V/us, swing 2.465 Vpp, power 311 uW); records `20261018-031019-517c6bb`, `20261018-142357-91dab49` |
| `psrr` passive-corner study, 405 cells | `20261011-102729-6612014` | unchanged (PSRR+ 10 kHz 61.09 dB, PSRR- 10 kHz 100.88 dB); record `20261018-152838-0579f26` |
| `cmrr-mc` (5 corners x 300, seed 45, mismatch) | `20261010-202454-e4be1ac` | unchanged: `samples.csv` byte-identical (1500 samples), all four statistic tables and the switch-off, process-only and mirror-imbalance controls identical; record `20261018-185100-2cee40d`, **`models_staged: true`** (see below) |

**Fleet library provenance (read before treating any row above as an `f6eeac7` result).** Every
fleet-run record in this table (`afc17a1`, `517c6bb`, `0579f26`, `91dab49`, `fbdbf60`) was simulated on a
runner whose own PDK stamp, in each grid's `klt-report*.json` (`worker_environment.pdk`), is
`open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2b` with `models_staged: false` and
`pdk_stamp_comparison.status: not_comparable` (runner klt 0.7.0; the stamp is the same
`stamp_sha256` `d5ac5295...` in every report). The client-side `f6eeac7` in those reports and in the
records' `PDK revision` line is what the submitting client resolved, not what the runner used. Read
accordingly: the grid values are **fleet library = `c6d73a3` per runner stamp; not an `f6eeac7`
result**. The `input-common-mode` record (`20261018-012726-517c6bb`) did not commit its grid reports, so
its runner stamp is not recorded; it ran on the same fleet and is treated the same way. The records'
prose that the runner "(klt 0.5.0) does not report its revision" is superseded by this paragraph:
runner klt 0.7.0 does report it. The local pinned single units do run `f6eeac7`, but they have
not been shown to separate the two revisions' models, so their agreement with the grid's nominal point
is not evidence that the libraries differ. Whether the model sections used differ between `c6d73a3` and
`f6eeac7` is **not established here**; until it is (identical model files, or a re-mint with the models staged
from the client or the fleet on `f6eeac7`), "unchanged" means unchanged against a `c6d73a3` run, so the
"none moved" statement below and the issue #240 counterpart criterion stay open.

*Model-file comparison (issue #240, 2026-10-18, no simulation).* The first route is closed: the
`gf180mcuD/libs.tech/ngspice` model files of the two revisions are **not** identical. All four of
`design.ngspice`, `sm141064.ngspice`, `sm141064_mim.ngspice` and `smbb000149.ngspice` differ byte-for-byte,
and still differ after ignoring CR, blank lines and whitespace (21, 79571, 388 and 1259 changed lines): the
`f6eeac7` build is a reformatted regeneration (`.param a=b` instead of `.param` continuation blocks,
`sm141064.spice` includes, an extra `*.spice` copy of each file). Whether the reformatting changes any
parameter value is not established by a text diff, so "unchanged" still cannot be claimed from file
identity. The second route, a re-mint with the `f6eeac7` models staged from the client, **is available**: klt's
`options.stage_model_inputs: true` ships the request's model libraries and their `.include` closure with the
job. `klt sim --dry-run --backend batch` (klt 0.7.1) on a request carrying `models.pdk_root=~/.ciel` lists
`stage: sm141064.ngspice (library)`, `sm141064.spice` and `sm141064_mim.spice` (dependencies) with the option
set and no staged files without it (an earlier note here that there was no switch was wrong; the residual
observability gap is `2AMLogic/klayout-tools#3946`). `harness.submit_request` now sets the option on every
batch submit, so the Monte Carlo campaigns and the offset-mc full grid mint `f6eeac7` records when run. The
`c6d73a3` build compared here is the retired local copy under `~/.volare` (it is not among the 90 builds
`ciel ls-remote --pdk-family gf180mcu` lists). The counterpart criterion stays open until those grids are
minted and their reports show `models_staged: true`.

*First `f6eeac7` result with the models staged (issue #240, 2026-10-18).* The `cmrr-mc` campaign was re-minted as
`cmrr-mc/records/20261018-185100-2cee40d.md` after `harness.submit_request` began setting `stage_model_inputs`. All four
grid reports show `worker_environment.pdk.models_staged: true`, and `environment.remote.runner_model_inputs` lists the
client's `sm141064.ngspice` / `sm141064.spice` (sha256 `f905b073...`) and `sm141064_mim.spice` (`9b85cd00...`). The runner's own
PDK stamp is still `c6d73a3` (`pdk_stamp_comparison.status: not_comparable`), but the staged client models are what the
netlists include, so this is a `f6eeac7`-model result. Its 1500-row `samples.csv` is **byte-identical** to the `c6d73a3`
record's and every statistics and control table is identical, so for this experiment the reformatted `f6eeac7` models give
the same numbers as the `c6d73a3` run; nothing moved. Each report's `environment.remote.state` reads `failed` with
`exit_code: 4` although all units passed (`passed == corner_count`, no diagnostics; the grid-level status is
`not_checked`, as in earlier records on runner klt 0.7.0); the same line appears in other `20261018-*` records.
This is a single experiment: it does not extend to the other fleet records, which stay `c6d73a3`-provenance until re-minted.

*Two more `f6eeac7`-model results with the models staged (issue #240, 2026-10-18).* Both were submitted through
`klt sim` (batch fleet) with `stage_model_inputs` set, and both reports show `worker_environment.pdk.models_staged: true`:

| Experiment | Counterpart of | Record | Headline vs `c6d73a3` record |
|---|---|---|---|
| `gain-gbw-pm-mc` (5 corners x 300, seed 45, mismatch) | `20261011-072005-9c9b0f1` | `20261018-200352-119ceb4` | unchanged: `samples.csv` byte-identical (1500 samples), statistics table identical |
| `cmrr` (45-point deterministic grid, dm and cm) | `20261010-163601-0127eb7` | `20261018-215233-119ceb4` | unchanged: all 45 `*.cmrr.dat` byte-identical, worst-case table identical |

`harness.stage_client_models` now applies the option inside `run_klt_retrying`, so drivers that build their own
request (sharded grids, controls) and call it directly also ship the client models, not only `submit_request`.
Nothing moved beyond tolerance in these two either.

*`psrr-mc` re-minted (issue #240, 2026-11-02).* The nominal campaign (5 corners x 300, seed 45, mismatch) was
submitted through `klt sim` (batch fleet; `harness` sets `stage_model_inputs`) as
`psrr-mc/records/20261102-164715-66ddda7.md`, counterpart of `20261011-145434-286b06c`. Unchanged: the sha256 of
`samples.csv` (`c0f3ec85...`) and of the `imbalance`, `process-only` and `switch-off` control CSVs equal the
`c6d73a3` record's, and the DR-6 comparison table is identical. The corner artifacts live in the artifact store (see
`manifests/artifacts/psrr-mc-20261102-164715-66ddda7.manifest.json`), so `models_staged` in the grid reports was not
re-inspected on disk in this slice. An earlier local `psrr-mc` run carried `models_staged: false` and was not committed.
Nothing moved beyond tolerance.

*`offset-mc --grid full` re-minted (issue #240, 2026-11-02).* The 45-point grid (13500 units, seed 45) was submitted
through `klt sim` (batch fleet, `remote.hosts = 3` shards, `stage_model_inputs` set) as
`offset-mc/records/20261102-180605-ce516ce.md`, counterpart of `20261010-185141-e4be1ac`; it finished in 1948 s on
the first submit. The report's `environment.staged_model_inputs` lists the client's `sm141064.ngspice` /
`sm141064.spice` (sha256 `f905b073...`) and `sm141064_mim.spice` (`9b85cd00...`), the same `f6eeac7` files as the
`cmrr-mc` record, so this is a `f6eeac7`-model result. Unchanged: `offset_samples.csv` is **byte-identical** (sha256
`67932852...`, 13500 rows) to the `c6d73a3` record's, and the worst 3-sigma offset (15.458 mV at typical / 27 C / 3.30 V),
worst sigma (4.946 mV) and every per-point table equal it. Nothing moved beyond tolerance. Per-corner bytes are in the
artifact store (`manifests/artifacts/offset-mc-20261102-180605-ce516ce.manifest.json`).

*Single-experiment fleet records re-minted with the models staged (issue #240, 2026-11-02).* Nine records were minted
on 2026-10-18 through `klt sim` (batch fleet; `harness` stages the client `f6eeac7` models) and their
`models_staged: true` is in the grid reports; their corner bytes are in the artifact store (`manifests/artifacts/<bench>-<id>.manifest.json`):

| Experiment | Counterpart of | New record | Graded grid headlines vs `c6d73a3` record |
|---|---|---|---|
| `gain-gbw-pm` | `20261010-161514-0127eb7` | `20261018-215225-119ceb4` | unchanged |
| `noise` | `20261010-163507-0127eb7` | `20261018-215228-119ceb4` | unchanged |
| `psrr` | `20261010-163854-0127eb7` | `20261018-215235-119ceb4` | unchanged |
| `slew-swing-power` | `20261010-161852-0127eb7` | `20261018-215237-119ceb4` | unchanged |
| `step-response` | `20261011-140956-cb03235` | `20261018-220328-119ceb4` | unchanged |
| `gain-gbw-pm` passive 27 cells | `20261010-161720-0127eb7` | `20261018-220333-119ceb4` | unchanged |
| `gain-gbw-pm` passive 405 cells | `20261011-042113-c635487` | `20261018-220338-119ceb4` | unchanged |
| `slew-swing-power` passive 27 cells | `20261010-162823-0127eb7` | `20261018-220343-119ceb4` | unchanged |
| `psrr` passive 405 cells | `20261011-102729-6612014` | `20261018-220353-119ceb4` | unchanged |

Compared by diffing each record against its counterpart after dropping ids, dates, job ids and storage tables.
**Values that differ** (all in local single-unit control sections, not in a graded grid headline; the new local units
ran ngspice-42 where the old `gain-gbw-pm`/`slew-swing-power` records ran ngspice-46, so engine and model change are
not separated here, bar the two operating-point shifts explained after this list; no stated tolerance covers these controls and no graded verdict reads them; the 266.3 uW
value is the starting point of the Quiescent power row's ratification arithmetic, see [DR-10](../spec/decision-records/0010-f6eeac7-evidence-rebase.md)): `gain-gbw-pm` local
isolation controls 95.746 -> 95.989 dB, 16.2141 -> 16.4033 MHz, PM 76.3 -> 77.6 deg (these now equal the grid's nominal
point), no-Miller-cap control 36.175 -> 36.813 MHz; nominal local output-stage current 60.75 -> 62.97 uA;
`slew-swing-power` local nominal control 266.3 -> 273.7 uW, 16.07 -> 16.15 V/us (same shift in the 27-cell study);
`noise` records `fnoicor = unknown` instead of `0` and a model-parameter table in a different format.

The 60.75 -> 62.97 uA and 266.3 -> 273.7 uW shifts are an ngspice model-binning setting, not an engine or model
change: `design/check_dc_op.py` reproduces 60.750 uA / 266.3 uW on the committed schematic with `set wnflag=1` in a
`.spiceinit`, and 62.972 uA / 273.7 uW at ngspice defaults, the setting every graded grid ran under
([`design/opamp_sizing.md`](../design/opamp_sizing.md), section 7). The old records do not state their binning
setting, so for them this cause is inferred.

The
first `input-common-mode` re-mint attempt on 2026-11-02 wrote no record (a scan job outran the client; the fleet
ceiling message asked for more shards). It was re-run with each request sharded over 2 fleet jobs
(`remote.hosts = 2`, `run_input_common_mode.py --hosts`, default `GRID_HOSTS = 2`) as
`input-common-mode/records/20261102-223808-79ec73a.md`, counterpart of `20261010-164310-0127eb7`, with the client
`f6eeac7` models staged (`environment.staged_model_inputs` in all four request reports; every unit passed, 6165 samples
x 2 excitations). Unchanged: intersection [1.185, 2.705] V, 1.20 V meets at 45/45, worst gain at 1.20 V 94.22 dB.
Nothing moved beyond tolerance. `selection.json`, the report and the signoff manifest switched to the staged-model
`f6eeac7` set on 2026-12-07 (closing note below); until then they kept the `c6d73a3` records, because the report
cross-checked each selected record against `sim/<bench>/corners/<run-id>/` bytes, which for runs since issue #271 live
only in the artifact store that CI cannot reach.

No result moved beyond its tolerance so far, conditional on the paragraph above. The `20261018-*-517c6bb`
set also holds a second, independent mint of the five `afc17a1` experiments (gain-gbw-pm, noise, cmrr,
psrr, slew-swing-power); the studies and the ICMR record cite it, and it agrees with the `afc17a1` set,
but it carries the same `c6d73a3` runner stamp. **Still open at that point**: the
fleet single-experiment records (`models_staged: false`) still to be re-minted or justified (`psrr-mc`, `cmrr-mc`, `gain-gbw-pm-mc` and `offset-mc --grid full` are re-minted above) — re-minted in the next
paragraph — and the report switch itself, which waited on the verification decision recorded in the closing note
below. (Superseded 2026-12-07: `selection.json`, the report and the signoff manifest select the staged-model
`f6eeac7` set; the report still never mixes pins — every selected record states the same pin.)

*`psrr-mc --grid full` first minted (issue #190, 2026-11-08).* The 45-point MOS x T x VDD mismatch grid
(45 points x N = 300 = 13500 units, seed 45, mismatch, typical passives at every point) was submitted through
`klt sim` (batch fleet, `remote.hosts = 8` shards, klt client `0.9.2.dev299+ge5ccedae13f0`) as
`psrr-mc/records/20261108-220319-bb1a6a0.md`. It is a **new** campaign, not a re-mint, so there is no counterpart
record to compare it against for movement; its header carries the `f6eeac7` revision and explains how the switch-off
control, which reproduces the committed systematic record `20261010-163854-0127eb7` to 0.0000 dB over DC-1 MHz on
identical grid samples, ties the fleet runner's model library to that pin. All 45 points returned exactly N = 300
valid samples, and its three control CSVs came out byte-identical to the nominal `psrr-mc` record's (already tracked
in git, so the evidence manifest does not re-list them). It is **not** selected: it is a new campaign rather than a
re-pin counterpart, so `report/characterization_report.py` lists it in `DEFERRED_RECORDS` and `--latest` never picks it
by recency (until 2026-12-07 the pin-wide `PENDING_PDK_PINS` skip had the same effect), and its per-sample bytes are in
the artifact store (`manifests/artifacts/psrr-mc-20261108-220319-bb1a6a0.manifest.json`), which a clean CI checkout can
only pin by manifest entry, not re-derive (issue #240 ruling). `selection.json` and the characterization report keep the
nominal record — `20261102-164715-66ddda7`, the `f6eeac7` re-pin of `20261011-145434-286b06c` — for the PSRR mismatch
evidence.

*`cmrr-mc --grid full` first minted (issue #98, 2026-11-15).* The 45-point MOS x T x VDD mismatch grid
(45 points x N = 300 = 13500 units, seed 45, mismatch, typical passives at every point) was submitted through
`klt sim` (batch fleet, 15 chunked requests one per (process, temperature) plus the three controls, klt client
`0.9.3.dev3+gd5d57daf9a14`) as `cmrr-mc/records/20261115-185812-3ece683.md`. It is a **new** campaign, not a
re-mint, so there is no counterpart record to compare it against for movement; its header carries the `f6eeac7`
revision and its switch-off control reproduces the committed systematic record `20261010-163601-0127eb7` (PASS),
tying the fleet runner's model library to that pin. All 45 points returned exactly N = 300 valid samples. Worst
linear 3-sigma: 77.25 dB at the DC plateau and 77.19 dB at 10 kHz, both at sf / -40 C / 2.97 V — every bounded
figure above the DR-6 proposed 60 dB bound; at f_u, which is reported but not bounded in DR-6 and
`spec/target-spec.md`, the grid record measures 58.46 dB (ss / -40 C / 3.63 V) against the nominal record's
60.32 dB, so the grid is not uniformly the stronger evidence. DR-6's 77.1 dB estimate
(`spec/decision-records/0006-cmrr-psrr-bounds.md`) is corroborated by the measured 77.25 dB to within 0.15 dB,
though the binding corner differs: the estimate predicts SS / 125 C, the measurement binds at sf / -40 C. It is
**not** selected, for three reasons: (1) the report extractor has no `cmrr-mc` grid path — `extract_cmrr_mc`
reads the single-point Population line, which the grid record's three-temperature/three-supply line does not
match; (2) its per-sample bytes are in the artifact store
(`manifests/artifacts/cmrr-mc-20261115-185812-3ece683.manifest.json`), which a clean CI checkout can only pin by
manifest entry, not re-derive (issue #240 ruling; before it, 2AMLogic/klayout-tools#5591); (3)
`report/characterization_report.py` lists the record in `DEFERRED_RECORDS`, so `--latest` never picks it by recency
(until 2026-12-07 the pin-wide `PENDING_PDK_PINS` skip did, and selecting it by hand would also have mixed that pin
into a report whose other rows were on `c6d73a3`/`afc17a1`). `selection.json` and the characterization report keep the
nominal record — `20261018-185100-2cee40d`, the `f6eeac7` re-pin of `20261010-202454-e4be1ac` — for the CMRR
mismatch evidence, and the deferral is codified in
`sim/report/test_report.py` (`CmrrMismatchRecord.test_grid_selection_deferred`) so it cannot be swapped silently.

*Report switched to the `f6eeac7` set (issue #240, 2026-12-07).* `report/selection.json` now selects the staged-model
re-pin counterpart of every record the report cited, so no row mixes pins; the report, its evidence sidecar and
`manifests/gf180-opamp.signoff.json` were regenerated, and T1 items 1, 8, 9 and 10 still grade `met` (`klt signoff`,
pinned 0.8.0). Selected records: `gain-gbw-pm` `20261018-215225-119ceb4`, `noise` `20261018-215228-119ceb4`, `cmrr`
`20261018-215233-119ceb4`, `psrr` `20261018-215235-119ceb4`, `slew-swing-power` `20261018-215237-119ceb4`, `cmrr-mc`
`20261018-185100-2cee40d`, `gain-gbw-pm-mc` `20261018-200352-119ceb4`, `psrr-mc` `20261102-164715-66ddda7`, `offset-mc`
`20261102-180605-ce516ce`, `input-common-mode` `20261102-223808-79ec73a`. Side studies: `gain-gbw-pm` passive 27 and
405 cells `20261018-220333-119ceb4` / `20261018-220338-119ceb4`, `slew-swing-power` passive 27 cells
`20261018-220343-119ceb4`, the DR-0009 full-scope `slew-swing-power` record `20261123-213924-a25bbbc` (585 cells:
the only full-scope slew/swing/power study measured under the current per-figure passive scope, so the only one the
freshness gate accepts), `psrr` passive 405 cells `20261018-220353-119ceb4`, `step-response` `20261018-220328-119ceb4`.
`spec/target-spec.md` cites these records in the Status column of 11 rows. Its Quiescent power row also states the
measured basis of the bound and the bias condition of its numbers in the Target cell, and gives the measured binding
corner beside the predicted one ([DR-10](../spec/decision-records/0010-f6eeac7-evidence-rebase.md)). No bound,
tolerance or condition changed.

**Movement against the `c6d73a3` records: none beyond tolerance.** Every graded headline is unchanged (gain 93.79 dB,
GBW 11.910 MHz, PM 71.99 deg, slew 15.50 V/us, swing 2.46 Vpp, power 310.98 uW, all 45/45 PASS); the offset grid
(`offset_samples.csv` byte-identical, worst |mean| + 3 sigma 15.458 mV), the nominal mismatch campaigns (`cmrr-mc`,
`gain-gbw-pm-mc` and `psrr-mc`: `samples.csv` byte-identical to their `c6d73a3` counterparts) and the ICMR
intersection [1.185, 2.705] V are unchanged. The only values that moved are the local single-unit control values
listed above under "Values that differ". No stated tolerance covers them and no graded verdict reads them. One of them,
the 266.3 uW nominal power, is the starting point of the Quiescent power row's ratification arithmetic;
[DR-10](../spec/decision-records/0010-f6eeac7-evidence-rebase.md) section (b) records why the measured grid now supports that unchanged bound.

**How the report verifies this set offline** (operator ruling 2026-12-06, option a; see "Characterization report"
above for the resolution order). Eight inventory entries cover 456 files. The report re-derives checks from two
committed CSVs (`cmrr-mc` and `gain-gbw-pm-mc`), three byte-identical tracked CSVs (ICMR, offset-mc and psrr-mc)
and two tracked study sets (405 PSRR curves and 45 step-response transients). One file, the PSRR study's
`partitions.json`, is only in the artifact store and is
pinned by its `manifests/artifacts/` sha256 entry, its membership checked only through the record's own coverage
lines. That last check is weaker than a re-read of the plan, and the report says so where it is used; a host that
fetched the stored bytes runs `python3 sim/report/characterization_report.py --check --require-retained` for the full
re-derivation. `PENDING_PDK_PINS` is gone (the pin is adopted); the two grid records above stay unselected through
`DEFERRED_RECORDS`.

*Re-deriving the selected slew, swing and power figures (2026-12-23).* The report grades these rows from the record's
tables and does not read its per-point files, so `--require-retained` does not cover them. The 291 stored objects of
`20261018-215237-119ceb4` are its decks, logs and fleet reports. Its 135 `.dat` files are not in that manifest: the
record states that they are byte-identical to files tracked under `slew-swing-power/corners/20261018-142357-91dab49/`
(the `*__r-typical__c-typical_*` cells). No fetch is needed to re-derive swing: `rederive_swing()` on those 45
tracked files reproduces the selected record's swing and both edge levels at 45/45 points. The decks and logs need
`klt artifact get`.

*Provenance of the selected set re-inspected (issue #240, 2026-12-07).* Three of the selected records' fleet reports
were fetched from the artifact store with `klt artifact get`, each hash-verified against its
`manifests/artifacts/` entry on arrival: the grid report of `psrr-mc` `20261102-164715-66ddda7` (which closes the
"not re-inspected" caveat in its note above), the power report of the DR-0009 `slew-swing-power` record
`20261123-213924-a25bbbc`, and the report of `gain-gbw-pm` `20261018-215225-119ceb4`. Each lists
`environment.staged_model_inputs` and `environment.remote.runner_model_inputs` with the client's
`sm141064.ngspice` / `sm141064.spice` (sha256 `f905b073...`, klt's rewrite of the pinned tree's `sm141064.ngspice`,
whose sha256 `f6f4a96e...` is the report's `source_sha256` and the `~/.ciel/gf180mcuD` file's hash on the pinned
`f6eeac7` tree) and `sm141064_mim.spice` (`9b85cd00...`, byte-identical to the pinned tree's file): the same
`f6eeac7` model files as the `cmrr-mc` and `offset-mc` records, so these are `f6eeac7`-model results.

The selected CMRR grid (`20261018-215233-119ceb4`) has two committed fleet reports. Both show
`worker_environment.pdk.models_staged: true` and the same staged and runner model hashes listed above.
The selected PSRR grid (`20261018-215235-119ceb4`) has three fleet reports pinned by its
`manifests/artifacts/psrr-20261018-215235-119ceb4.manifest.json` entries. The staged-model observation for that
grid comes from the run inspection documented above. Its stored reports were not fetched again for this review.
Both records' Execution sections identify runner klt 0.7.0. Their inherited klt 0.5.0 provenance note predates
these staged-model runs.
