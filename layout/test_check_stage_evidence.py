#!/usr/bin/env python3
"""Offline tests for layout/check_stage_evidence.py (issues #553, #241).

Each case mutates one file in a scratch copy of the tree and asserts the
checker reports it (exit 1), naming the stage and the conflicting or missing
artifact; the unmutated tree must pass (exit 0). Stdlib only -- unittest, no
klt, KLayout, PDK or simulator.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

LAYOUT_DIR = Path(__file__).resolve().parent
REPO = LAYOUT_DIR.parent
sys.path.insert(0, str(LAYOUT_DIR))
import check_stage_evidence  # noqa: E402

MISSING = object()
STALE = "0" * 64

#: every committed record of a routed stage's GDS digest: (stage, artifact,
#: key path). The checker must report a stale or an absent value at each one.
BINDINGS = tuple(
    (stage, rel, path)
    for stage, ctl in (("first_stage", "negctl-w"), ("output_stage", "negctl-c_width"),
                       ("opamp_two_stage", "negctl-w"))
    for rel, path in (
        ("results.json", ("routed", "layout_sha256")),
        ("results.json", ("lvs", "layout_sha256")),
        ("results.json", ("negative_control", "layout_sha256")),
        (f"evidence/{stage}.drc.klt.json", ("provenance", "input", "content_hash")),
        (f"evidence/{stage}.extract.klt.json", ("provenance", "input", "content_hash")),
        (f"evidence/{stage}.lvs.klt.json", ("environment", "layout_sha256")),
        (f"evidence/{stage}.lvs.klt.json", ("provenance", "input", "content_hash")),
        (f"evidence/{stage}.{ctl}.lvs.klt.json", ("environment", "layout_sha256")),
        (f"evidence/{stage}.{ctl}.lvs.klt.json", ("provenance", "input", "content_hash")),
    )) + tuple(
    # the full core's further reports: ERC, its control, the PDK's own decks
    ("opamp_two_stage", f"evidence/opamp_two_stage.{stem}.json", path)
    for stem, path in (
        ("erc-supply.klt", ("provenance", "input", "content_hash")),
        ("erc-supply.negctl-nwell-net.klt", ("provenance", "input", "content_hash")),
        ("drc.pdk", ("provenance", "input", "content_hash")),
        ("lvs.pdk", ("environment", "layout_sha256")),
        ("lvs.pdk", ("provenance", "input", "content_hash")),
    ))


def scratch() -> Path:
    """A minimal repo copy: only what the checker reads (tracked files)."""
    tmp = Path(tempfile.mkdtemp())
    files = subprocess.check_output(
        ["git", "-C", str(REPO), "ls-files", "layout/first_stage", "layout/output_stage",
         "layout/opamp_two_stage", "design/netlist"],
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


def set_key(path: Path, key_path, value):
    """Write `value` at `key_path` in the JSON file (drop the key for MISSING)."""
    def edit(doc):
        node = doc
        for k in key_path[:-1]:
            node = node[k]
        if value is MISSING:
            del node[key_path[-1]]
        else:
            node[key_path[-1]] = value
    edit_json(path, edit)


def stage_errors(root: Path, stage: str) -> list:
    return [e for e in check_stage_evidence.Checker(root).check() if e.startswith(f"{stage}:")]


class StageEvidence(unittest.TestCase):
    def setUp(self):
        self.root = scratch()
        self.addCleanup(shutil.rmtree, self.root, True)

    def check(self) -> int:
        return check_stage_evidence.main(["--root", str(self.root)])

    def errors(self) -> list:
        return check_stage_evidence.Checker(self.root).check()

    def stage_file(self, stage, rel) -> Path:
        return self.root / "layout" / stage / rel

    def fresh(self, stage, rel, key_path, value) -> list:
        """Errors for `stage` once `key_path` in `rel` is set to `value` in a
        fresh scratch copy."""
        root = scratch()
        self.addCleanup(shutil.rmtree, root, True)
        set_key(root / "layout" / stage / rel, key_path, value)
        return stage_errors(root, stage)

    # ------------------------------------------------------------ baseline --
    def test_clean_tree_passes(self):
        self.assertEqual(self.check(), 0)
        self.assertEqual(self.errors(), [])

    # --------------------------------------------- the issue's reproduction --
    def test_sibling_gds_swapped_into_output_stage_fails_naming_every_record(self):
        # output_stage.gds replaced by first_stage.gds, every report intact
        self.stage_file("output_stage", "gds/output_stage.gds").write_bytes(
            self.stage_file("first_stage", "gds/first_stage.gds").read_bytes())
        self.assertEqual(self.check(), 1)
        errors = self.errors()
        # each of the stage's committed records of the digest conflicts ...
        expected = [f"{rel} {'.'.join(path)}" for st, rel, path in BINDINGS if st == "output_stage"]
        self.assertEqual(len(errors), len(expected), errors)
        for where in expected:
            self.assertTrue(any(where in e for e in errors), f"no failure names {where}: {errors}")
        # ... the failure names the file whose content no longer matches ...
        self.assertIn("sha256(gds/output_stage.gds)", errors[0])
        # ... and only the stage whose GDS was swapped
        self.assertEqual([e for e in errors if not e.startswith("output_stage:")], [])

    def test_sibling_gds_swapped_into_first_stage_fails_naming_the_stage(self):
        self.stage_file("first_stage", "gds/first_stage.gds").write_bytes(
            self.stage_file("output_stage", "gds/output_stage.gds").read_bytes())
        self.assertEqual(self.check(), 1)
        errors = self.errors()
        self.assertEqual([e for e in errors if not e.startswith("first_stage:")], [])
        self.assertIn("sha256(gds/first_stage.gds)", errors[0])

    def test_gds_byte_edit_fails(self):
        g = self.stage_file("output_stage", "gds/output_stage.gds")
        g.write_bytes(g.read_bytes() + b"\0")
        self.assertEqual(self.check(), 1)

    # -------------------------------------------------- recorded digests ---
    def test_stale_digest_at_any_recorded_binding_fails_naming_it(self):
        for stage, rel, path in BINDINGS:
            with self.subTest(stage=stage, rel=rel, key=".".join(path)):
                errors = self.fresh(stage, rel, path, STALE)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"{rel} {'.'.join(path)} {STALE!r}", errors[0])

    def test_absent_digest_at_any_recorded_binding_fails_naming_it(self):
        # issue #338's rule: a missing hash must fail, never compare None to None
        for stage, rel, path in BINDINGS:
            with self.subTest(stage=stage, rel=rel, key=".".join(path)):
                errors = self.fresh(stage, rel, path, MISSING)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"{rel} {'.'.join(path)} None", errors[0])

    def test_drc_input_recorded_as_something_else_fails(self):
        for stage, _ctl in (("first_stage", "negctl-w"), ("output_stage", "negctl-c_width")):
            with self.subTest(stage=stage):
                errors = self.fresh(stage, f"evidence/{stage}.drc.klt.json",
                                    ("provenance", "input", "role"), "schematic")
                self.assertEqual(errors, [(f"{stage}: evidence/{stage}.drc.klt.json "
                                           f"provenance.input.role 'schematic' != 'layout'")])

    def test_negative_control_evidence_path_drift_fails(self):
        # the summary points its evidence field at the positive envelope, which
        # would leave the control's own envelope unchecked
        errors = self.fresh("output_stage", "results.json", ("negative_control", "evidence"),
                            "evidence/output_stage.lvs.klt.json")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("results.json negative_control.evidence", errors[0])
        self.assertIn("evidence/output_stage.negctl-c_width.lvs.klt.json", errors[0])

    # ------------------------------------------------- missing artifacts --
    def test_missing_gds_fails_naming_the_stage_and_file(self):
        self.stage_file("output_stage", "gds/output_stage.gds").unlink()
        self.assertEqual(self.check(), 1)
        errors = self.errors()
        self.assertIn("output_stage: missing routed GDS gds/output_stage.gds", errors)
        self.assertEqual([e for e in errors if e.startswith("first_stage:")], [])

    def test_missing_envelope_fails_naming_the_artifact(self):
        seen = set()
        for stage, rel, _path in BINDINGS:
            if rel == "results.json" or rel in seen:
                continue
            seen.add(rel)
            with self.subTest(stage=stage, rel=rel):
                root = scratch()
                self.addCleanup(shutil.rmtree, root, True)
                (root / "layout" / stage / rel).unlink()
                errors = stage_errors(root, stage)
                self.assertEqual(len(errors), 1, errors)
                self.assertEqual(errors[0], f"{stage}: missing envelope {rel}")

    def test_missing_results_json_fails_naming_the_stage(self):
        self.stage_file("first_stage", "results.json").unlink()
        self.assertEqual(self.check(), 1)
        self.assertEqual(self.errors(), ["first_stage: missing results.json"])

    # ------------------------------------------------------ record shape --
    def test_non_object_record_fails_naming_the_stage_and_file(self):
        artifacts = dict.fromkeys((stage, rel) for stage, rel, _path in BINDINGS)
        for stage, rel in artifacts:
            path = self.stage_file(stage, rel)
            original = path.read_bytes()
            try:
                for payload in ("null", "[]", "false"):
                    with self.subTest(stage=stage, rel=rel, payload=payload):
                        path.write_text(payload)
                        output = StringIO()
                        with redirect_stdout(output):
                            status = self.check()
                        self.assertEqual(status, 1, output.getvalue())
                        self.assertIn(f"INCONSISTENT: {stage}: {rel}", output.getvalue())
            finally:
                path.write_bytes(original)

    def test_non_object_nested_record_fails_naming_the_file_and_key(self):
        stage = "output_stage"
        lvs = f"evidence/{stage}.lvs.klt.json"
        for rel, key_path in (
            ("results.json", ("routed",)),
            ("results.json", ("lvs",)),
            ("results.json", ("negative_control",)),
            (lvs, ("provenance",)),
            (lvs, ("provenance", "input")),
            (lvs, ("environment",)),
        ):
            with self.subTest(rel=rel, key_path=key_path):
                errors = self.fresh(stage, rel, key_path, ["malformed"])
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"{stage}: {rel} {'.'.join(key_path)}", errors[0])

    def test_unknown_schema_fails_loudly(self):
        errors = self.fresh("first_stage", "results.json", ("schema",),
                            "gf180-opamp.layout-first-stage.results/9")
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("gf180-opamp.layout-first-stage.results/9", errors[0])

    def test_missing_cell_name_fails_naming_the_stage(self):
        errors = self.fresh("output_stage", "results.json", ("routed", "cell"), MISSING)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("output_stage: results.json routed.cell", errors[0])

    def test_missing_altered_parameter_fails_naming_the_stage(self):
        errors = self.fresh("output_stage", "results.json",
                            ("negative_control", "altered_parameter"), MISSING)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("output_stage: results.json negative_control.altered_parameter", errors[0])

    def test_unreadable_results_json_fails_naming_the_stage(self):
        self.stage_file("first_stage", "results.json").write_text("{not json")
        self.assertEqual(self.check(), 1)
        self.assertEqual(len(stage_errors(self.root, "first_stage")), 1)

    # ------------------------------------------------- the core's inputs ---
    def test_core_erc_spec_edit_fails_naming_the_report_and_spec(self):
        for name in check_stage_evidence.ERC_REPORTS:
            with self.subTest(name=name):
                root = scratch()
                self.addCleanup(shutil.rmtree, root, True)
                spec = f"evidence/opamp_two_stage.{name}.spec.json"
                edit_json(root / "layout/opamp_two_stage" / spec, lambda d: d["ties"].pop())
                errors = stage_errors(root, "opamp_two_stage")
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(f"{name}.klt.json provenance.spec.content_hash", errors[0])
                self.assertIn(spec, errors[0])

    def test_core_schematic_change_without_a_new_layout_fails(self):
        net = self.root / "design/netlist/opamp_two_stage.spice"
        text = net.read_text()
        for old, new in (("L=2u W=36u nf=12", "L=2u W=48u nf=12"),  # a resized device
                         ("XM1 n1 vinn", "XM1 n1 vinp"),             # a rewired one
                         ("\nXRZ ", "\n* XRZ ")):                    # a dropped one
            with self.subTest(new=new):
                self.assertIn(old, text)
                net.write_text(text.replace(old, new, 1))
                errors = self.errors()
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("opamp_two_stage: the device cards of ref/", errors[0])
        # the checkout-specific comment xschem writes is not a device card
        net.write_text(text.replace("** sch_path: ", "** sch_path: /elsewhere", 1))
        self.assertEqual(self.errors(), [])

    def test_core_reference_edit_fails_naming_both_bindings(self):
        ref = self.stage_file("opamp_two_stage", "ref/opamp_two_stage.klt.spice")
        ref.write_text(ref.read_text().replace("W=36u", "W=48u", 1))
        errors = self.errors()
        self.assertEqual(len(errors), 2, errors)
        self.assertIn("environment.reference_sha256", errors[0])
        self.assertIn("device cards", errors[1])

    # -------------------------------------------------------------- CLI ---
    def test_cli_names_the_stage_artifact_and_failure_count(self):
        self.stage_file("output_stage", "gds/output_stage.gds").write_bytes(
            self.stage_file("first_stage", "gds/first_stage.gds").read_bytes())
        out = subprocess.run(
            [sys.executable, str(LAYOUT_DIR / "check_stage_evidence.py"), "--root", str(self.root)],
            capture_output=True, text=True)
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertEqual(out.stderr, "")
        self.assertIn("INCONSISTENT: output_stage: sha256(gds/output_stage.gds) ", out.stdout)
        n = sum(1 for st, _rel, _path in BINDINGS if st == "output_stage")
        self.assertIn(f"layout stage evidence: {n} failure(s)", out.stdout)
        self.assertNotIn("first_stage:", out.stdout)

    def test_checker_imports_without_klayout(self):
        code = ("import sys; sys.modules['klayout'] = None; "
                f"sys.path.insert(0, {str(LAYOUT_DIR)!r}); import check_stage_evidence; "
                f"sys.exit(check_stage_evidence.main(['--root', {str(self.root)!r}]))")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("klayout", out.stderr)


class CommittedStages(unittest.TestCase):
    """The committed stages themselves, at the tree this file lives in."""

    def test_committed_stages_pass(self):
        self.assertEqual(check_stage_evidence.main([]), 0)


if __name__ == "__main__":
    unittest.main()
