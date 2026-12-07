#!/usr/bin/env python3
"""Offline tests for layout/pilot/check_consistency.py (issue #330).

Each case mutates one file in a scratch copy of the tree and asserts the
checker reports it (exit 1); the unmutated tree must pass (exit 0). Stdlib
only -- unittest, no klt, KLayout, PDK or simulator.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PILOT_DIR = Path(__file__).resolve().parent
REPO = PILOT_DIR.parent.parent
sys.path[:0] = [str(PILOT_DIR), str(PILOT_DIR / "tools")]
import check_consistency  # noqa: E402
import pilot  # noqa: E402


def scratch() -> Path:
    """A minimal repo copy: only what the checker reads (tracked files)."""
    tmp = Path(tempfile.mkdtemp())
    files = subprocess.check_output(
        ["git", "-C", str(REPO), "ls-files",
         "layout/pilot", "design/netlist/opamp_two_stage.spice"],
        text=True).splitlines()
    for rel in files:
        if (REPO / rel).is_file():
            dst = tmp / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / rel, dst)
    return tmp


def edit_json(path: Path, fn):
    doc = json.loads(path.read_text())
    fn(doc)
    path.write_text(json.dumps(doc, indent=2))


class PilotConsistency(unittest.TestCase):
    def setUp(self):
        self.root = scratch()
        self.addCleanup(shutil.rmtree, self.root, True)

    def check(self) -> int:
        return check_consistency.main(["--root", str(self.root)])

    def results_path(self) -> Path:
        return self.root / "layout/pilot/results.json"

    def cell(self, name):
        return next(c for c in json.loads(self.results_path().read_text())["cells"]
                    if c["cell"] == name)

    # ------------------------------------------------------------ baseline --
    def test_clean_tree_passes(self):
        self.assertEqual(self.check(), 0)

    # ------------------------------------------------- schematic relations --
    def test_netlist_dimension_edit_fails(self):
        n = self.root / "design/netlist/opamp_two_stage.spice"
        text = n.read_text().replace(
            "XMB1 ibias ibias vss vss nfet_03v3 L=2u W=6u",
            "XMB1 ibias ibias vss vss nfet_03v3 L=2u W=12u")
        self.assertNotEqual(text, n.read_text())
        n.write_text(text)
        self.assertEqual(self.check(), 1)

    def test_second_instance_dimension_drift_fails(self):
        # give XM5 XMB1's node list AND a drifting W: the sharing guard's
        # first disjunct is model+params equality (tools/pilot.py's
        # cards[other][1:] == first[1:]), so equal node lists must not wave
        # a dimension drift on the second instance through
        n = self.root / "design/netlist/opamp_two_stage.spice"
        text = n.read_text().replace(
            "XM5 tail ibias vss vss nfet_03v3 L=2u W=6u",
            "XM5 ibias ibias vss vss nfet_03v3 L=2u W=9u")
        self.assertNotEqual(text, n.read_text())
        n.write_text(text)
        self.assertEqual(self.check(), 1)

    def test_ref_netlist_edit_fails(self):
        f = self.root / "layout/pilot/ref/pilot_mim_cc.klt.spice"
        f.write_text(f.read_text() + "* edited\n")
        self.assertEqual(self.check(), 1)

    def test_gds_byte_edit_fails(self):
        g = self.root / "layout/pilot/gds/pilot_nfet_m7.gds"
        g.write_bytes(g.read_bytes() + b"\0")
        self.assertEqual(self.check(), 1)

    def test_missing_gds_fails_cleanly(self):
        (self.root / "layout/pilot/gds/pilot_nfet_m7.gds").unlink()
        self.assertEqual(self.check(), 1)

    # ----------------------------------------------------- results.json ---
    def test_gen_params_edit_fails(self):
        def bump(doc):
            next(c for c in doc["cells"] if c["cell"] == "pilot_nfet_m7")["gen_params"]["fingers"] += 1
        edit_json(self.results_path(), bump)
        self.assertEqual(self.check(), 1)

    def test_drc_scalar_edit_fails(self):
        def bump(doc):
            next(c for c in doc["cells"] if c["cell"] == "pilot_mim_cc")["drc_klt_curated"]["violations"] += 1
        edit_json(self.results_path(), bump)
        self.assertEqual(self.check(), 1)

    def test_lvs_scalar_edit_fails(self):
        def bump(doc):
            next(c for c in doc["cells"] if c["cell"] == "pilot_rpoly_rz")["lvs_klt"]["mismatch_count"] += 1
        edit_json(self.results_path(), bump)
        self.assertEqual(self.check(), 1)

    def test_extract_record_edit_fails(self):
        e = self.root / "layout/pilot/evidence/pilot_nfet_m7.extract.klt.json"
        edit_json(e, lambda d: d["device_counts"].__setitem__("nfet", d["device_counts"]["nfet"] + 1))
        self.assertEqual(self.check(), 1)

    def test_dropped_results_cell_fails(self):
        # results.json loses a cell: its schematic instance is left uncovered
        def drop(doc):
            doc["cells"] = [c for c in doc["cells"] if c["cell"] != "pilot_nfet_m7"]
        edit_json(self.results_path(), drop)
        self.assertEqual(self.check(), 1)

    def test_dropped_cells_json_entry_fails(self):
        # cells.json loses a cell: XRZ is covered by no pilot cell any more
        c = self.root / "layout/pilot/cells.json"

        def drop(doc):
            doc["cells"] = [x for x in doc["cells"] if x["cell"] != "pilot_rpoly_rz"]
        edit_json(c, drop)
        self.assertEqual(self.check(), 1)

    def test_kind_disagreement_fails(self):
        c = self.root / "layout/pilot/cells.json"
        edit_json(c, lambda d: next(x for x in d["cells"]
                                    if x["cell"] == "pilot_mim_cc").__setitem__("kind", "res"))
        self.assertEqual(self.check(), 1)

    def test_unknown_schema_fails_loudly(self):
        edit_json(self.results_path(),
                  lambda d: d.__setitem__("schema", "gf180-opamp.layout-pilot.results/9"))
        rc = self.check()
        self.assertEqual(rc, 1)
        errors = check_consistency.Checker(self.root).check()
        self.assertTrue(
            any("gf180-opamp.layout-pilot.results/9" in e for e in errors),
            f"unknown-schema failure does not name the version: {errors}")

    # ---------------------------------------------------- negative controls --
    def test_negctl_pins_nf_from_unmutated_card(self):
        # a future NEG_CONTROLS entry altering nf must still re-derive the
        # producer's card: the producer's negctl_ref_text takes nf from the
        # unmutated card, so the emitted count must stay at 2
        prm = {"l": "2u", "w": "6u", "nf": "2"}
        text = pilot.negctl_ref_text(
            "pilot_nfet_mb1_m5", "mos", "nfet_03v3", prm, "nf", "4")
        self.assertIn("nf=2", text)
        self.assertNotIn("nf=4", text)

    def test_negative_control_envelope_reporting_match_fails(self):
        e = self.root / "layout/pilot/evidence/pilot_nfet_mb1_m5.negctl-w.lvs.klt.json"
        edit_json(e, lambda d: d.__setitem__("status", "match"))
        self.assertEqual(self.check(), 1)

    def test_negative_control_record_edit_fails(self):
        def bump(doc):
            doc["negative_controls"][0]["error_count"] += 1
        edit_json(self.results_path(), bump)
        self.assertEqual(self.check(), 1)

    def test_missing_negative_control_fails(self):
        def drop(doc):
            doc["negative_controls"] = [ctl for ctl in doc["negative_controls"]
                                        if ctl["cell"] != "pilot_nfet_mb1_m5"]
        edit_json(self.results_path(), drop)
        out = scratch_checker(self.root, self.root)
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertIn("pilot_nfet_mb1_m5 w negative control is missing", out.stdout)
        self.assertIn("layout/pilot consistency: 1 failure(s)", out.stdout)

    def test_empty_negative_controls_reports_each_missing_control(self):
        edit_json(self.results_path(), lambda doc: doc["negative_controls"].clear())
        out = scratch_checker(self.root, self.root)
        self.assertEqual(out.returncode, 1, out.stderr)
        for control in ("pilot_nfet_mb1_m5 w", "pilot_mim_cc c_width", "pilot_rpoly_rz r_length"):
            self.assertIn(f"{control} negative control is missing", out.stdout, out.stderr)
        self.assertIn("layout/pilot consistency: 3 failure(s)", out.stdout)


def scratch_checker(scratch: Path, root: Path) -> subprocess.CompletedProcess:
    """The scratch copy's own checker, so it imports the scratch copy's producer."""
    return subprocess.run(
        [sys.executable, str(scratch / "layout/pilot/check_consistency.py"), "--root", str(root)],
        capture_output=True, text=True)


class ProducerDrift(unittest.TestCase):
    """A producer edit that changes derived bytes must fail the check while
    the committed evidence is left untouched (the case a mirrored checker
    could not see, issue #517)."""

    MOS_CARD = 'return "XM1 D G S B %s L=%s W=%s nf=%d m=1"'
    MOS_CONTROL = '"pilot_nfet_mb1_m5": {"param": "w", "wrong": "12u"}'

    def setUp(self):
        self.root = scratch()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.producer = self.root / "layout/pilot/tools/pilot.py"

    def mutate_producer(self, old, new):
        text = self.producer.read_text()
        self.assertIn(old, text)
        self.producer.write_text(text.replace(old, new, 1))

    def test_unmodified_scratch_producer_passes_against_the_real_tree(self):
        self.assertEqual(scratch_checker(self.root, REPO).returncode, 0)

    def test_reference_card_edit_fails_against_untouched_evidence(self):
        self.mutate_producer(self.MOS_CARD, self.MOS_CARD.replace("m=1", "m=2"))
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1)
        self.assertIn("does not re-derive byte-for-byte", out.stdout)
        self.assertIn("ref/pilot_nfet_mb1_m5.negctl-w.klt.spice", out.stdout)

    def test_negative_control_edit_fails_against_untouched_evidence(self):
        self.mutate_producer(self.MOS_CONTROL, self.MOS_CONTROL.replace("12u", "14u"))
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1)
        self.assertIn("control_value '12u' != producer's '14u'", out.stdout)

    def test_terminal_mapping_edit_in_derivation_fails(self):
        self.mutate_producer("dict(zip(ref_pins.split(), nodes))",
                             "dict(zip(ref_pins.split(), reversed(nodes)))")
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_mim_cc: terminal_mapping", out.stdout)

    def test_mim_plate_edit_in_derivation_fails(self):
        self.mutate_producer('cap_array_params(prm), "cap_array"',
                             '{"plate_w_um": 50, "plate_h_um": 50}, "cap_array"')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_mim_cc: gen_params.plate_w_um", out.stdout)

    def test_flavor_absent_key_derivation_edit_fails(self):
        # an edit keyed on the declared entry (MIM/RES cells omit "flavor")
        # must be seen: the checker passes the declared entry, not a rebuilt one
        self.mutate_producer('"sch_to_pins": dict(zip(ref_pins.split(), nodes)),',
                             '"sch_to_pins": dict(zip(ref_pins.split(), nodes if "flavor" in spec '
                             'else nodes[::-1])),')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_mim_cc: terminal_mapping", out.stdout)

    def test_derived_mos_flavor_edit_fails(self):
        self.mutate_producer('mos_array_params(prm, spec["flavor"])', 'mos_array_params(prm, "nfet")')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_pfet_m6: gen_params.flavor", out.stdout)

    def test_label_map_edit_in_derivation_fails(self):
        self.mutate_producer('"cap_array", MIM_LABELS,', '"cap_array", {"C0_BOT": "BOT"},')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_mim_cc: labels_added", out.stdout)

    def test_compare_parameters_edit_in_derivation_fails(self):
        self.mutate_producer('return {MIM_COMPARE_MODEL: ["C", "A"]}',
                             'return {MIM_COMPARE_MODEL: ["C"]}')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("parameters_compared", out.stdout)

    def test_mos_guard_ring_edit_fails_against_untouched_evidence(self):
        # rows / cols / dummy / gate_contact / add_guard_ring are named by no
        # per-kind check: only the whole-dict comparison sees them (issue #527)
        self.mutate_producer('"add_guard_ring": True}', '"add_guard_ring": False}')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_nfet_m7: gen_params", out.stdout)
        self.assertIn("differs in ['add_guard_ring']", out.stdout)

    def test_mim_num_edit_fails_against_untouched_evidence(self):
        self.mutate_producer('"plate_h_um": l, "num": 1}', '"plate_h_um": l, "num": 2}')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_mim_cc: gen_params", out.stdout)
        self.assertIn("differs in ['num']", out.stdout)

    def test_res_dummy_edit_fails_against_untouched_evidence(self):
        self.mutate_producer('"num": 1, "dummy": 0, "flavor"',
                             '"num": 1, "dummy": 1, "flavor"')
        out = scratch_checker(self.root, REPO)
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("pilot_rpoly_rz: gen_params", out.stdout)
        self.assertIn("differs in ['dummy']", out.stdout)

    #: the remaining gen_params keys no per-kind check names: (producer text
    #: old, new, cell, key)
    OTHER_UNNAMED_KEY_EDITS = (
        ('"gate_contact": True,', '"gate_contact": False,', "pilot_nfet_m7", "gate_contact"),
        ('"fingers": nf, "rows": 1,', '"fingers": nf, "rows": 2,', "pilot_nfet_m7", "rows"),
        ('"cols": 1, "dummy": 0, "flavor"', '"cols": 2, "dummy": 0, "flavor"', "pilot_nfet_m7", "cols"),
        ('"cols": 1, "dummy": 0, "flavor"', '"cols": 1, "dummy": 1, "flavor"', "pilot_nfet_m7", "dummy"),
        ('"num": 1, "dummy": 0, "flavor"', '"num": 2, "dummy": 0, "flavor"', "pilot_rpoly_rz", "num"),
    )

    def test_other_unnamed_gen_params_key_edits_fail_against_untouched_evidence(self):
        # a fresh scratch per case: the scratch checker imports the scratch
        # producer, whose cached bytecode is keyed on source mtime (seconds)
        # and size, so a same-size rewrite within one second would reuse the
        # previous case's
        for old, new, cell, key in self.OTHER_UNNAMED_KEY_EDITS:
            with self.subTest(cell=cell, key=key):
                root = scratch()
                self.addCleanup(shutil.rmtree, root, True)
                producer = root / "layout/pilot/tools/pilot.py"
                text = producer.read_text()
                self.assertIn(old, text)
                producer.write_text(text.replace(old, new, 1))
                out = scratch_checker(root, REPO)
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn(f"{cell}: gen_params", out.stdout)
                self.assertIn(f"differs in ['{key}']", out.stdout)

    def test_checker_and_producer_import_without_klayout(self):
        code = ("import sys; sys.modules['klayout'] = None; "
                f"sys.path.insert(0, {str(self.root / 'layout/pilot')!r}); import check_consistency; "
                f"sys.exit(check_consistency.main(['--root', {str(self.root)!r}]))")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("klayout", out.stderr)


if __name__ == "__main__":
    unittest.main()
