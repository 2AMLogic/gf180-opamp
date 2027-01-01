#!/usr/bin/env bash
# sim/ci_regression_check.sh -- prove the selftest can actually fail (issues #52, #107).
#
# Copies the repo's sim/ and design/ trees to a scratch dir, deliberately
# breaks one testbench source guard and one extraction in EACH simulator-free
# experiment (gain-gbw-pm, noise, offset-mc, cmrr, cmrr-mc, gain-gbw-pm-mc, psrr,
# psrr-mc, slew-swing-power, input-common-mode, step-response,
# overdrive-recovery, enable-acquisition, ibias-cl-sensitivity),
# and requires that experiment's unit suite to FAIL for each (after a control
# run of the same tests, unmutated; issue #513 lets a mutation narrow both runs
# to one unittest class). Issue #131 adds the shared modules whose suites
# are wired into selftest.sh: sim/harness.py (test_harness.py) and
# sim/passive_corners.py (test_passive_corners.py). A green run of this script means the guard/extraction
# tests have teeth. It does the
# same for the spec-citation check (issue #112): one mutation of the checker
# must fail its unit suite, and one stale citation in the scratch copy of
# spec/target-spec.md must fail the checker itself. No simulator, no records
# written to the real tree.
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# expect_fail EXPERIMENT TEST_FILE SOURCE_FILE NAME PATTERN REPLACEMENT [TEST_NAME...]
#   EXPERIMENT   sim/ subdirectory whose unit suite must fail
#   TEST_FILE    that suite's test script (relative to the experiment dir)
#   SOURCE_FILE  file mutated, relative to sim/ (may be a shared driver the
#                experiment imports, e.g. cmrr/run_cmrr.py for input-common-mode;
#                ../spec/target-spec.md for the spec-citation check)
#   TEST_NAME    optional unittest names (class or test) forwarded to the test
#                script; without them the whole suite runs. Give the control()
#                before it the same names: an unknown name then fails the
#                script there instead of counting as "caught" here.
# The first occurrence of PATTERN is replaced; a missing anchor is fatal.
expect_fail() {
  local exp="$1" test="$2" src="$3" name="$4" pattern="$5" replacement="$6"
  rm -rf "$work/t"; mkdir "$work/t"
  cp -R "$repo/sim" "$repo/design" "$repo/spec" "$work/t/"
  # the report verifies artifact-store evidence against manifests/artifacts (issue #240)
  mkdir "$work/t/manifests" && cp -R "$repo/manifests/artifacts" "$work/t/manifests/"
  python3 - "$work/t/sim/$src" "$pattern" "$replacement" <<'PY'
import sys
p, a, b = sys.argv[1:]
s = open(p, newline='').read()
if a not in s:
    sys.exit(f"mutation anchor not found in {p}: {a!r}")
open(p, "w", newline="").write(s.replace(a, b, 1))
PY
  if python3 "$work/t/sim/$exp/$test" "${@:7}" >"$work/out.txt" 2>&1; then
    echo "FAIL: [$exp] deliberate regression '$name' was NOT caught by the unit suite" >&2
    tail -20 "$work/out.txt" >&2
    exit 1
  fi
  echo "ok: [$exp] deliberate regression '$name' is caught (suite failed as required)"
}

# control EXPERIMENT TEST_FILE [TEST_NAME...]: the unmutated suite (or just the
# named tests) must pass, otherwise the failures below prove nothing.
control() {
  python3 "$repo/sim/$1/$2" "${@:3}" >"$work/ctl.txt" 2>&1 \
    || { echo "FAIL: [$1] unmutated suite does not pass" >&2; tail -20 "$work/ctl.txt" >&2; exit 1; }
  echo "ok: [$1] control (unmutated) suite passes"
}

control gain-gbw-pm test_gain_gbw_pm.py
expect_fail gain-gbw-pm test_gain_gbw_pm.py harness.py \
  "guard: DUT include no longer required" \
  'if DUT_INCLUDE_NAME not in targets:' 'if False:'
expect_fail gain-gbw-pm test_gain_gbw_pm.py gain-gbw-pm/run_gain_gbw_pm.py \
  "extraction: phase margin offset by 10 degrees" \
  '    pm = 180.0 + ph' '    pm = 190.0 + ph'

