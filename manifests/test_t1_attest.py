#!/usr/bin/env python3
"""Offline tests for manifests/t1_attest.py (issues #160, #241). Runs on a scratch copy."""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "manifests"))
import t1_attest  # noqa: E402

SKIP = ("/records/", "/corners/", "/netlist-snapshots/", "/probes/", ".loom/", ".agents/", ".claude/")


def scratch() -> Path:
    tmp = Path(tempfile.mkdtemp())
    files = subprocess.check_output(["git", "-C", str(REPO), "ls-files"], text=True).splitlines()
    for rel in files:
        if any(s in "/" + rel for s in SKIP) or not (REPO / rel).is_file():
            continue
        dst = tmp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, dst)
    # working-tree (possibly uncommitted) generated files
    for rel in ("manifests/attest",):
        shutil.copytree(REPO / rel, tmp / rel, dirs_exist_ok=True)
    return tmp


class T1Attest(unittest.TestCase):
    def setUp(self):
        self.root = scratch()
        self.addCleanup(shutil.rmtree, self.root, True)

    def test_committed_state_is_current(self):
        self.assertEqual(t1_attest.main(["--root", str(self.root), "--check"]), 0)

    def test_testbench_edit_is_stale(self):
        tb = self.root / "sim/gain-gbw-pm/testbench/tb_gain_gbw_pm.spice"
        tb.write_text(tb.read_text() + "* edited\n")
        self.assertEqual(t1_attest.main(["--root", str(self.root), "--check"]), 1)

    def test_missing_testbench_refuses_to_attest(self):
        (self.root / "sim/noise/testbench/tb_noise.spice").unlink()
        self.assertEqual(t1_attest.main(["--root", str(self.root)]), 2)

    def test_bench_reuse_pins_the_reused_bench(self):
        # gain-gbw-pm-mc has no testbench/ of its own: the inventory pins the reused gain bench
        inv = t1_attest.testbench_inventory(self.root)
        entry = next(e for e in inv["experiments"] if e["experiment"] == "gain-gbw-pm-mc")
        self.assertEqual(entry["testbenches"][0]["path"],
                         "sim/gain-gbw-pm/testbench/tb_gain_gbw_pm.spice")
        self.assertIn("stages a derived copy", entry["testbench_reuse"])
        self.assertFalse(entry["run_by_characterize_sh"])

    def test_undocumented_bench_reuse_refuses_to_attest(self):
        r = self.root / "sim/gain-gbw-pm-mc/README.md"
        r.write_text(r.read_text().replace("sim/gain-gbw-pm/testbench/tb_gain_gbw_pm.spice", "sim/other/tb.spice"))
        self.assertEqual(t1_attest.main(["--root", str(self.root)]), 2)

    def test_reused_bench_edit_is_stale(self):
        tb = self.root / "sim/gain-gbw-pm/testbench/tb_gain_gbw_pm.spice"
        tb.write_text(tb.read_text() + "* edited for the mismatch campaign\n")
        self.assertEqual(t1_attest.main(["--root", str(self.root), "--check"]), 1)

    def test_missing_license_refuses_to_attest(self):
        (self.root / "LICENSE").unlink()
        self.assertEqual(t1_attest.main(["--root", str(self.root)]), 2)

    def test_sch_path_comment_is_ignored_for_netlist_hash(self):
        n = self.root / "design/netlist/opamp_two_stage.spice"
        lines = n.read_text().splitlines(keepends=True)
        lines[0] = "** sch_path: /somewhere/else/opamp_two_stage.sch\n"
        n.write_text("".join(lines))
        self.assertEqual(t1_attest.main(["--root", str(self.root), "--check"]), 0)

    def test_manifest_pin_drift_is_caught(self):
        m = self.root / "manifests/gf180-opamp.json"
        m.write_text(m.read_text().replace("sha256:", "sha256:0", 1))
        self.assertEqual(t1_attest.main(["--root", str(self.root), "--check"]), 1)

    # --------------------------- items 2, 3, 4 and 11: the full core (#241) ---
    def _edit_json(self, rel, fn):
        p = self.root / rel
        d = json.loads(p.read_text())
        fn(d)
        p.write_text(json.dumps(d))

    def _refuses(self, message):
        """Neither mode accepts the tree, and write mode leaves the manifest alone."""
        manifest = (self.root / "manifests/gf180-opamp.json").read_bytes()
        for argv in ([], ["--check"]):
            with self.subTest(argv=argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(t1_attest.main(["--root", str(self.root)] + argv), 2)
                self.assertIn(message, err.getvalue())
        self.assertEqual((self.root / "manifests/gf180-opamp.json").read_bytes(), manifest)

    def test_edited_core_gds_refuses_to_attest(self):
        gds = self.root / "layout/opamp_two_stage/gds/opamp_two_stage.gds"
        gds.write_bytes(gds.read_bytes() + b"\0")
        self._refuses("is not the GDS")

    def test_core_missing_a_device_refuses_to_attest(self):
        self._edit_json("layout/opamp_two_stage/results.json", lambda d: d["instances"].remove("XCC"))
        self._refuses("lays out")

    def test_core_missing_a_pin_refuses_to_attest(self):
        self._edit_json("layout/opamp_two_stage/results.json",
                        lambda d: d["routed"]["pins_labelled"].remove("ibias"))
        self._refuses("labels")

    def test_undocumented_core_regeneration_refuses_to_attest(self):
        r = self.root / "layout/opamp_two_stage/README.md"
        r.write_text(r.read_text().replace("layout/opamp_two_stage/regen.sh", "some/other.sh"))
        self._refuses("does not document")

    def test_integrator_area_must_be_the_measured_one(self):
        self._edit_json("manifests/integrator.json", lambda d: d.update(area=0.5))
        self._refuses("gds/area")

    def test_failing_layout_report_is_not_pinned(self):
        for stem, field in (("drc.klt", "status"), ("lvs.klt", "status"),
                            ("erc-supply.klt", "erc_status")):
            rel = f"layout/opamp_two_stage/evidence/opamp_two_stage.{stem}.json"
            before = (self.root / rel).read_text()
            with self.subTest(report=stem):
                self._edit_json(rel, lambda d: d.update({field: "violations"}))
                self._refuses(f"{field} is 'violations'")
            (self.root / rel).write_text(before)

    def test_layout_report_of_another_gds_is_not_pinned(self):
        self._edit_json("layout/opamp_two_stage/evidence/opamp_two_stage.drc.klt.json",
                        lambda d: d["provenance"]["input"].update(content_hash="sha256:0"))
        self._refuses("does not describe the committed GDS")

    def test_dropped_layout_citation_is_caught(self):
        for item in ("3", "4", "11"):
            with self.subTest(item=item):
                before = (self.root / "manifests/gf180-opamp.json").read_text()
                self._edit_json("manifests/gf180-opamp.json", lambda d: d["evidence"].pop(item))
                self.assertEqual(t1_attest.main(["--root", str(self.root), "--check"]), 1)
                (self.root / "manifests/gf180-opamp.json").write_text(before)


if __name__ == "__main__":
    unittest.main()
