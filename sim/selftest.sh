#!/usr/bin/env bash
# sim/selftest.sh -- fast smoke check: confirm each sim/ testbench still
# converges to a sane (typical, 27C) operating point, without running the
# full 45-point PVT grid or writing any append-only record.
#
# Mirrors gf180-comparator's sim/selftest.sh (the fast counterpart to
# sim/characterize.sh's full run). Intended for a quick "did I break the
# testbench" check, e.g. after editing a testbench fragment, not as an
# evidence-generating run.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

echo "== design: committed netlist vs fresh xschem export (scratch dir; issue #76) =="
python3 test_netlist_check.py
python3 ci_netlist_check.py

echo "== design: schematic bias/convergence smoke check (one nominal local ngspice point; writes nothing; issue #96) =="
python3 ../design/check_dc_op.py

echo "== design: check_dc_op.py ignores a host .spiceinit (set wnflag=1 in HOME, the working directory, SPICE_USERINIT_DIR; eight local ngspice points; issue #579) =="
python3 ../design/test_check_dc_op.py

echo "== sim/report: characterization report generator tests + staleness check (no simulator) =="
python3 report/test_report.py
python3 report/characterization_report.py --check

echo "== sim/report: spec/target-spec.md Sec. 2 record citations vs selection.json (no simulator; issue #112) =="
python3 report/test_spec_citation_check.py
python3 report/spec_citation_check.py

echo "== sim/report: spec/README verdict prose vs the characterization report (no simulator; issue #156) =="
python3 report/test_spec_verdict_prose_check.py
python3 report/spec_verdict_prose_check.py

echo "== sim: per-experiment measurement-configuration fingerprint modules (no simulator) =="
python3 test_measurement_config.py

echo "== sim: shared harness work-dir staging (no simulator, no PDK) =="
python3 test_harness.py

echo "== sim: shared rejection-bench record writers (no simulator, no PDK; issue #337) =="
python3 test_rejection_bench.py

echo "== sim: shared passive-corner matrix, limited and full scope (no simulator, no PDK; issue #150) =="
python3 test_passive_corners.py

echo "== sim: characterize.sh wrapper flag routing + fail-fast (stub drivers, no simulator; issue #167) =="
python3 test_characterize_wrapper.py

echo "== sim: committed-evidence append-only guard unit tests (temp git repos, no simulator; issue #159) =="
python3 test_evidence_append_only.py

echo "== sim: artifact-store evidence writer + manifest checker (stub klt, no broker; issue #271) =="
python3 test_evidence_store.py
python3 test_ci_artifact_manifests.py
python3 ci_artifact_manifests.py

echo "== sim/gain-gbw-pm: extraction + source-guard tests (no simulator) =="
python3 gain-gbw-pm/test_gain_gbw_pm.py

echo "== sim/buck-load-gbw-pm: Stage A classification tests (no simulator) =="
python3 buck-load-gbw-pm/test_stage_a.py

echo "== sim/buck-load-gbw-pm: Stage B deck/request/plant/stop-rule tests, a synthetic 45-point run (no simulator) =="
python3 buck-load-gbw-pm/test_stage_b.py

echo "== sim/gain-gbw-pm: smoke test (typical, 27C, 3.30 V, one local point) =="
python3 gain-gbw-pm/run_gain_gbw_pm.py --smoke

echo "== sim/gain-gbw-pm-mc: transport + extraction parity + sample accounting + guard + #42 gate tests (no simulator) =="
python3 gain-gbw-pm-mc/test_gain_gbw_pm_mc.py

echo "== sim/gain-gbw-pm-mc: smoke test (typical, 27C, 3.30 V, local single units; parity with the gain driver; writes nothing) =="
python3 gain-gbw-pm-mc/run_gain_gbw_pm_mc.py --smoke

echo "== sim/offset-mc: statistics + extraction + source-guard tests (one control pair runs locally) =="
python3 offset-mc/test_offset_mc.py

echo "== sim/offset-mc: smoke test (typical, 27C, 3.30 V, one deterministic local unit) =="
python3 offset-mc/run_offset_mc.py --smoke

echo "== sim/offset-mc: DR-0007 Stage 0 offline offset statistics (issue #62): integrity/statistics tests + committed-note check (no simulator) =="
python3 offset-mc/test_stage0_offset.py
python3 offset-mc/stage0_offset.py --check