control noise test_noise.py
expect_fail noise test_noise.py noise/run_noise.py \
  "guard: Cfb AC ground no longer required" \
  'if not any(re.match(r"^Cfb\s+vinn\s+0\s+\{cfb\}\s*$", ln, re.I) for ln in code):' 'if False:'
expect_fail noise test_noise.py noise/run_noise.py \
  "extraction: band-integrated noise doubled" \
  'band_uv={name: math.sqrt(integrate_power(f, di, lo, hi)) * 1e6' 'band_uv={name: 2 * math.sqrt(integrate_power(f, di, lo, hi)) * 1e6'

control offset-mc test_offset_mc.py
expect_fail offset-mc test_offset_mc.py harness.py \
  "guard: DUT include no longer required" \
  'if DUT_INCLUDE_NAME not in targets:' 'if False:'
expect_fail offset-mc test_offset_mc.py offset-mc/run_offset_mc.py \
  "extraction: offset sample shifted by 1 mV" \
  '        off = vos
' '        off = vos + 1e-3
'
# DR-0007 Stage 0 (issue #62) runs in selftest.sh through its --check: a dropped
# retained sample must fail that check (the other integrity and cross-checks
# are proven by test_stage0_offset.py on synthetic and mutated inputs).
control offset-mc stage0_offset.py --check
expect_fail offset-mc stage0_offset.py offset-mc/corners/20261010-185141-e4be1ac/offset_samples.csv \
  "stage0: one retained sample dropped from the committed CSV" \
  $'typical,-40.0,2.97,1.485,0,1240223581,1073930998,250201949,1.48606,0.00106033\r\n' '' --check

# Whole-request resubmit after a refused shard launch (issue #648): the loop is
# the shared harness.run_klt_resubmitting. Stopping it after the first report
# must fail the offset driver's stubbed full-grid runs; before #648 the offset
# suite passed with that fault in the driver's own copy of the loop. Only the
# GridResubmitTests class runs, unmutated and mutated (issue #513).
control offset-mc test_offset_mc.py GridResubmitTests
expect_fail offset-mc test_offset_mc.py harness.py \
  "resubmit: a refused shard launch no longer re-submits the request" \
  'if not lost or attempt == retries:' 'if True:' GridResubmitTests

control cmrr test_cmrr.py
expect_fail cmrr test_cmrr.py cmrr/run_cmrr.py \
  "guard: gain-bench Lfb/Cfb arrangement no longer rejected" \
  'if any(re.match(r"^Lfb\b", ln, re.I) or' 'if False and any(re.match(r"^Lfb\b", ln, re.I) or'
expect_fail cmrr test_cmrr.py cmrr/run_cmrr.py \
  "extraction: Acm doubled" \
  '        ad, acm = solve_ad_acm(dm, cm)' '        ad, acm = solve_ad_acm(dm, cm); acm = acm * 2'

control cmrr-mc test_cmrr_mc.py
expect_fail cmrr-mc test_cmrr_mc.py harness.py \
  "guard: circuit-identical-to-systematic-bench check removed" \
  'if _circuit_lines(text) != _circuit_lines(systematic_tb.read_text()):' 'if False:'
expect_fail cmrr-mc test_cmrr_mc.py harness.py \
  "extraction: duplicate sample index accepted" \
  'if idx is None or idx in seen[k]:' 'if False:'
expect_fail cmrr-mc test_cmrr_mc.py cmrr-mc/run_cmrr_mc.py \
  "guard: MAX_UNITS_PER_REQUEST cap in submit() no longer refuses an oversize request" \
  'if units > MAX_UNITS_PER_REQUEST:' 'if False:'
expect_fail cmrr-mc test_cmrr_mc.py cmrr-mc/run_cmrr_mc.py \
  "guard: check_plan no longer reports an uncovered grid point" \
  'probs += [f"{G.fmt_key(k)}: in no chunk" for k in want if k not in seen]' 'probs += []'
expect_fail cmrr-mc test_cmrr_mc.py cmrr-mc/run_cmrr_mc.py \
  "guard: merge_samples tolerates a point supplied by two chunks" \
  'if k in owner:' 'if False:'