echo "== sim/offset-mc: closure study S0 (issue #652): per-group mismatch selector, S1 request preview and pre-registration (ngspice expands the benches; no analysis, no submission) =="
python3 offset-mc/test_closure_s1.py

echo "== sim/noise: extraction + source-guard tests (one nominal unit runs locally) =="
python3 noise/test_noise.py

echo "== sim/noise: smoke test (typical, 27C, 3.30 V, one local point) =="
python3 noise/run_noise.py --smoke

echo "== sim/cmrr: extraction + source/request-guard tests (two nominal local pairs run) =="
python3 cmrr/test_cmrr.py

echo "== sim/cmrr: smoke test (typical, 27C, 3.30 V, both excitations, local) =="
python3 cmrr/run_cmrr.py --smoke

echo "== sim/cmrr-mc: statistics + extraction + source-guard tests (one nominal local unit runs) =="
python3 cmrr-mc/test_cmrr_mc.py

echo "== sim/cmrr-mc: smoke test (typical, 27C, 3.30 V, both excitations in one deck, local) =="
python3 cmrr-mc/run_cmrr_mc.py --smoke

echo "== sim/psrr: extraction + source/request-guard tests (one nominal local triple runs) =="
python3 psrr/test_psrr.py

echo "== sim/psrr: smoke test (typical, 27C, 3.30 V, all three excitations, local) =="
python3 psrr/run_psrr.py --smoke

echo "== sim/psrr-mc: statistics + extraction + source-guard tests (one nominal local unit runs) =="
python3 psrr-mc/test_psrr_mc.py

echo "== sim/psrr-mc: smoke test (typical, 27C, 3.30 V, dm/vdd/vss excitations in one deck, local) =="
python3 psrr-mc/run_psrr_mc.py --smoke

echo "== sim/slew-swing-power: extraction + source-guard tests (no simulator) =="
python3 slew-swing-power/test_slew_swing_power.py

echo "== sim/slew-swing-power: smoke test (typical, 27C, 3.30 V, one local point per figure) =="
python3 slew-swing-power/run_slew_swing_power.py --smoke

echo "== sim/post-layout: klt pex harness deck construction + committed post-layout evidence (no simulator) =="
python3 post-layout/test_post_layout.py

echo "== sim/post-layout: smoke test (typical, 27C, 3.30 V: the schematic, its finger-split control and the core's device-only extraction, local) =="
python3 post-layout/run_pex.py --smoke

echo "== sim/signoff-item5: T1 item 5 limits vs spec, manifest rows, committed envelopes (no simulator; issue #242) =="
python3 signoff-item5/test_signoff_item5.py

echo "== sim/signoff-item5: smoke test (typical, 27C, 3.30 V, one local point per bench; writes nothing) =="
python3 signoff-item5/run_signoff_item5.py --smoke

echo "== sim/step-response: extraction + source-guard tests (no simulator) =="
python3 step-response/test_step_response.py

echo "== sim/step-response: smoke test (typical, 27C, 3.30 V, one local point) =="
python3 step-response/run_step_response.py --smoke

echo "== sim/overdrive-recovery: extraction + source-guard tests (no simulator) =="
python3 overdrive-recovery/test_overdrive_recovery.py

echo "== sim/overdrive-recovery: smoke test (typical, 27C, 3.30 V, one local point) =="
python3 overdrive-recovery/run_overdrive_recovery.py --smoke

echo "== sim/enable-acquisition: extraction + source-guard tests (no simulator) =="
python3 enable-acquisition/test_enable_acquisition.py

echo "== sim/enable-acquisition: smoke test (typical, 27C, 3.30 V, one local point per scenario; writes no record) =="
python3 enable-acquisition/run_enable_acquisition.py --smoke

echo "== sim/input-common-mode: request/extraction/range tests (local nominal units run) =="
python3 input-common-mode/test_input_common_mode.py

echo "== sim/input-common-mode: smoke test (typical, 27C, 3.30 V, VCM 1.20 V and 1.65 V, both excitations, local) =="
python3 input-common-mode/run_input_common_mode.py --smoke

echo "== sim/ibias-cl-sensitivity: extraction + substitution + source-guard tests (no simulator) =="
python3 ibias-cl-sensitivity/test_ibias_cl_sensitivity.py

echo "== sim/ibias-cl-sensitivity: smoke test (typical, 27C, 3.30 V, one local point) =="
python3 ibias-cl-sensitivity/run_ibias_cl_sensitivity.py --smoke