# gain-gbw-pm-mc (issue #129): the Monte Carlo bench guard, the fixed-denominator
# sample accounting and the #42 campaign gate must each have teeth.
control gain-gbw-pm-mc test_gain_gbw_pm_mc.py
expect_fail gain-gbw-pm-mc test_gain_gbw_pm_mc.py gain-gbw-pm-mc/run_gain_gbw_pm_mc.py \
  "guard: circuit-identical-to-gain-bench check removed" \
  '    if rest != _code(gain):' '    if False:'
expect_fail gain-gbw-pm-mc test_gain_gbw_pm_mc.py harness.py \
  "guard: mismatch switch may precede the design.ngspice include" \
  'elif sw and min(sw) < max(inc):' 'elif False:'
# The shared mismatch-switch guard (issue #226) is exercised by every MC suite
# and by its own pure tests in test_harness.py.
expect_fail . test_harness.py harness.py \
  "guard: duplicate mismatch switch accepted" \
  'if len(sw) != 1:
        errs.append(f"expected exactly one' 'if False:
        errs.append(f"expected exactly one'
expect_fail cmrr-mc test_cmrr_mc.py harness.py \
  "guard: sw_stat_global no longer rejected (shared MC guard)" \
  'if any(re.search(r"sw_stat_global", ln, re.I) for ln in code):' 'if False:'
expect_fail psrr-mc test_psrr_mc.py harness.py \
  "guard: mismatch switch may precede the design.ngspice include (shared MC guard)" \
  'elif sw and min(sw) < max(inc):' 'elif False:'
expect_fail offset-mc test_offset_mc.py harness.py \
  "guard: duplicate mismatch switch accepted (shared MC guard)" \
  'if len(sw) != 1:
        errs.append(f"expected exactly one' 'if False:
        errs.append(f"expected exactly one'
expect_fail gain-gbw-pm-mc test_gain_gbw_pm_mc.py gain-gbw-pm-mc/run_gain_gbw_pm_mc.py \
  "accounting: failed/missing samples dropped from the failure count" \
  '        n_invalid = n_expected - n
' '        n_invalid = 0
'
expect_fail gain-gbw-pm-mc test_gain_gbw_pm_mc.py gain-gbw-pm-mc/run_gain_gbw_pm_mc.py \
  "accounting: duplicate sample index accepted" \
  '        if idx in out[k]:' '        if False:'
expect_fail gain-gbw-pm-mc test_gain_gbw_pm_mc.py gain-gbw-pm-mc/run_gain_gbw_pm_mc.py \
  "gate: stale revised-DUT pin accepted" \
  '    if pin != current_sha:' '    if False:'

control psrr test_psrr.py
expect_fail psrr test_psrr.py psrr/run_psrr.py \
  "guard: supply-run Vss AC-drive line no longer required" \
  '"testbench lost `Vss vss 0 dc 0 ac {acss}`", errs)' '"x", [])'
expect_fail psrr test_psrr.py psrr/run_psrr.py \
  "extraction: supply-run rail excitation check disabled" \
  'if err > C.EXC_TOL:' 'if False:'

# psrr-mc (issue #99): the circuit-identity guard, the per-sample dm/vss parity
# check, the fewer-than-N sample accounting and the imbalance control.
control psrr-mc test_psrr_mc.py
expect_fail psrr-mc test_psrr_mc.py harness.py \
  "guard: circuit-identical-to-systematic-PSRR-bench check removed" \
  'if _circuit_lines(text) != _circuit_lines(systematic_tb.read_text()):' 'if False:'
expect_fail psrr-mc test_psrr_mc.py psrr-mc/run_psrr_mc.py \
  "extraction: dm/supply parity check disabled" \
  'if abs(vals[f"pmc_par_{r}"]) > PARITY_TOL_V:' 'if False:'
expect_fail psrr-mc test_psrr_mc.py harness.py \
  "accounting: fewer than N distinct samples accepted" \
  'if got != list(range(n_expected)):' 'if False:'
expect_fail psrr-mc test_psrr_mc.py psrr-mc/run_psrr_mc.py \
  "control: imbalance shift criterion disabled" \
  'if not shift > CONTROL_SE_MULT * se:' 'if False:'
expect_fail psrr-mc test_psrr_mc.py psrr-mc/run_psrr_mc.py \
  "gate: per-point offset sigma > 1 mV check disabled" \
  'if not sg > MIN_OFFSET_SIGMA_V:' 'if False:'
expect_fail psrr-mc test_psrr_mc.py psrr-mc/run_psrr_mc.py \
  "gate: near-cancellation knee accepted without monotonicity" \
  'if steps and min(steps) >= 1.0 - KNEE_STEP_SLACK:' 'if True:'
expect_fail psrr-mc test_psrr_mc.py psrr-mc/run_psrr_mc.py \
  "stats: knee DC read from the band mean instead of the 0.1 Hz asymptote" \
  '            a0 = self.vals[f"pmc_{rail}_aband{BAND[0]}"]' '            a0 = self.vals[f"pmc_asup_{rail}_dc"]'

control slew-swing-power test_slew_swing_power.py
# slew-swing-power reuses the gain driver's testbench guard (`g.guard_testbench`),
# so the guard mutation lands in the shared harness.py (`guard_testbench_core`).
expect_fail slew-swing-power test_slew_swing_power.py harness.py \
  "guard: shared gain-driver DUT-include check removed" \
  'if DUT_INCLUDE_NAME not in targets:' 'if False:'
expect_fail slew-swing-power test_slew_swing_power.py slew-swing-power/run_slew_swing_power.py \
  "extraction: supply power doubled" \
  'power_uw=idd * vdd * 1e6' 'power_uw=idd * vdd * 2e6'

# input-common-mode reuses the CMRR driver's servo-bench guard, so the guard
# mutation lands in cmrr/run_cmrr.py and must fail the input-common-mode suite.
control input-common-mode test_input_common_mode.py
expect_fail input-common-mode test_input_common_mode.py cmrr/run_cmrr.py \
  "guard: shared servo-bench guard rejects nothing" \
  'errs = G.guard_testbench(text)
    code = code_lines(text)
    for pat in _SERVO_LINES:' 'return []
    code = code_lines(text)
    for pat in _SERVO_LINES:'
expect_fail input-common-mode test_input_common_mode.py input-common-mode/run_input_common_mode.py \
  "extraction: paired-operating-point agreement check disabled" \
  'if worst > OP_AGREE_V:' 'if False:'

# step-response (issue #113) reuses the gain driver's testbench and DUT guards,
# so the guard mutations land in the shared harness.py (`guard_testbench_core`, `guard_dut_core`).
control step-response test_step_response.py
expect_fail step-response test_step_response.py harness.py \
  "guard: shared gain-driver DUT-include check removed" \
  'if DUT_INCLUDE_NAME not in targets:' 'if False:'
expect_fail step-response test_step_response.py harness.py \
  "guard: stale/altered DUT line no longer rejected" \
  'errs.append(f"export line missing or altered in the DUT: {ln[:70]}")' 'pass'
expect_fail step-response test_step_response.py step-response/run_step_response.py \
  "extraction: overshoot offset by 1 % of the step" \
  'overshoot = max(0.0, float(yw.max()) - 1.0)' 'overshoot = max(0.0, float(yw.max()) - 0.99)'

# overdrive-recovery (issue #183) reuses the gain driver's testbench and DUT
# guards, so the guard mutations land in the shared harness.py, and
# the step driver's window/settling helpers.
control overdrive-recovery test_overdrive_recovery.py
expect_fail overdrive-recovery test_overdrive_recovery.py harness.py \
  "guard: shared gain-driver DUT-include check removed" \
  'if DUT_INCLUDE_NAME not in targets:' 'if False:'
expect_fail overdrive-recovery test_overdrive_recovery.py harness.py \
  "guard: stale/altered DUT line no longer rejected" \
  'errs.append(f"export line missing or altered in the DUT: {ln[:70]}")' 'pass'
expect_fail overdrive-recovery test_overdrive_recovery.py overdrive-recovery/run_overdrive_recovery.py \
  "extraction: recovery band halved" \
  'band_v = BAND_FRAC * abs(v_ref)' 'band_v = 0.5 * BAND_FRAC * abs(v_ref)'

# enable-acquisition (issue #191) reuses the gain driver's testbench and DUT guards
# (mutation lands in harness.py) and has its own extraction rules:
# the initial-state (unpowered start) limit, the censoring of an unresolved window,
# the single-crossing dwell rule and the diagnostic band.
control enable-acquisition test_enable_acquisition.py
expect_fail enable-acquisition test_enable_acquisition.py harness.py \
  "guard: shared gain-driver DUT-include check removed" \
  'if DUT_INCLUDE_NAME not in targets:' 'if False:'
expect_fail enable-acquisition test_enable_acquisition.py harness.py \
  "guard: stale/altered DUT line no longer rejected" \
  'errs.append(f"export line missing or altered in the DUT: {ln[:70]}")' 'pass'
expect_fail enable-acquisition test_enable_acquisition.py enable-acquisition/run_enable_acquisition.py \
  "extraction: acquisition band doubled" \
  'band = BAND_FRAC * abs(v_ref)' 'band = 2 * BAND_FRAC * abs(v_ref)'
expect_fail enable-acquisition test_enable_acquisition.py enable-acquisition/run_enable_acquisition.py \
  "extraction: an output still outside the band at the window end is no longer censored" \
  'if i + 1 >= tw.size or tw[i] >= ref_start:' 'if False:'
expect_fail enable-acquisition test_enable_acquisition.py enable-acquisition/run_enable_acquisition.py \
  "extraction: single in-band crossing near the window end accepted as acquired" \
  'if dwell < MIN_DWELL_FRAC * (t1 - tc):' 'if False:'
expect_fail enable-acquisition test_enable_acquisition.py enable-acquisition/measurement_config.py \
  "extraction: powered-at-t0 initial state accepted (limit opened to 50 V)" \
  'INIT_MAX_V = 0.05' 'INIT_MAX_V = 50.0'
expect_fail enable-acquisition test_enable_acquisition.py harness.py \
  "evidence: per-point trace no longer written by persist_points (primary and long-window follow-up share it)" \
  '        save(results[k], sub / f"{stem}{suffix}")' '        pass'

# ibias-cl-sensitivity (issue #131): the substitution helpers' exactly-one-match
# guard and the control-vs-committed-record comparison. The helpers now live in
# the shared harness.py (`set_ibias`/`set_cl`, issue #218), so the guard mutation
# lands there.
control ibias-cl-sensitivity test_ibias_cl_sensitivity.py
expect_fail ibias-cl-sensitivity test_ibias_cl_sensitivity.py harness.py \
  "guard: Ibias substitution no longer requires exactly one match" \
  'if n != 1:
        raise RuntimeError(f"testbench Ibias' 'if False:
        raise RuntimeError(f"testbench Ibias'
expect_fail ibias-cl-sensitivity test_ibias_cl_sensitivity.py ibias-cl-sensitivity/run_ibias_cl_sensitivity.py \
  "extraction: control comparison never reports a failure" \
  '                bad.append(f"control {fig} {lab}: {v[field]:.4g} vs record {ref[i]:.4g}")
    return bad' '                bad.append(f"control {fig} {lab}: {v[field]:.4g} vs record {ref[i]:.4g}")
    return []'

# Shared modules (issue #131). harness.py has its own suite (test_harness.py, in
# the sim/ root). passive_corners.py has its own suite
# (test_passive_corners.py, also in the sim/ root); its helpers are also
# exercised by the slew-swing-power suite, whose mutation is kept below.
control . test_harness.py
expect_fail . test_harness.py harness.py \
  "guard: stage_workdir ignores testbench guard errors" \
  '    errs = guard_tb(tb_text)
    if errs:' '    errs = guard_tb(tb_text)
    if False:'
# Issue #350: the add_batch_args dest contract (batch_block / submit_request).
expect_fail . test_harness.py harness.py \
  "contract: --batch-capacity-wait-s dest renamed out from under batch_block()" \
  'ap.add_argument("--batch-capacity-wait-s", type=float, default=None,' \
  'ap.add_argument("--batch-capacity-wait", type=float, default=None,'
expect_fail . test_harness.py harness.py \
  "contract: --batch-retry-wait-s default drifts from the documented 120 s" \
  'ap.add_argument("--batch-retry-wait-s", type=float, default=120.0,' \
  'ap.add_argument("--batch-retry-wait-s", type=float, default=0.0,'
expect_fail slew-swing-power test_slew_swing_power.py passive_corners.py \
  "extraction: worst passive level maps to the ff section" \
  '"worst": "ss"}' '"worst": "ff"}'
control . test_passive_corners.py
expect_fail . test_passive_corners.py passive_corners.py \
  "extraction: full-scope cell count is off by one" \
  '"full": 405}' '"full": 404}'
expect_fail . test_passive_corners.py passive_corners.py \
  "extraction: full-scope temperature set drops the cold corner" \
  'FULL_TEMPS = (-40.0, 27.0, 125.0)' 'FULL_TEMPS = (27.0, 125.0)'

# spec-citation check (issue #112): the checker's unit suite must catch a
# disabled selected-record comparison, and the checker itself (run on the
# scratch copy, whose root it derives from its own path) must catch a spec row
# citing an older record than sim/report/selection.json selects.
control report test_spec_citation_check.py
expect_fail report test_spec_citation_check.py report/spec_citation_check.py \
  "check: cited-vs-selected record comparison disabled" \
  'elif c["rid"] != sel:' 'elif False:'
expect_fail report spec_citation_check.py ../spec/target-spec.md \
  "data: gain row cites the older gain-gbw-pm record again" \
  '[record `20261018-215225-119ceb4`](../sim/gain-gbw-pm/records/20261018-215225-119ceb4.md)' \
  '[record `20261010-161514-0127eb7`](../sim/gain-gbw-pm/records/20261010-161514-0127eb7.md)'

# Derived offset temperature-drift view (issue #184): the report suite must catch a units
# regression (uV -> mV scaling dropped) and a drift slope computed with the wrong temperature span.
# Only the OffsetDriftView class runs, unmutated and mutated: it holds every drift-view
# assertion, and running the whole suite for each took minutes (issue #513). The control
# takes the same name, so a renamed class fails there instead of passing vacuously.
control report test_report.py OffsetDriftView
expect_fail report test_report.py report/extract_mc.py \
  "arithmetic: offset drift view reports mV where it labels uV" \
  'mean, sig = s["mean"] * 1e3, s["sigma"] * 1e3  # mV -> uV' \
  'mean, sig = s["mean"], s["sigma"]  # mV -> uV' OffsetDriftView
expect_fail report test_report.py report/extract_mc.py \
  "arithmetic: end-to-end drift divides by the wrong temperature span" \
  '(ms[-1] - ms[0]) / span,' '(ms[-1] - ms[0]) / (span + 1),' OffsetDriftView

# Committed-evidence append-only guard (issue #159): in a throwaway git repo, a
# modified and a deleted record must make the guard fail (exit 1), and an
# add-only change must pass (control). Stdlib + git only, no simulator.
guard="$repo/sim/ci_evidence_append_only.py"
ev="$work/evidence-repo"
mkdir -p "$ev/sim/noise/records"
git -C "$ev" init -q -b main
git -C "$ev" config user.email ci@example.invalid
git -C "$ev" config user.name ci
echo original > "$ev/sim/noise/records/r1.md"
git -C "$ev" add -A && git -C "$ev" commit -q -m base
git -C "$ev" branch base
: > "$work/empty-allowlist.txt"
run_guard() { python3 "$guard" --repo "$ev" --allowlist "$work/empty-allowlist.txt" --base base; }
# each case runs on its own branch off base
guard_case() {  # NAME EXPECT(pass|fail) MUTATION-COMMANDS...
  local name="$1" expect="$2"; shift 2
  git -C "$ev" checkout -q -B "case-$name" base
  "$@"
  git -C "$ev" add -A && git -C "$ev" commit -q -m "$name"
  if run_guard >"$work/g.txt" 2>&1; then rc=0; else rc=1; fi
  if [ "$expect" = pass ] && [ "$rc" -ne 0 ]; then
    echo "FAIL: [evidence guard] $name was rejected" >&2; cat "$work/g.txt" >&2; exit 1
  fi
  if [ "$expect" = fail ]; then
    [ "$rc" -ne 0 ] || { echo "FAIL: [evidence guard] $name not caught" >&2; exit 1; }
    grep -q 'sim/noise/records/r1.md' "$work/g.txt" \
      || { echo "FAIL: [evidence guard] $name: message does not name the file" >&2; exit 1; }
  fi
  echo "ok: [evidence guard] $name -> $expect"
}
add_record()    { echo added > "$ev/sim/noise/records/r2.md"; }
modify_record() { echo changed > "$ev/sim/noise/records/r1.md"; }
delete_record() { rm "$ev/sim/noise/records/r1.md"; }
guard_case add-only-control pass add_record
guard_case modified-record fail modify_record
guard_case deleted-record fail delete_record
