#!/usr/bin/env python3
"""Tests for the characterization report generator (issue #50). No simulator.

Every mutation test works on a throw-away copy of the committed records and
spec (never the originals).

    python3 sim/report/test_report.py          # or: python3 -m unittest
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import characterization_report as cr  # noqa: E402
import extract_mc as em  # noqa: E402
import report_common as rc  # noqa: E402

REPO = HERE.parent.parent
MANIFEST = HERE / "selection.json"
# The selected records are the staged-model open_pdks f6eeac7 set (issue #240; the c6d73a3
# records they re-pin stay committed as historical evidence). A selected record's retained
# bytes are committed, a tracked copy its record declares byte-identical (`*_TWIN`), or in the
# artifact store pinned by manifests/artifacts (issue #271); see report_common.resolve_retained.
FULL_SSP_REC = "20261018-215237-119ceb4"  # power + slew + swing, swing re-derivable (selected, issue #240 re-pin)
SWING_REC = FULL_SSP_REC  # the revised-design run judges all three figures in one record
LEGACY_FULL_SSP_REC = "20261009-142137-1dab1db"  # pre-retune DUT: swing data vin/vout only (not re-derivable)
LEGACY_SWING_REC = "20261009-143715-4d5aa43"  # pre-retune DUT: swing only, with the M6/M7 saturation vectors
LEGACY_RECS = {"noise": "sim/noise/records/20261009-082007-68b4567.md", "cmrr": "sim/cmrr/records/20261009-105631-30ec86d.md",
               "psrr": "sim/psrr/records/20261009-105929-30ec86d.md"}  # pre-retune, unfingerprinted
SSP = "sim/slew-swing-power/records/"
GMC = "sim/gain-gbw-pm-mc"
GMC_REC = "20261018-200352-119ceb4"  # issue #129 campaign, selected by issue #172 (issue #240 re-pin)
GMC_MD = f"{GMC}/records/{GMC_REC}.md"
GMC_CSV = f"{GMC}/corners/{GMC_REC}/samples.csv"
CMRR_REC = "20261018-215233-119ceb4"  # selected 45-point CMRR grid record (issue #240 re-pin)
CMRR_MD = f"sim/cmrr/records/{CMRR_REC}.md"
PSRR_REC = "20261018-215235-119ceb4"  # selected 45-point PSRR grid record (issue #240 re-pin)
PSRR_MD = f"sim/psrr/records/{PSRR_REC}.md"
NOISE_REC = "20261018-215228-119ceb4"  # selected 45-point noise grid record (issue #240 re-pin)
NOISE_MD = f"sim/noise/records/{NOISE_REC}.md"
ICMR = "sim/input-common-mode"
ICMR_REC = "20261102-223808-79ec73a"  # issue #90 record (issue #240 re-pin, PR #294)
ICMR_MD = f"{ICMR}/records/{ICMR_REC}.md"
ICMR_CSV = f"{ICMR}/corners/{ICMR_REC}/samples.csv"  # cited path; the bytes are the tracked copy below
ICMR_TWIN = f"{ICMR}/corners/20261010-164310-0127eb7/samples.csv"
OFF = "sim/offset-mc"
CMC = "sim/cmrr-mc"
CMC_REC = "20261018-185100-2cee40d"  # issue #61 campaign, selected by issue #124 (issue #240 re-pin)
CMC_MD = f"{CMC}/records/{CMC_REC}.md"
CMC_CSV = f"{CMC}/corners/{CMC_REC}/samples.csv"
PMC = "sim/psrr-mc"
PMC_REC = "20261102-164715-66ddda7"  # issue #99 campaign, selected by issue #182 (issue #240 re-pin)
PMC_MD = f"{PMC}/records/{PMC_REC}.md"
PMC_CSV = f"{PMC}/corners/{PMC_REC}/samples.csv"  # cited path; the bytes are the tracked copy below
PMC_TWIN = f"{PMC}/corners/20261011-145434-286b06c/samples.csv"
OFF_GRID_REC = "20261102-180605-ce516ce"  # issue #106: 45-point PVT grid, N=300 per point (selected, issue #240 re-pin)
OFF_NOM_REC = "20261009-072205-96bf3cc"  # issue #45: 5 corners at 27 C / 3.30 V
OFF_GRID_MD = f"{OFF}/records/{OFF_GRID_REC}.md"
OFF_NOM_MD = f"{OFF}/records/{OFF_NOM_REC}.md"
OFF_GRID_CSV = f"{OFF}/corners/{OFF_GRID_REC}/offset_samples.csv"  # cited path; the bytes are the copy below
OFF_GRID_TWIN = f"{OFF}/corners/20261010-185141-e4be1ac/offset_samples.csv"
OFF_NOM_CSV = f"{OFF}/corners/{OFF_NOM_REC}/offset_samples.csv"  # nominal-format record's retained table
GAIN_STUDY_MD = "sim/gain-gbw-pm/records/20261018-220333-119ceb4.md"  # issue #70 side study (supplementary, #121; #240 re-pin)
SSP_STUDY_MD = "sim/slew-swing-power/records/20261018-220343-119ceb4.md"  # issue #97 side study (supplementary, #121; #240 re-pin)
PSRR = "sim/psrr"
PSRR_STUDY_REC = "20261018-220353-119ceb4"  # issue #155 full RZ x CC x PVT study (bound-free supplementary, #173; #240 re-pin)
PSRR_STUDY_MD = f"{PSRR}/records/{PSRR_STUDY_REC}.md"
PSRR_STUDY_DIR = f"{PSRR}/corners/{PSRR_STUDY_REC}"  # cited dir; its curves are the tracked copies below
PSRR_STUDY_TWIN = f"{PSRR}/corners/20261018-152838-0579f26"
PSRR_PLAN = f"{PSRR_STUDY_DIR}/partitions.json"
PSRR_MANIFEST = f"manifests/artifacts/psrr-{PSRR_STUDY_REC}.manifest.json"
STEP = "sim/step-response"
STEP_REC = "20261018-220328-119ceb4"  # issue #113 retuned follower step record (ungraded supplementary, #198; #240 re-pin)
STEP_PRE_RETUNE_REC = "20261010-082214-a2cc91f"  # issue #113 first record: pre-retune DUT
STEP_MD = f"{STEP}/records/{STEP_REC}.md"
STEP_DIR = f"{STEP}/corners/{STEP_REC}"  # cited dir; its transients are the tracked copies below
STEP_TWIN = f"{STEP}/corners/20261018-030154-517c6bb"
STEP_PRE_RETUNE_DIR = f"{STEP}/corners/{STEP_PRE_RETUNE_REC}"  # DUT-rejection test reads its traces
STEP_FIX_DAT = f"{STEP_TWIN}/typical_27c_3.30v.dat"  # not-settled fixture point


def make_root(tmp: Path) -> Path:
    """Copy the committed record Markdown + spec into a scratch repo root."""
    for p in (REPO / "sim").glob("*/records/*.md"):
        dst = tmp / p.relative_to(REPO)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, dst)
    net = tmp / "design" / "netlist"
    net.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / "design" / "netlist" / "opamp_two_stage.spice", net / "opamp_two_stage.spice")
    # psrr/measurement_config.py loads the shared passive helpers (issue #155)
    shutil.copy(REPO / "sim" / "passive_corners.py", tmp / "sim" / "passive_corners.py")
    for exp in ("gain-gbw-pm", "gain-gbw-pm-mc", "noise", "offset-mc", "cmrr", "cmrr-mc", "psrr", "psrr-mc", "slew-swing-power",
                "input-common-mode",
                "step-response"):  # step-response: the supplementary follower study's fingerprint source (issue #198)
        mc = tmp / "sim" / exp
        (mc / "testbench").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "sim" / exp / "measurement_config.py", mc / "measurement_config.py")
        for tb in (REPO / "sim" / exp / "testbench").glob("*.spice"):
            shutil.copy(tb, mc / "testbench" / tb.name)
    (tmp / "spec").mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / "spec" / "target-spec.md", tmp / "spec" / "target-spec.md")
    # issue #240: a record whose run bytes are in the artifact store (issue #271) is verified
    # against its manifest entry, so the committed manifests are report inputs too
    for p in (REPO / "manifests" / "artifacts").glob("*.manifest.json"):
        dst = tmp / p.relative_to(REPO)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, dst)
    # ICMR (issue #90): the retained per-sample evidence and the record addendum are report inputs
    # offset grid (issue #120): its retained per-sample evidence is a report input too
    # the runs the suite exercises only (issue #434): the wildcard searches copied seven
    # archival CSVs and 45 archival traces (~8 MiB) no test reads
    for p in (list((REPO / ICMR).glob("records/*-addendum/ADDENDUM.md"))
              + [REPO / ICMR_TWIN,
                 REPO / OFF_GRID_TWIN, REPO / OFF_NOM_CSV,
                 REPO / CMC_CSV,  # CMRR mismatch MC (issue #124)
                 REPO / PMC_TWIN,  # PSRR mismatch MC (issue #182)
                 REPO / GMC_CSV]  # gain/GBW/PM mismatch MC (issue #172)
              # full PSRR passive study (issue #173): the selected study's (issue #416) retained
              # per-cell curves, not every archival study's. Issue #240: these bytes are tracked
              # copies the selected records declare byte-identical (`*_TWIN`); the selected PSRR
              # study's partitions.json is store-only, pinned by the manifest copied above.
              + [*(REPO / PSRR_STUDY_TWIN).glob("*.psrr.dat")]
              # follower step-response study (issue #198): the selected and pre-retune runs'
              # retained per-point transients (the pre-retune DUT rejection needs its traces)
              + list((REPO / STEP_TWIN).glob("*.dat"))
              + list((REPO / STEP_PRE_RETUNE_DIR).glob("*.dat"))):
        dst = tmp / p.relative_to(REPO)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, dst)
    return tmp


def manifest(**over) -> dict:
    m = json.loads(MANIFEST.read_text())
    for k, v in over.items():
        k = k.replace("_", "-") if k != "offset_mc" else "offset-mc"
        if v is None:
            m["experiments"].pop(k, None)
        else:
            m["experiments"][k] = v
    return m


def rows_by_key(rep):
    return {r["key"]: r for r in rep["rows"]}


def artifact_entry(name, data):
    sha = hashlib.sha256(data).hexdigest()
    return {"name": name, "sha256": sha, "size": len(data), "kind": "evidence",
            "producer": {"tool": "klt"}, "uri": f"artifact:evidence/x/{sha}"}


class ScratchRootTest(unittest.TestCase):
    """Base fixture: a throw-away copy of the committed records + spec, per test.

    Collapsed from twelve hand-copied fixtures (issue #343); the copies had
    already drifted apart on how strictly `edit` checked its anchor, the same
    failure mode `sim/README.md` records for the bench runners under issue #30.
    The copy is built on the first `self.root` access (issue #452): a test that
    reads only the committed evidence never pays for it.
    """

    def setUp(self):
        self._t = None
        self._root = None

    @property
    def root(self) -> Path:
        if self._root is None:
            self._t = tempfile.TemporaryDirectory()
            self._root = make_root(Path(self._t.name))
        return self._root

    def tearDown(self):
        if self._t is not None:
            self._t.cleanup()
        self._t = self._root = None

    def build(self, m=None, **kw):
        return cr.build(self.root, m or manifest(), **kw)

    def rejects(self, rx, m=None, **kw):
        with self.assertRaisesRegex(cr.ReportError, rx):
            self.build(m, **kw)

    def edit(self, rel, old, new, count=1):
        """Rewrite exactly `count` occurrences of `old` in the scratch record `rel`.

        The anchor must occur exactly `count` times -- never merely "at least
        once". A pattern that matched more places than the caller meant to
        rewrite would otherwise leave the rest silently unmutated and the test
        would still pass (issue #343 step 3).
        """
        p = self.root / rel
        t = p.read_text()
        self.assertEqual(t.count(old), count, f"{rel}: {old!r} must occur exactly {count}x, found {t.count(old)}")
        p.write_text(t.replace(old, new, count))

    def rehash(self, rec_rel: str, cited_rel: str, copy_rel: str):
        """Issue #240: after mutating the tracked copy at `copy_rel` that the scratch record
        `rec_rel` declares byte-identical to its `cited_rel` evidence, declare the copy's new
        sha256 in the record. The mutation tests below are about the re-derivation checks
        (statistics vs samples), not about the declared-hash comparison, which has its own
        tests; without this the mutated copy would be refused for its hash alone."""
        p = self.root / rec_rel
        t = p.read_text()
        _, declared = cr.stored_twins(t, rec_rel.split("/")[1])["exact"][cited_rel]
        now = hashlib.sha256((self.root / copy_rel).read_bytes()).hexdigest()
        self.assertEqual(t.count(declared), 1, f"{rec_rel}: the declared sha256 must occur exactly 1x")
        p.write_text(t.replace(declared, now, 1))

    def open_offset_row(self):
        """Issue #62 / DR-0012: the committed offset row carries a bound tagged "proposed, not
        ratified". Put its Target cell back to `[TBD]` in the scratch spec -- the state before a
        bound was proposed -- so a test can exercise the untagged `measured-no-bound` path."""
        p = self.root / "spec" / "target-spec.md"
        t, n = re.subn(r"(?m)^(\| Input-referred offset \| ).*?( \| — \| )", r"\1**[TBD]**\2",
                       p.read_text())
        self.assertEqual(n, 1, "the offset row's Target cell must be replaced exactly once")
        p.write_text(t)

    def stage_plan(self, mutate=None):
        """Use the tracked plan as fixture data and update both pins in the scratch tree."""
        data = (REPO / PSRR_STUDY_TWIN / "partitions.json").read_bytes()
        if mutate:
            plan = json.loads(data)
            mutate(plan)
            data = json.dumps(plan).encode()
        p = self.root / PSRR_PLAN
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        mp = self.root / PSRR_MANIFEST
        doc = json.loads(mp.read_text())
        entry = next(e for e in doc["entries"] if e["name"] == PSRR_PLAN)
        new = artifact_entry(PSRR_PLAN, data)
        self.edit(PSRR_STUDY_MD, f"| `{PSRR_PLAN}` | {entry['size']} | `{entry['sha256']}` |",
                  f"| `{PSRR_PLAN}` | {new['size']} | `{new['sha256']}` |")
        entry.update(new)
        mp.write_text(json.dumps(doc))


class SupplementaryStudyTest(ScratchRootTest):
    """A bound-free supplementary study selected by a single manifest key."""

    KEY: str  # subclass sets its `supplementary` manifest key

    def without(self):
        m = manifest()
        m["supplementary"].pop(self.KEY)
        return m


class LazyScratchRoot(ScratchRootTest):
    """Issue #452: the scratch copy is built on the first `self.root` access, so
    a test that reads only the committed evidence never pays for its file
    copies; the reset the mutating subTest loops use (`fresh`) hands back a new
    copy, never a stale path to the dropped one."""

    def fresh(self):
        MigratedExperimentFreshness.fresh(self)

    def test_set_up_alone_copies_nothing_and_root_is_built_once(self):
        with mock.patch(f"{__name__}.make_root", wraps=make_root) as spy:
            self.fresh()
            self.assertEqual(spy.call_count, 0)
            first = self.root
            self.assertEqual(spy.call_count, 1)
            self.assertIs(self.root, first)
            self.fresh()
            self.assertEqual(spy.call_count, 1)
            self.assertIsNot(self.root, first)
            self.assertEqual(spy.call_count, 2)

    def test_fresh_hands_back_a_new_pristine_copy_and_drops_the_old_one(self):
        old = self.root
        (old / "dirty").write_text("mutated")
        self.fresh()
        new = self.root
        self.assertNotEqual(new, old)
        self.assertFalse(old.exists())
        self.assertFalse((new / "dirty").exists())
        self.assertTrue((new / "spec" / "target-spec.md").is_file())


class CommittedReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._report = None

    @classmethod
    def default_report(cls):
        """Build the shared, read-only report on the first content test that needs it."""
        if cls._report is None:
            cls._report = cr.build(REPO, cr.load_manifest(MANIFEST))
        return cls._report

    def test_deterministic_and_golden(self):
        a = cr.generate(REPO, MANIFEST)
        b = cr.generate(REPO, MANIFEST)
        self.assertEqual(a, b)
        out = REPO / cr.OUT_DIR_REL
        self.assertEqual((out / f"{cr.OUT_NAME}.md").read_text(), a[0], "committed report.md is stale")
        self.assertEqual((out / f"{cr.OUT_NAME}.json").read_text(), a[1], "committed report.json is stale")
        self.assertEqual((out / f"{cr.OUT_NAME}.evidence.json").read_text(), cr.render_evidence(a[1]),
                         "committed report.evidence.json is stale")
        self.assertEqual(cr.main(["--check"]), 0)

    def test_passive_studies_cited_only_for_their_rows(self):
        """Issues #95/#121: typical-passive limitation scoped per record; each selected side study is
        cited (derived, not hard-coded) for its own rows only."""
        rep = json.loads((REPO / cr.OUT_DIR_REL / f"{cr.OUT_NAME}.json").read_text())
        rows = rows_by_key(rep)
        gain_id, ssp_id = Path(GAIN_STUDY_MD).stem, Path(SSP_STUDY_MD).stem
        for k in ("gain", "gbw", "pm"):
            lim = " ".join(rows[k]["limitations"])
            self.assertIn(gain_id, lim)
            self.assertNotIn(ssp_id, lim)
            self.assertNotIn("are not swept", lim)
        gbw = " ".join(rows["gbw"]["limitations"])
        for frag in ("27/27 cells pass, 0 fail", "10.726"):
            self.assertIn(frag, gbw)
        self.assertIn("27/27 cells pass, 0 fail; range 64.47 .. 84.93 deg", " ".join(rows["pm"]["limitations"]))
        for k in ("slew", "swing", "power"):
            lim = " ".join(rows[k]["limitations"])
            self.assertIn("passives at typical only", lim)
            self.assertIn(ssp_id, lim)
            self.assertNotIn(gain_id, lim)
        self.assertIn("worst 14.25 V/us at ss / 125 C / 2.97 V, RZ best, CC worst", " ".join(rows["slew"]["limitations"]))
        noise = " ".join(rows["noise"]["limitations"])
        self.assertIn("passives at typical only", noise)
        self.assertNotIn(gain_id, noise)
        self.assertNotIn(ssp_id, noise)
        self.assertEqual(rows["gbw"]["verdict"], "PASS")
        self.assertEqual(rows["pm"]["verdict"], "PASS")

    def test_md_links_resolve_from_report_dir(self):
        """Issue #95 review: md links (incl. the passive studies) resolve relative to sim/reports/."""
        md_path = REPO / cr.OUT_DIR_REL / f"{cr.OUT_NAME}.md"
        md = md_path.read_text()
        for rel in (GAIN_STUDY_MD, SSP_STUDY_MD):
            study_link = os.path.relpath(rel, cr.OUT_DIR_REL).replace(os.sep, "/")
            self.assertIn(f"]({study_link})", md)
            self.assertTrue((md_path.parent / study_link).resolve().is_file())
        targets = re.findall(r"\]\(([^)\s]+)\)", md)
        self.assertTrue(targets)
        for t in targets:
            if "://" in t or t.startswith("#"):
                continue
            self.assertTrue((md_path.parent / t.split("#")[0]).resolve().exists(),
                            f"broken md link from {cr.OUT_DIR_REL}: {t}")

    def test_evidence_sidecar_binds_report_bytes(self):
        out = REPO / cr.OUT_DIR_REL
        raw = (out / f"{cr.OUT_NAME}.json").read_bytes()
        want = "sha256:" + hashlib.sha256(raw).hexdigest()
        ev = json.loads((out / f"{cr.OUT_NAME}.evidence.json").read_text())
        self.assertEqual(ev["kind"], "generic")
        self.assertEqual(ev["status"], "pass")
        self.assertEqual(ev["report"]["path"], "sim/reports/characterization-report.json")
        self.assertEqual(ev["provenance"]["input"]["content_hash"], want)
        man = json.loads((REPO / "manifests/gf180-opamp.json").read_text())
        self.assertEqual(man["evidence"]["8"], {"file": "sim/reports/characterization-report.evidence.json",
                                                "content_hash": want})
        # honest wrapper: the sidecar mirrors the report's own summary (any failing row stays visible
        # in the report, not hidden by 'pass'; after the issue #42 retune the committed report has none)
        rep = json.loads(raw)
        verdicts = [x.get("verdict") for x in rep["rows"] if x["status"] == "measured-verdict"]
        self.assertEqual(rep["summary"]["fail"], verdicts.count("FAIL"))
        self.assertEqual(rep["summary"]["pass"], verdicts.count("PASS"))
        self.assertEqual(rep["summary"]["ratified_rows_judged"], len(verdicts))
        self.assertGreater(len(verdicts), 0)
        self.assertEqual(ev["report_summary"], rep["summary"])
        self.assertNotIn("/home/", json.dumps(ev))
        self.assertIsNone(re.search(r"\d{4}-\d\d-\d\dT", json.dumps(ev)))

    def test_evidence_deterministic_two_dirs(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            self.assertEqual(cr.main(["--out-dir", a]), 0)
            self.assertEqual(cr.main(["--out-dir", b]), 0)
            for e in (".md", ".json", ".evidence.json"):
                self.assertEqual((Path(a) / f"{cr.OUT_NAME}{e}").read_bytes(), (Path(b) / f"{cr.OUT_NAME}{e}").read_bytes())

    def test_no_timestamps_hosts_or_absolute_paths(self):
        md, js = cr.generate(REPO, MANIFEST)
        for text in (md, js):
            self.assertNotIn(str(REPO), text)
            self.assertNotIn("/home/", text)
            self.assertIsNone(re.search(r"\d{4}-\d\d-\d\dT\d\d:\d\d", text))
        self.assertEqual(json.loads(js), json.loads(js))
        self.assertTrue(js.endswith("}\n"))

    def test_headline_facts(self):
        rep = self.default_report()
        r = rows_by_key(rep)
        self.assertEqual((r["pm"]["verdict"], r["pm"]["points_pass"], r["pm"]["points_total"]), ("PASS", 45, 45))
        self.assertEqual(r["pm"]["worst"], "71.99 deg")
        self.assertEqual(r["pm"]["worst_corner"], "fs / 125 C / 2.97 V")
        self.assertEqual((r["gain"]["verdict"], r["gain"]["worst"]), ("PASS", "93.79 dB"))
        self.assertEqual((r["gbw"]["verdict"], r["gbw"]["worst"]), ("PASS", "11.910 MHz"))
        self.assertEqual(rep["dut"]["normalised_sha256_prefix"], "33b58dac62c747de")
        self.assertEqual(rep["sources"]["gain-gbw-pm"]["record_id"], GAIN_REC)

    def test_slew_swing_power_rows(self):
        rep = self.default_report()
        r = rows_by_key(rep)
        self.assertEqual((r["slew"]["verdict"], r["slew"]["points_pass"], r["slew"]["worst"], r["slew"]["worst_corner"]),
                         ("PASS", 45, "15.50 V/us", "ss / 125 C / 2.97 V"))
        self.assertEqual((r["power"]["verdict"], r["power"]["worst"], r["power"]["worst_corner"]),
                         ("PASS", "310.98 uW", "ff / -40 C / 3.63 V"))
        self.assertEqual(r["power"]["spec_bound"], "≤ 350 uW")
        self.assertEqual((r["swing"]["verdict"], r["swing"]["worst"], r["swing"]["worst_corner"]),
                         ("PASS", "2.46 Vpp", "ss / 125 C / 2.97 V"))
        # swing comes from the record whose committed data re-derives it; slew/power from the full run
        self.assertEqual(r["swing"]["source"]["record_id"], SWING_REC)
        self.assertEqual(r["slew"]["source"]["record_id"], FULL_SSP_REC)
        self.assertEqual(r["swing"]["source"]["experiment"], "slew-swing-power")
        labels = [f["label"] for f in r["swing"]["figures"]]
        self.assertTrue(any("re-derived" in l for l in labels), labels)
        self.assertIn({"label": "stretch >= 2.6 Vpp (not a mandatory row), points holding", "value": "35/45",
                       "corner": None}, r["swing"]["figures"])
        self.assertFalse(any("cannot be re-derived" in l for l in r["swing"]["limitations"]))

    def test_unratified_rows_have_no_verdict(self):
        rep = self.default_report()
        r = rows_by_key(rep)
        k = "noise"
        self.assertEqual(r[k]["status"], "measured-no-bound", k)
        self.assertIsNone(r[k]["verdict"], k)
        self.assertTrue(r[k]["bound_open"], k)
        self.assertTrue(r[k]["worst"], k)
        # CMRR/PSRR carry DR-6 bounds tagged "proposed, not ratified": never graded either
        for k in ("cmrr", "psrr"):
            self.assertEqual(r[k]["status"], "proposed-not-graded", k)
            self.assertIsNone(r[k]["verdict"], k)
            self.assertFalse(r[k]["bound_open"], k)
            self.assertTrue(r[k]["spec_bound"].startswith("proposed, not ratified: "), k)
            self.assertIn("[DR-6]", r[k]["spec_bound"], k)
        k = "offset"
        self.assertEqual(r[k]["status"], "proposed-not-graded", k)
        self.assertIsNone(r[k]["verdict"], k)
        self.assertFalse(r[k]["bound_open"], k)
        self.assertTrue(r[k]["spec_bound"].startswith("proposed, not ratified: "), k)
        self.assertIn("[DR-12]", r[k]["spec_bound"], k)
        self.assertIsNone(r[k]["worst"], k)
        self.assertTrue(any("14.839" in f["value"] for f in r[k]["figures"]), r[k]["figures"])
        md = cr.render_md(rep)
        self.assertNotRegex(md, r"(noise|offset|CMRR|PSRR)[^|\n]*\|[^|\n]*\|[^|\n]*\| \*\*(PASS|FAIL)")
        self.assertIn("open (no ratified bound)", md)
        # the systematic CMRR record stays visible, but only as information, never as the row's statistic
        sys_dc = r["cmrr"]["figures"][0]  # first row of the record's worst-case table: the DC plateau
        self.assertEqual(sys_dc["value"].split(" dB")[0], "95.42")
        self.assertIn("not the row's statistic", sys_dc["label"])
        self.assertTrue(any("NOT the statistic of the proposed row" in l for l in r["cmrr"]["limitations"]))

    def test_all_spec_rows_present(self):
        rep = self.default_report()
        spec = cr.parse_spec(REPO / "spec" / "target-spec.md")
        keys = [r["key"] for r in rep["rows"]]
        for s in spec:
            self.assertIn(s["key"], keys)
        for k in ("gain", "gbw", "pm", "slew", "noise", "offset", "cmrr", "psrr", "swing", "power", "area", "post-layout"):
            self.assertIn(k, keys)
        r = rows_by_key(rep)
        for k in ("area", "post-layout"):
            self.assertEqual(r[k]["status"], "not-measured", k)
            self.assertIsNone(r[k]["verdict"], k)
        for k in ("slew", "swing", "power"):
            self.assertEqual(r[k]["status"], "measured-verdict", k)

    def test_proposed_row_is_not_graded(self):
        # DR-5's ICMR row is a proposal: never a verdict, never "no record", never counted as judged
        rep = self.default_report()
        r = rows_by_key(rep)["input-common-mode-range"]
        self.assertEqual(r["status"], "proposed-not-graded")
        self.assertIsNone(r["verdict"])
        self.assertIsNone(r["worst"])
        self.assertEqual(r["source"]["record_id"], ICMR_REC)  # issue #90: measured, source-pinned, still ungraded
        self.assertIn(ICMR_REC, r["spec_status"])  # the spec status column cites the selected (re-pin) record
        s = rep["summary"]
        self.assertEqual(s["proposed_not_graded"], 4)  # ICMR [DR-5], CMRR and PSRR [DR-6], offset [DR-12]
        self.assertEqual(s["ratified_rows_judged"], sum(1 for x in rep["rows"] if x["verdict"]))
        self.assertEqual(s["not_measured"], sum(1 for x in rep["rows"] if x["status"] == "not-measured"))
        md = cr.render_md(rep)
        line = next(l for l in md.splitlines() if l.startswith("| Input common-mode range |"))
        self.assertIn("proposed, not ratified", line)
        self.assertNotIn("no record", line)
        self.assertNotIn("not-measured", line)
        self.assertIn("4 proposed, not ratified (not graded)", md)

    def test_proposed_rows_backed_by_a_selected_record_are_not_graded(self):
        # DR-6: CMRR and PSRR have selected records, yet a proposed bound is never graded and the
        # record's worst value is never placed beside it (the systematic CMRR figure is optimistic)
        rep = self.default_report()
        r = rows_by_key(rep)
        md = cr.render_md(rep)
        for k, name in (("cmrr", "CMRR"), ("psrr", "PSRR")):
            row = r[k]
            self.assertEqual(row["status"], "proposed-not-graded", k)
            self.assertIsNone(row["verdict"], k)
            self.assertIsNone(row["worst"], k)
            self.assertIsNone(row["worst_corner"], k)
            self.assertIsNone(row["points_total"], k)
            self.assertIsNotNone(row["source"], k)  # still traceable, just not graded
            self.assertIn(k, rep["sources"])
            self.assertIn("DR-6", row["spec_status"], k)
            self.assertTrue(row["figures"], k)
            self.assertTrue(all("information only" in f["label"] for f in row["figures"]), k)
            line = next(l for l in md.splitlines() if l.startswith(f"| {name} |"))
            cells = [c.strip() for c in line.strip("|").split("|")]
            self.assertTrue(cells[1].startswith("proposed, not ratified: "), line)
            self.assertEqual(cells[2], "proposed-not-graded", line)
            self.assertEqual(cells[3], "none", line)
            self.assertEqual(cells[4:7], ["-", "-", "-"], line)
            self.assertNotIn("dB (", cells[5])
        self.assertIn(CMC_REC, r["cmrr"]["spec_status"])  # the mismatch-inclusive record
        cmrr_line = next(l for l in md.splitlines() if l.startswith("| CMRR |"))
        self.assertNotIn("95.42", cmrr_line)

    def test_coverage_differs_and_is_reported(self):
        rep = self.default_report()
        r = rows_by_key(rep)
        # issue #120: the offset row now covers the same 45-point grid as the AC rows
        self.assertEqual(r["offset"]["coverage"]["points"], 45)
        self.assertEqual(r["offset"]["coverage"]["mc_samples_per_point"], 300)
        self.assertEqual(r["offset"]["coverage"]["temps_c"], [-40, 27, 125])
        for k in ("gain", "noise", "cmrr", "psrr", "slew", "swing", "power"):
            self.assertEqual(r[k]["coverage"]["points"], 45, k)
        # issue #124: the CMRR mismatch Monte Carlo record (5 corner points at 27 C / 3.30 V) is a
        # different population from the 45-point AC grids, and the report says so; the gain/GBW/PM
        # mismatch record (#172) covers the same 5-corner population
        self.assertEqual(r["cmrr"]["coverage"]["points"], 45)
        self.assertEqual(r["gain"]["coverage"]["points"], 45)
        self.assertTrue(any("coverage differs" in l for l in rep["limitations"]))
        without = cr.build(REPO, manifest(cmrr_mc=None, gain_gbw_pm_mc=None, psrr_mc=None))
        self.assertFalse(any("coverage differs" in l for l in without["limitations"]))
        # ... and a nominal offset selection is still disclosed as a coverage difference
        # (the committed nominal offset record measures the pre-retune DUT, whose offset is unchanged by
        # RZ/CC; retarget its DUT prefix in a scratch copy so it can be selected beside the current records)
        with tempfile.TemporaryDirectory() as d:
            root2 = make_root(Path(d))
            p2 = root2 / OFF_NOM_MD
            p2.write_text(p2.read_text().replace("81fbd914f8254a49", "33b58dac62c747de"))
            rep2 = cr.build(root2, manifest(offset_mc=OFF_NOM_MD, cmrr_mc=None, gain_gbw_pm_mc=None))
        self.assertTrue(any("coverage differs" in l for l in rep2["limitations"]))
        # the revised-design records were all re-measured at one pinned PDK revision, so no
        # pin difference is disclosed (test_pdk_mismatch_is_flagged_not_fatal covers the flag);
        # the re-pin set (issue #240) ran its local single units on ngspice 42 beside the fleet's
        # klt engine 46, while the sharded campaigns' local units ran ngspice 46: real
        # cross-source differences, disclosed and named
        self.assertFalse(any("PDK revision differs" in l for l in rep["limitations"]))
        ng = next(l for l in rep["limitations"] if l.startswith("ngspice versions differ"))
        self.assertIn("ngspice 42 <- cmrr (local), cmrr-mc (local), gain-gbw-pm (local), "
                      "gain-gbw-pm-mc (local)", ng)
        # the experiments listed after "ngspice 46 <-" are in alphabetical order, so match inside
        # that group, not on the prefix
        self.assertIn("input-common-mode (local)", ng.split("ngspice 46 <-", 1)[1])
        self.assertIn("offset-mc (local)", ng.split("ngspice 46 <-", 1)[1])
        for s in rep["sources"].values():
            self.assertRegex(s["sha256"], r"^[0-9a-f]{64}$")

    def test_generator_never_runs_a_simulator(self):
        src = (HERE / "characterization_report.py").read_text()
        for bad in ("subprocess", "os.system", "import socket", "urllib", "import requests"):
            self.assertNotIn(bad, src, bad)
        self.assertNotIn("ngspice -b", src)

GAIN = "sim/gain-gbw-pm/records/"
GAIN_REC = "20261018-215225-119ceb4"  # selected 45-point grid record (issue #168 fixtures; issue #240 re-pin)
TB = "sim/gain-gbw-pm/testbench/tb_gain_gbw_pm.spice"
MCFG = "sim/gain-gbw-pm/measurement_config.py"
OLD_GAIN_REC = "20261009-055759-2524b3e"


def fingerprint_record(root: Path, rec: str) -> None:
    """Fixture: stamp a copy of a gain record with the fingerprint block the
    driver would write for the CURRENT bench in `root` (never touches the repo)."""
    import types
    sys.path.insert(0, str(REPO / "sim"))
    mod = types.ModuleType("_mcfg_fixture")
    mod.__file__ = str(root / MCFG)
    exec(compile((root / MCFG).read_text(), str(root / MCFG), "exec"), mod.__dict__)
    sys.path.pop(0)
    texts = {k: (root / rel).read_text() for k, rel in mod.TESTBENCHES_REL.items()}
    p = root / GAIN / f"{rec}.md"
    text = p.read_text()
    text = re.sub(r"(?m)^- \*\*Measurement fingerprint\*\*:.*\n", "", text)
    text = re.sub(r"(?ms)^## Measurement fingerprint inputs\n.*?^```\n\n", "", text)
    text = text.replace("- **Corner matrix run**:", "\n".join(mod.fingerprint_lines(texts)) + "\n- **Corner matrix run**:", 1)
    text = text.replace("## Plots", "\n".join(mod.inputs_section(texts)) + "\n## Plots", 1)
    p.write_text(text)


class Mutations(ScratchRootTest):
    def test_unmodified_copy_matches_committed(self):
        self.assertEqual(cr.render_json(self.build()), cr.generate(REPO, MANIFEST)[1])

    NET = "design/netlist/opamp_two_stage.spice"

    def test_stale_dut_width_change_rejected(self):
        # all records retained; only the current netlist changes (issue #75)
        p = self.root / self.NET
        t = p.read_text()
        self.assertIn("W=72u", t)
        p.write_text(t.replace("W=72u", "W=73u", 1))
        with self.assertRaisesRegex(cr.ReportError, r"stale DUT.*Experiments needing a rerun: cmrr, cmrr-mc, gain-gbw-pm"):
            self.build()

    def test_stale_dut_check_cli_fails_and_writes_nothing(self):
        p = self.root / self.NET
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        out = self.root / "o"
        self.assertEqual(cr.main(["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(out), "--check"]), 2)
        self.assertFalse(out.exists())

    def test_wrapper_and_whitespace_normalisation_passes(self):
        p = self.root / self.NET
        t = p.read_text()
        self.assertRegex(t, r"(?m)^\*\*\.subckt")
        t2 = re.sub(r"(?m)^\*\*\.(subckt|ends)", r".\1", t)  # already-uncommented wrapper
        t2 = "\n".join(l + "  " if l.startswith("M") else l for l in t2.splitlines()) + "\n"
        self.assertNotEqual(t, t2)
        p.write_text(t2)
        self.assertEqual(cr.render_json(self.build()), cr.generate(REPO, MANIFEST)[1])

    def test_archival_marks_report_and_skips_gate(self):
        p = self.root / self.NET
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        rep = cr.build(self.root, manifest(), archival=True)
        self.assertTrue(rep["archival"])
        self.assertIn("ARCHIVAL", cr.render_md(rep))

    def test_archival_cannot_supply_signoff_outputs(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        base = ["--root", str(self.root), "--manifest", str(mp), "--archival"]
        self.assertEqual(cr.main(base), 2)  # needs explicit destination
        self.assertEqual(cr.main(base + ["--out-dir", str(self.root / "o"), "--check"]), 2)
        self.assertEqual(cr.main(base + ["--out-dir", str(self.root / cr.OUT_DIR_REL)]), 2)
        out = self.root / "o"
        self.assertEqual(cr.main(base + ["--out-dir", str(out)]), 0)
        self.assertFalse((out / f"{cr.OUT_NAME}.evidence.json").exists())

    def test_missing_record(self):
        (self.root / NOISE_MD).unlink()
        with self.assertRaisesRegex(cr.ReportError, "selected record is missing"):
            self.build()

    def test_mixed_dut_hash_rejected(self):
        self.edit(CMRR_MD, "33b58dac62c747de", "0123456789abcdef")
        with self.assertRaisesRegex(cr.ReportError, "different DUT versions"):
            self.build()

    def test_mixed_dut_hash_cli_exit_code(self):
        self.edit(PSRR_MD, "33b58dac62c747de", "0123456789abcdef")
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        self.assertEqual(cr.main(["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o")]), 2)
        self.assertFalse((self.root / "o").exists())

    def test_full_hash_vs_prefix_is_compatible(self):
        # gain records the 64-hex hash, the others only the prefix: must still match.
        rep = self.build()
        self.assertEqual(len(rep["sources"]["gain-gbw-pm"]["dut_sha256"]), 64)
        self.assertEqual(len(rep["sources"]["noise"]["dut_sha256"]), 16)

    def test_absent_experiment_is_not_measured(self):
        rep = self.build(manifest(psrr=None, noise=None))
        r = rows_by_key(rep)
        # PSRR's bound is proposed (DR-6): without a record it stays "proposed, not graded",
        # never a "not measured" row of the ratified table
        self.assertEqual(r["psrr"]["status"], "proposed-not-graded")
        self.assertEqual(r["psrr"]["figures"], [])
        self.assertEqual(r["noise"]["status"], "not-measured")
        self.assertIsNone(r["psrr"]["source"])
        self.assertEqual(r["pm"]["verdict"], "PASS")
        self.assertNotIn("psrr", rep["sources"])
        self.assertTrue(any("no record selected for psrr" in l for l in rep["limitations"]))

    def test_empty_selection_still_lists_every_row(self):
        rep = self.build({"experiments": {}})
        proposed = ("input-common-mode-range", "cmrr", "psrr", "offset")
        self.assertTrue(all(r["status"] == "not-measured" for r in rep["rows"] if r["key"] not in proposed))
        for k in proposed:
            self.assertEqual(rows_by_key(rep)[k]["status"], "proposed-not-graded", k)
        self.assertEqual(len(rep["rows"]), len(cr.parse_spec(self.root / "spec/target-spec.md")) + 1)

    def test_superseded_gain_record_rejected(self):
        for old in ("20260915-221407-1bb9a74", "20261003-030340-7bd8071"):
            with self.assertRaisesRegex(cr.ReportError, "superseded by 20261009-055759-2524b3e"):
                self.build(manifest(gain_gbw_pm=f"sim/gain-gbw-pm/records/{old}.md"))

    def test_superseded_allowed_only_explicitly(self):
        m = manifest(gain_gbw_pm="sim/gain-gbw-pm/records/20261003-030340-7bd8071.md")
        m["allow_superseded"] = ["20261003-030340-7bd8071"]
        # Allowed, but this provisional record carries no verdicts: still an error, never a silent result.
        with self.assertRaises(cr.ReportError):
            self.build(m)

    def test_record_outside_experiment_dir_rejected(self):
        with self.assertRaisesRegex(cr.ReportError, "not a record under"):
            self.build(manifest(noise="sim/cmrr/records/20261009-105631-30ec86d.md"))

    def test_unknown_experiment_in_manifest(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps({"experiments": {"bogus": "x"}}))
        with self.assertRaisesRegex(cr.ReportError, "unknown experiment"):
            cr.load_manifest(mp)

    def test_record_bound_must_match_spec(self):
        self.edit("spec/target-spec.md", "**≥ 60 dB [DR-2]**", "**≥ 65 dB [DR-2]**")
        with self.assertRaisesRegex(cr.ReportError, "not the current ratified bound"):
            self.build()

    def test_verdict_table_must_agree_with_point_table(self):
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 71.99 deg", "| **PASS** | 44/45 | 71.99 deg")
        with self.assertRaisesRegex(cr.ReportError, "disagrees with its own per-point table"):
            self.build()

    def test_gain_verdict_token_flip_rejected(self):
        # counts and worst value still agree; only the PASS token is flipped (issue #168)
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 93.79 dB", "| **FAIL** | 45/45 | 93.79 dB")
        with self.assertRaisesRegex(cr.ReportError, "verdict token FAIL disagrees"):
            self.build()

    def test_gain_false_pass_with_failing_point_rejected(self):
        # one PM point drops below 60 deg and the count/worst are fixed up to match,
        # so the only remaining contradiction is the false PASS token
        self.edit(f"{GAIN}{GAIN_REC}.md",
                  "| `fs` | 125 | 2.97 | 94.10 | 12.726 | 71.99 | ok | ok | ok | ok | |",
                  "| `fs` | 125 | 2.97 | 94.10 | 12.726 | 59.99 | ok | ok | ok | FAIL | |")
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 71.99 deg | fs / 125 C / 2.97 V |",
                  "| **PASS** | 44/45 | 59.99 deg | fs / 125 C / 2.97 V |")
        with self.assertRaisesRegex(cr.ReportError, "verdict token PASS disagrees"):
            self.build()

    def test_gain_binding_corner_non_worst_rejected(self):
        # typical / 27 C / 3.30 V is a mid-grid point, not the minimum of any row
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 93.79 dB | ss / 125 C / 2.97 V |",
                  "| **PASS** | 45/45 | 93.79 dB | typical / 27 C / 3.30 V |")
        with self.assertRaisesRegex(cr.ReportError, "binding corner .* is not a worst point"):
            self.build()

    def test_gain_tied_minimum_binding_corner_accepted(self):
        # fs / 125 C / 3.30 V is lowered into an exact display tie with the worst point:
        # a genuinely tied point is a valid binding corner
        self.edit(f"{GAIN}{GAIN_REC}.md", "| `fs` | 125 | 3.30 | 94.91 | 12.775 | 72.04 |",
                  "| `fs` | 125 | 3.30 | 94.91 | 12.775 | 71.99 |")
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 71.99 deg | fs / 125 C / 2.97 V |",
                  "| **PASS** | 45/45 | 71.99 deg | fs / 125 C / 3.30 V |")
        rep = self.build()
        self.assertEqual(rows_by_key(rep)["pm"]["worst_corner"], "fs / 125 C / 3.30 V")

    def test_gain_tie_within_display_tolerance_accepted(self):
        # 71.994 is within the documented display tolerance of the 71.99 minimum
        self.edit(f"{GAIN}{GAIN_REC}.md", "| `fs` | 125 | 3.30 | 94.91 | 12.775 | 72.04 |",
                  "| `fs` | 125 | 3.30 | 94.91 | 12.775 | 71.994 |")
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 71.99 deg | fs / 125 C / 2.97 V |",
                  "| **PASS** | 45/45 | 71.99 deg | fs / 125 C / 3.30 V |")
        self.build()

    def test_gain_stretch_count_rejected(self):
        self.edit(f"{GAIN}{GAIN_REC}.md", "open-loop DC gain >= 70 dB holds at 45/45 points.",
                  "open-loop DC gain >= 70 dB holds at 44/45 points.")
        with self.assertRaisesRegex(cr.ReportError, "stretch count .* disagrees"):
            self.build()

    def test_gain_stretch_total_rejected(self):
        self.edit(f"{GAIN}{GAIN_REC}.md", "open-loop DC gain >= 70 dB holds at 45/45 points.",
                  "open-loop DC gain >= 70 dB holds at 45/44 points.")
        with self.assertRaisesRegex(cr.ReportError, "stretch count .* disagrees"):
            self.build()

    def test_gain_verdict_token_cli_fails_and_writes_nothing(self):
        # issue #147 behavior: a rejected record must fail publication leaving no bundle behind
        self.edit(f"{GAIN}{GAIN_REC}.md", "| **PASS** | 45/45 | 93.79 dB", "| **FAIL** | 45/45 | 93.79 dB")
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        out = self.root / "o"
        self.assertEqual(cr.main(["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(out)]), 2)
        self.assertFalse(out.exists())

    def test_pdk_mismatch_is_flagged_not_fatal(self):
        self.edit(NOISE_MD, "(open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`", f"(open_pdks `{'a' * 40}`")
        rep = self.build()
        self.assertEqual(rep["sources"]["noise"]["pdk_open_pdks"], "a" * 40)  # the edit reached the PDK line
        self.assertTrue(any("PDK revision differs between/within sources: aaaaaaaaaaaa <- noise (recorded)" in l
                            for l in rep["limitations"]))

    def test_partial_grid_flagged(self):
        p = self.root / CMRR_MD
        t = p.read_text()
        t = "\n".join(l for l in t.splitlines() if not l.startswith("| ss / 125 C / 3.63 V")) + "\n"
        p.write_text(t)
        rep = self.build()
        self.assertEqual(rows_by_key(rep)["cmrr"]["coverage"]["points"], 44)
        self.assertTrue(any("partial grid" in l for l in rows_by_key(rep)["cmrr"]["limitations"]))

    def test_check_mode(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        args = ["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o")]
        self.assertEqual(cr.main(args + ["--check"]), 1)  # nothing committed yet
        self.assertEqual(cr.main(args), 0)
        self.assertEqual(cr.main(args + ["--check"]), 0)
        exts = (".md", ".json", ".evidence.json")
        first = [(self.root / "o" / f"{cr.OUT_NAME}{e}").read_bytes() for e in exts]
        self.assertEqual(cr.main(args), 0)
        self.assertEqual(first, [(self.root / "o" / f"{cr.OUT_NAME}{e}").read_bytes() for e in exts])
        (self.root / "o" / f"{cr.OUT_NAME}.md").write_text("stale\n")
        self.assertEqual(cr.main(args + ["--check"]), 1)
        self.assertEqual(cr.main(args), 0)
        ev = self.root / "o" / f"{cr.OUT_NAME}.evidence.json"
        ev.write_text(ev.read_text().replace('"pass"', '"fail"'))
        self.assertEqual(cr.main(args + ["--check"]), 1)
        ev.unlink()
        self.assertEqual(cr.main(args + ["--check"]), 1)

    def test_evidence_regenerates_after_source_mutation(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        args = ["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o")]
        self.assertEqual(cr.main(args), 0)
        rec = self.root / CMRR_MD
        rec.write_text(rec.read_text() + "\nextra line\n")
        self.assertEqual(cr.main(args + ["--check"]), 1)

    def test_no_passing_sidecar_on_generator_error(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        args = ["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o")]
        (self.root / CMRR_MD).unlink()
        self.assertEqual(cr.main(args), 2)
        self.assertFalse((self.root / "o").exists())
        self.assertEqual(cr.main(args + ["--check"]), 2)

    def test_ssp_single_record_for_all_rows(self):
        # the full run alone: all three rows from it (the revised design's record re-derives its swing)
        rep = self.build(manifest(slew_swing_power=f"{SSP}{FULL_SSP_REC}.md"))
        r = rows_by_key(rep)
        self.assertEqual({r[k]["source"]["record_id"] for k in ("slew", "swing", "power")}, {FULL_SSP_REC})
        self.assertFalse(any("cannot be re-derived" in l for l in r["swing"]["limitations"]))
        self.assertIn("slew-swing-power", rep["sources"])
        # the pre-retune full run (archival: its DUT is no longer the current one): swing not re-derivable
        old = cr.build(self.root, {"experiments": {"slew-swing-power": f"{SSP}{LEGACY_FULL_SSP_REC}.md"}}, archival=True)
        ro = rows_by_key(old)
        self.assertEqual({ro[k]["source"]["record_id"] for k in ("slew", "swing", "power")}, {LEGACY_FULL_SSP_REC})
        self.assertTrue(any("cannot be re-derived" in l for l in ro["swing"]["limitations"]))

    def test_ssp_row_from_a_record_that_did_not_judge_it(self):
        # (the swing-only record is a pre-retune one: archival, as its DUT is no longer the current one)
        m = {"experiments": {"slew-swing-power": {"power": f"{SSP}{LEGACY_SWING_REC}.md", "swing": f"{SSP}{LEGACY_SWING_REC}.md"}}}
        with self.assertRaisesRegex(cr.ReportError, "does not judge that row"):
            cr.build(self.root, m, archival=True)

    def test_ssp_unselected_row_is_not_measured(self):
        rep = self.build(manifest(slew_swing_power={"swing": f"{SSP}{SWING_REC}.md"}))
        r = rows_by_key(rep)
        self.assertEqual(r["swing"]["verdict"], "PASS")
        self.assertEqual((r["slew"]["status"], r["power"]["status"]), ("not-measured", "not-measured"))

    def test_ssp_manifest_shape(self):
        mp = self.root / "m.json"
        for bad, msg in (({"gain-gbw-pm": {"gain": "x"}}, "not a per-row object"),
                         ({"slew-swing-power": {"noise": "x"}}, "unknown row"),
                         ({"slew-swing-power": ["x"]}, "expected a record path")):
            mp.write_text(json.dumps({"experiments": bad}))
            with self.assertRaisesRegex(cr.ReportError, msg):
                cr.load_manifest(mp)

    def test_ssp_verdict_table_must_agree_with_point_table(self):
        self.edit(f"{SSP}{FULL_SSP_REC}.md", "| **PASS** | 45/45 | 310.98 uW", "| **PASS** | 45/45 | 300.00 uW")
        with self.assertRaisesRegex(cr.ReportError, "disagrees with its own per-point table"):
            self.build()

    def test_ssp_failed_point_is_counted(self):
        self.edit(f"{SSP}{SWING_REC}.md", "| **PASS** | 45/45 | 2.46 Vpp", "| **PASS** | 44/45 | 2.46 Vpp")
        with self.assertRaisesRegex(cr.ReportError, "disagrees with its own per-point table"):
            self.build()

    def test_proposed_classification_follows_the_in_row_tag(self):
        # without the in-row "proposed, not ratified" tag and without an ICMR record, the row is an
        # ordinary unmeasured row
        self.edit("spec/target-spec.md", "[DR-5] — proposed, not ratified**", "[DR-5]**")
        m = manifest(input_common_mode=None)
        r = rows_by_key(self.build(m))["input-common-mode-range"]
        self.assertEqual(r["status"], "not-measured")
        self.assertEqual(self.build(m)["summary"]["proposed_not_graded"], 3)  # CMRR, PSRR and offset still proposed
        # with the ICMR record selected, a ratified ICMR bound is never silently left ungraded (issue #90)
        with self.assertRaisesRegex(cr.ReportError, "no grader for the input common-mode range"):
            self.build()

    def test_proposed_dr6_classification_follows_the_in_row_tag(self):
        # without the tag, a CMRR/PSRR row backed by its record reverts to measured-no-bound with the
        # record's worst value (the pre-DR-6 behaviour); with it, the row is not graded
        self.edit("spec/target-spec.md", "≥ 50 dB each at 10 kHz [DR-6] — proposed, not ratified**",
                  "≥ 50 dB each at 10 kHz [DR-6]**")
        # issue #173: with the bound-free PSRR study selected, a ratified PSRR bound is never silently
        # left ungraded by it (the study has no grader); the primary-record behaviour is unchanged
        with self.assertRaisesRegex(cr.ReportError, "no grader for the study's figures"):
            self.build(manifest(psrr_mc=None))
        # issue #182: likewise the PSRR mismatch record has no grader for a ratified PSRR bound
        m = manifest()
        m["supplementary"].pop("psrr-passive-corners-full")
        with self.assertRaisesRegex(cr.ReportError, "no grader for the mismatch-inclusive PSRR"):
            self.build(m)
        m = manifest(psrr_mc=None)
        m["supplementary"].pop("psrr-passive-corners-full")
        r = rows_by_key(self.build(m))
        self.assertEqual(r["psrr"]["status"], "measured-no-bound")
        self.assertTrue(r["psrr"]["worst"].startswith("PSRR+ "))
        self.assertEqual(r["cmrr"]["status"], "proposed-not-graded")
        self.assertIsNone(r["cmrr"]["worst"])

    def test_ssp_bound_must_match_spec(self):
        self.edit("spec/target-spec.md", "**≤ 350 µW worst-case corner", "**≤ 340 µW worst-case corner")
        with self.assertRaisesRegex(cr.ReportError, "not the current ratified bound"):
            self.build()

    def test_ssp_not_run_rows_are_never_selected(self):
        # the earlier records judged power/swing but left slew NOT RUN: slew can never come from them
        sel = cr.latest_selection(self.root)["slew-swing-power"]
        self.assertEqual(sel, f"{SSP}{FULL_SSP_REC}.md")  # the newest record judges all three figures
        ex = cr.extract_ssp((self.root / SSP / "20261009-114727-1dab1db.md").read_text(), "x")
        self.assertNotIn("slew", ex["rows"])

    def test_latest_selection_skips_nothing_superseded(self):
        sel = cr.latest_selection(self.root)
        self.assertEqual(sel["gain-gbw-pm"], f"{GAIN}{GAIN_REC}.md")
        self.assertEqual(sel, json.loads(MANIFEST.read_text())["experiments"])

    def test_latest_selection_ignores_side_study_records(self):
        # a newer passive-corner study record (issue #70) is not a grid record
        rec = self.root / "sim/gain-gbw-pm/records/29991231-235959-0000000.md"
        rec.write_text("# gain/GBW/PM passive-corner study (RZ x CC) -- record 29991231-235959-0000000\n")
        self.assertEqual(cr.latest_selection(self.root)["gain-gbw-pm"],
                         f"{GAIN}{GAIN_REC}.md")

    def test_latest_selection_never_picks_a_deferred_record(self):
        # issue #240: DEFERRED_RECORDS names committed records that are the newest of their
        # experiment yet stay unselected for a reason of their own (the report has no cmrr-mc grid
        # extractor; the psrr-mc grid record is a new campaign, not a re-pin counterpart), so
        # --latest must not pick them by recency. Each really is the newest: lift its deferral and
        # it wins. A record that is not listed still wins by recency, whatever its PDK pin.
        sel = cr.latest_selection(self.root)
        self.assertEqual(sel, json.loads(MANIFEST.read_text())["experiments"])
        for rel, why in cr.DEFERRED_RECORDS.items():
            exp = Path(rel).parent.parent.name
            with self.subTest(exp):
                self.assertTrue((self.root / rel).is_file(), rel)  # a committed record, never a stray name
                self.assertTrue(why, rel)
                self.assertNotEqual(sel[exp], rel)
                self.assertLess(Path(sel[exp]).stem, Path(rel).stem)  # record ids start with their date
                with mock.patch.dict(cr.DEFERRED_RECORDS, clear=True):
                    self.assertEqual(cr.latest_selection(self.root)[exp], rel)
        body = "# Record 29991231-235959-0000000\n\n- **PDK revision**: gf180mcuD, open_pdks `%s` (via ciel-default)\n"
        rec = self.root / "sim/gain-gbw-pm/records/29991231-235959-0000000.md"
        rec.write_text(body % ("f" * 40))
        self.assertEqual(cr.latest_selection(self.root)["gain-gbw-pm"],
                         "sim/gain-gbw-pm/records/29991231-235959-0000000.md")

    def test_latest_selection_ignores_the_psrr_passive_study(self):
        # issue #155: the PSRR RZ x CC study lives beside the PSRR grid records but is never selected
        # as one by recency; issue #173: it is reported only under its explicit bound-free key
        want = json.loads(MANIFEST.read_text())["experiments"]["psrr"]
        rec = self.root / "sim/psrr/records/29991231-235959-0000000.md"
        rec.write_text("# PSRR passive-corner study (RZ x CC) -- record 29991231-235959-0000000\n")
        self.assertEqual(cr.latest_selection(self.root)["psrr"], want)
        self.assertEqual([k for k, v in cr.SUPPLEMENTARY.items() if v["experiment"] == "psrr"],
                         ["psrr-passive-corners-full"])
        self.assertTrue(cr.SUPPLEMENTARY["psrr-passive-corners-full"]["bound_free"])

    def test_latest_selection_picks_the_offset_pvt_grid_record(self):
        # issue #120: the full-grid offset record is read by the offset extractor, not a side study
        self.assertNotIn("offset-mc", cr.STUDY_TITLES)
        self.assertEqual(cr.latest_selection(self.root)["offset-mc"], OFF_GRID_MD)




class MeasurementConfigFreshness(ScratchRootTest):
    """Issue #85: measurement-configuration fingerprint alongside DUT identity."""

    def setUp(self):
        super().setUp()
        self.gain = json.loads(MANIFEST.read_text())["experiments"]["gain-gbw-pm"]
        self.rec = Path(self.gain).stem
        self.m = manifest()

    def stamped(self):
        fingerprint_record(self.root, self.rec)

    def test_unfingerprinted_records_disclosed_as_unknown(self):
        # the selected records are the fingerprinted f6eeac7 re-pin set (issue #240): all current,
        # so nothing selected is disclosed as unknown
        rep = cr.build(self.root, manifest())
        for e, s in rep["sources"].items():
            self.assertEqual(s["measurement_config"]["status"], "current", e)
        # no selected experiment is disclosed as unknown (the 27-cell side studies predate
        # fingerprinting and still are, under their own `supplementary` limitations)
        self.assertEqual([l for l in rep["limitations"]
                          if "freshness unknown" in l and not l.startswith("supplementary ")], [])
        # a record without the fingerprint is disclosed as unknown, never "current", and never given a
        # back-filled fingerprint: strip it from the registered experiments whose committed records
        # once predated their instrumentation (issues #180, #197)
        for exp in (cr.CMRR_MC_EXP, cr.GAIN_MC_EXP, cr.ICMR_EXP):
            with self.subTest(exp):
                self.tearDown()
                self.setUp()
                p = self.root / manifest()["experiments"][exp]
                t = p.read_text()
                self.assertIn("- **Measurement fingerprint**:", t)
                t = re.sub(r"(?m)^- \*\*Measurement fingerprint\*\*:.*\n", "", t)
                t = re.sub(r"(?ms)^## Measurement fingerprint inputs\n.*?^```\n(\n|\Z)", "", t)
                p.write_text(t)
                rep = self.build()
                mc = rep["sources"][exp]["measurement_config"]
                self.assertEqual(mc["status"], "unknown")
                self.assertIn("predates measurement fingerprinting", mc["detail"])
                self.assertNotIn("fingerprint", mc)  # no fabricated historical fingerprint
                self.assertIn(f"{exp}: measurement-configuration freshness unknown", " ".join(rep["limitations"]))
                self.assertIn("freshness unknown", cr.render_md(rep))
        self.tearDown()
        self.setUp()
        # a pre-fingerprinting record (the pre-retune cmrr, archival: its DUT is not the current one)
        # is still disclosed as unknown, never "current"
        old = cr.build(self.root, {"experiments": {"cmrr": LEGACY_RECS["cmrr"]}}, archival=True)
        self.assertEqual(old["sources"]["cmrr"]["measurement_config"]["status"], "unknown")
        self.assertIn("cmrr: measurement-configuration freshness unknown", " ".join(old["limitations"]))

    def test_matching_fingerprint_is_current(self):
        self.stamped()
        rep = cr.build(self.root, self.m)
        self.assertEqual(rep["sources"]["gain-gbw-pm"]["measurement_config"]["status"], "current")
        self.assertFalse(any(l.startswith("gain-gbw-pm: measurement-configuration") for l in rep["limitations"]))

    def test_changed_load_bias_or_analysis_invalidates_with_unchanged_dut(self):
        for rel, old, new, what in (
            (TB, "CL vout 0 2p", "CL vout 0 5p", "CL"),
            (TB, "dc 10u", "dc 12u", "Ibias"),
            (MCFG, "AC_FSTOP, AC_PPD = 0.1, 1e9, 20", "AC_FSTOP, AC_PPD = 0.1, 1e9, 10", "AC"),
        ):
            with self.subTest(what):
                self.setUp(); self.stamped()
                self.edit(rel, old, new)
                with self.assertRaisesRegex(cr.ReportError,
                                            r"stale measurement configuration.*Experiments needing a rerun: [\w, -]*gain-gbw-pm"):
                    cr.build(self.root, self.m)
                self.tearDown()

    def test_stale_config_names_changed_inputs_and_archival_still_works(self):
        self.stamped()
        self.edit(TB, "CL vout 0 2p", "CL vout 0 5p")
        with self.assertRaisesRegex(cr.ReportError, r"changed bench"):
            cr.build(self.root, self.m)
        rep = cr.build(self.root, self.m, archival=True)
        self.assertEqual(rep["sources"]["gain-gbw-pm"]["measurement_config"]["status"], "stale")
        self.assertTrue(any("archival report only" in l for l in rep["limitations"]))

    def test_formatting_comments_and_paths_do_not_change_fingerprint(self):
        self.stamped()
        t = (self.root / TB).read_text()
        t2 = "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl   vout  0   2p   ; load")
        t2 = t2.replace("'design.ngspice'", "'/some/other/checkout/work/design.ngspice'")
        (self.root / TB).write_text(t2)
        rep = cr.build(self.root, self.m)
        self.assertEqual(rep["sources"]["gain-gbw-pm"]["measurement_config"]["status"], "current")

    def test_fingerprint_independent_of_record_id_and_checkout(self):
        self.stamped()
        a = cr.build(self.root, self.m)["sources"]["gain-gbw-pm"]["measurement_config"]["fingerprint"]
        with tempfile.TemporaryDirectory() as d:
            root2 = make_root(Path(d) / "elsewhere")
            fingerprint_record(root2, self.rec)
            b = cr.build(root2, self.m)["sources"]["gain-gbw-pm"]["measurement_config"]["fingerprint"]
        self.assertEqual(a, b)

    def test_tampered_inputs_block_rejected(self):
        self.stamped()
        self.edit(GAIN + self.rec + ".md", "cl vout 0 2p", "cl vout 0 3p")
        with self.assertRaisesRegex(cr.ReportError, r"retained measurement-fingerprint inputs hash"):
            cr.build(self.root, self.m)

    def test_fingerprint_line_without_inputs_rejected(self):
        self.stamped()
        p = self.root / GAIN / f"{self.rec}.md"
        p.write_text(re.sub(r"(?ms)^## Measurement fingerprint inputs\n.*?^```\n\n", "", p.read_text()))
        with self.assertRaisesRegex(cr.ReportError, r"retains no inputs block"):
            cr.build(self.root, self.m)

    def test_dut_gate_still_applies(self):
        self.stamped()
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        with self.assertRaisesRegex(cr.ReportError, r"stale DUT"):
            cr.build(self.root, self.m)


def stamp_record(root: Path, exp: str, rec_rel: str, figures: tuple | None = None, grid: str | None = None) -> None:
    """Fixture: stamp a copy of a record with the fingerprint header line and
    inputs block its driver would write for the CURRENT configuration in
    `root` (never touches the repo). `figures` selects the measured figures of
    a slew/swing/power record; `grid` overrides the offset grid the inputs name
    (default: "full" for an offset grid record, as its driver writes)."""
    import types
    h = cr._harness()
    mpath = root / cr.MEASUREMENT_CONFIG[exp]
    h.purge_config_modules()
    mod = types.ModuleType("_mcfg_fixture")
    mod.__file__ = str(mpath)
    exec(compile(mpath.read_text(), str(mpath), "exec"), mod.__dict__)
    h.purge_config_modules()
    texts = {k: (root / rel).read_text() for k, rel in mod.TESTBENCHES_REL.items()}
    sel = {"figures": {f: True for f in figures}} if figures else None
    p = root / rec_rel
    text = p.read_text()
    if grid is None and text.startswith(cr.OFFSET_GRID_TITLE):
        grid = "full"  # an offset grid record's retained inputs name its grid (issue #106)
    if grid is not None:
        sel = {"grid": grid}
    text = re.sub(r"(?m)^- \*\*Measurement fingerprint\*\*:.*\n", "", text)
    text = re.sub(r"(?ms)^## Measurement fingerprint inputs\n.*?^```\n(\n|\Z)", "", text)
    text, n = re.subn(r"(?m)^(- \*\*DUT\*\*:.*\n)", lambda m: m.group(1) + "\n".join(mod.fingerprint_lines(texts, sel)) + "\n", text, count=1)
    assert n == 1
    p.write_text(text.rstrip("\n") + "\n\n" + "\n".join(mod.inputs_section(texts, sel)))


EXP_BENCH = {
    "noise": "sim/noise/testbench/tb_noise.spice",
    "offset-mc": "sim/offset-mc/testbench/tb_offset_mc.spice",
    "cmrr": "sim/cmrr/testbench/tb_cmrr.spice",
    "cmrr-mc": "sim/cmrr-mc/testbench/tb_cmrr_mc.spice",
    "gain-gbw-pm-mc": "sim/gain-gbw-pm/testbench/tb_gain_gbw_pm.spice",
    "psrr": "sim/psrr/testbench/tb_psrr.spice",
    "input-common-mode": "sim/input-common-mode/testbench/tb_input_common_mode.spice",
}
#: (experiment, file, old, new, changed-input group named in the rejection)
STALE_CASES = [
    ("noise", EXP_BENCH["noise"], "CL vout 0 2p", "CL vout 0 3p", "bench"),
    ("noise", "sim/noise/measurement_config.py", "F_START, F_STOP, PPD = 0.1, 1e7, 20", "F_START, F_STOP, PPD = 0.1, 1e7, 10", "analysis"),
    ("noise", "sim/noise/measurement_config.py", '("100 Hz - 1 MHz", 100.0, 1e6),', '("100 Hz - 1 MHz", 100.0, 2e6),', "bands"),
    ("noise", "sim/noise/measurement_config.py", "ISOLATION_VALUES = (1e8, 1e10)", "ISOLATION_VALUES = (1e8, 1e11)", "controls"),
    ("offset-mc", EXP_BENCH["offset-mc"], ".param sw_stat_mismatch=1", ".param sw_stat_mismatch=0", "bench"),
    ("offset-mc", "sim/offset-mc/measurement_config.py", "MC_N = 300", "MC_N = 200", "monte_carlo"),
    ("offset-mc", "sim/offset-mc/measurement_config.py", "MC_SEED = 45", "MC_SEED = 46", "monte_carlo"),
    ("offset-mc", "sim/offset-mc/measurement_config.py", 'MC_VARY = "mismatch"', 'MC_VARY = "process"', "monte_carlo"),
    # the selected offset record is the full grid (issue #120): its VCM axis (VDD/2), not TEMP_C
    ("offset-mc", "sim/offset-mc/measurement_config.py", "round(v / 2, 6)", "round(v / 2 + 0.01, 6)", "corners"),
    ("cmrr", EXP_BENCH["cmrr"], "CL vout 0 2p", "CL vout 0 3p", "bench"),
    ("cmrr", "sim/cmrr/measurement_config.py", '"cm": {"acp": 1.0, "acn": 1.0},', '"cm": {"acp": 1.0, "acn": 0.5},', "excitation"),
    ("cmrr", "sim/cmrr/measurement_config.py", 'SERVO_NOMINAL = {"rsv": 1e9, "csv": 1e9}', 'SERVO_NOMINAL = {"rsv": 1e8, "csv": 1e9}', "excitation"),
    ("cmrr", "sim/gain-gbw-pm/measurement_config.py", "AC_FSTOP, AC_PPD = 0.1, 1e9, 20", "AC_FSTOP, AC_PPD = 0.1, 1e9, 10", "analysis"),
    # cmrr-mc (issue #197): bench, mismatch population, stimulus, analysis, figures, models
    ("cmrr-mc", EXP_BENCH["cmrr-mc"], "CL vout 0 2p", "CL vout 0 3p", "bench"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", "MC_N = 300", "MC_N = 200", "monte_carlo"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", "MC_SEED = 45", "MC_SEED = 46", "monte_carlo"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", 'MC_VARY = "mismatch"', 'MC_VARY = "process"', "monte_carlo"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", 'DM_PARAMS = {"acp": 0.5, "acn": -0.5,', 'DM_PARAMS = {"acp": 0.4, "acn": -0.5,', "excitation"),
    ("cmrr-mc", "sim/cmrr/measurement_config.py", 'SERVO_NOMINAL = {"rsv": 1e9, "csv": 1e9}', 'SERVO_NOMINAL = {"rsv": 1e8, "csv": 1e9}', "excitation"),
    ("cmrr-mc", "sim/gain-gbw-pm/measurement_config.py", "AC_FSTOP, AC_PPD = 0.1, 1e9, 20", "AC_FSTOP, AC_PPD = 0.1, 1e9, 10", "analysis"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", "FLOOR = 2.62e-10", "FLOOR = 2.0e-10", "figures"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", "CONTROL_IMB_N = 300", "CONTROL_IMB_N = 200", "controls"),
    ("cmrr-mc", "sim/cmrr-mc/measurement_config.py", "TEMP_C = 27.0", "TEMP_C = 30.0", "corners"),
    ("cmrr-mc", "sim/gain-gbw-pm/measurement_config.py", 'MODEL_LIB = "libs.tech/ngspice/sm141064.ngspice"',
     'MODEL_LIB = "libs.tech/ngspice/sm141064.other.ngspice"', "models"),
    # gain-gbw-pm-mc (issue #197): bench (the gain bench plus the switch), population, MC request, analysis, transport
    ("gain-gbw-pm-mc", EXP_BENCH["gain-gbw-pm-mc"], "CL vout 0 2p", "CL vout 0 3p", "bench"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm-mc/measurement_config.py", "MC_N = 300", "MC_N = 200", "monte_carlo"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm-mc/measurement_config.py", "MC_SEED = 45", "MC_SEED = 46", "monte_carlo"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm-mc/measurement_config.py", 'MC_VARY = "mismatch"', 'MC_VARY = "process"', "monte_carlo"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm-mc/measurement_config.py", "TEMPS_C = [27.0]", "TEMPS_C = [27.0, 125.0]", "corners"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm-mc/measurement_config.py", '"set numdgt=15",', '"set numdgt=12",', "analysis"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm/measurement_config.py", "AC_FSTOP, AC_PPD = 0.1, 1e9, 20", "AC_FSTOP, AC_PPD = 0.1, 1e9, 10", "analysis"),
    ("gain-gbw-pm-mc", "sim/gain-gbw-pm/measurement_config.py", 'PASSIVE_SECTIONS = ("res_typical", "mimcap_typical")',
     'PASSIVE_SECTIONS = ("res_typical", "mimcap_slow")', "corners"),
    ("psrr", EXP_BENCH["psrr"], "CL vout 0 2p", "CL vout 0 3p", "bench"),
    ("psrr", "sim/psrr/measurement_config.py", '"vss": {**QUIET, "acss": 1.0},', '"vss": {**QUIET, "acss": 2.0},', "excitation"),
    ("psrr", "sim/psrr/measurement_config.py", "FEEDTHROUGH_R = 100e3", "FEEDTHROUGH_R = 50e3", "controls"),
    ("psrr", "sim/cmrr/measurement_config.py", "ISOLATION_CSV = (1e7, 1e11)", "ISOLATION_CSV = (1e7, 1e12)", "controls"),
    # input-common-mode (issue #180): bench, scan/refinement policy, analysis and controls
    ("input-common-mode", "sim/input-common-mode/testbench/tb_input_common_mode.spice", "CL vout 0 2p", "CL vout 0 3p", "bench"),
    ("input-common-mode", "sim/input-common-mode/measurement_config.py", "SCAN_STEP_MV = 50", "SCAN_STEP_MV = 25", "scan"),
    ("input-common-mode", "sim/input-common-mode/measurement_config.py", "MAX_REFINE_ROUNDS = 3", "MAX_REFINE_ROUNDS = 4", "refinement"),
    ("input-common-mode", "sim/input-common-mode/measurement_config.py",
     "AC_FSTART, AC_FSTOP, AC_PPD = _GAIN.AC_FSTART, 10.0, _GAIN.AC_PPD",
     "AC_FSTART, AC_FSTOP, AC_PPD = _GAIN.AC_FSTART, 12.0, _GAIN.AC_PPD", "analysis"),
    ("input-common-mode", "sim/input-common-mode/measurement_config.py", "UNEQUAL_CM = _CMRR.UNEQUAL_CM",
     'UNEQUAL_CM = {"acp": 1.0, "acn": 0.98}', "controls"),
    ("input-common-mode", "sim/input-common-mode/measurement_config.py", "MODEL_LIB = _GAIN.MODEL_LIB",
     'MODEL_LIB = "libs.tech/ngspice/sm141064.other.ngspice"', "models"),
]
CLEAN_CASES = [
    # (experiment, replacement producing an equivalent bench)
    ("noise", lambda t: "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl   vout  0   2p ; load")),
    ("offset-mc", lambda t: "* extra comment\n\n" + t.replace("Ibias vdd ibias dc 10u", "ibias  vdd ibias   dc 10u $ bias")),
    ("cmrr-mc", lambda t: "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl  vout 0   2p ; load")),
    ("gain-gbw-pm-mc", lambda t: "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl  vout 0   2p ; load")),
    ("cmrr", lambda t: "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl  vout 0   2p ; load")),
    ("psrr", lambda t: "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl  vout 0   2p ; load")),
    ("input-common-mode", lambda t: "* extra comment\n\n" + t.replace("CL vout 0 2p", "cl  vout 0   2p ; load")),
]


class MigratedExperimentFreshness(ScratchRootTest):
    """Issue #89: noise, offset MC, CMRR, PSRR and slew/swing/power join the
    measurement-configuration gate."""

    SSP_REC = "sim/slew-swing-power/records/" + FULL_SSP_REC + ".md"
    SWING_REC = "sim/slew-swing-power/records/" + SWING_REC + ".md"

    def setUp(self):
        super().setUp()
        self.sel = json.loads(MANIFEST.read_text())["experiments"]
        self.m = manifest()

    def fresh(self):
        """A pristine scratch root (for subTest loops that mutate it)."""
        self.tearDown()
        self.setUp()

    def stamp(self, exp):
        stamp_record(self.root, exp, self.sel[exp])

    def test_all_selected_experiments_are_registered(self):
        # input-common-mode is registered since issue #180 and the mismatch MC campaigns (cmrr-mc
        # #124, gain-gbw-pm-mc #172) since issue #197; the selected records are the fingerprinted
        # f6eeac7 re-pin set (issue #240), so every one of them is instrumented and current.
        # step-response (issue #198) is registered for its SUPPLEMENTARY study; no experiment of
        # that name is selected under "experiments".
        self.assertEqual(sorted(cr.MEASUREMENT_CONFIG), sorted(["step-response"] + list(self.sel)))
        mc = cr.build(REPO, manifest())["sources"][cr.ICMR_EXP]["measurement_config"]
        self.assertEqual(mc["status"], "current")
        self.assertIn("fingerprint", mc)

    def test_committed_legacy_records_stay_unknown(self):
        # the selected (revised-design, re-pinned) records are all fingerprinted and current
        rep = cr.build(REPO, manifest())
        for e, src in rep["sources"].items():
            self.assertEqual(src["measurement_config"]["status"], "current", e)
            self.assertIn("fingerprint", src["measurement_config"], e)
        joined = " ".join(rep["limitations"])
        for e in rep["sources"]:
            self.assertNotIn(f"{e}: measurement-configuration freshness unknown", joined)
        self.assertEqual([l for l in rep["limitations"]
                          if "freshness unknown" in l and not l.startswith("supplementary ")], [])
        # the pre-retune records predate fingerprinting: disclosed as unknown, never back-filled
        old = cr.build(REPO, {"experiments": {**{e: p for e, p in LEGACY_RECS.items()},
                                              "slew-swing-power": f"{SSP}{LEGACY_FULL_SSP_REC}.md"}}, archival=True)
        for e, src in old["sources"].items():
            self.assertEqual(src["measurement_config"]["status"], "unknown", e)
            self.assertIn("predates measurement fingerprinting", src["measurement_config"]["detail"], e)
        ojoined = " ".join(old["limitations"])
        for e in ("noise", "cmrr", "psrr"):
            self.assertIn(f"{e}: measurement-configuration freshness unknown", ojoined)
        self.assertIn("slew-swing-power (", ojoined)

    def test_stamped_records_are_current_and_so_are_the_others(self):
        for exp in EXP_BENCH:
            with self.subTest(exp):
                self.fresh()
                self.stamp(exp)
                rep = cr.build(self.root, self.m)
                self.assertEqual(rep["sources"][exp]["measurement_config"]["status"], "current")
                for e, src in rep["sources"].items():
                    self.assertEqual(src["measurement_config"]["status"], "current", e)
                self.assertFalse(any(l.startswith(f"{exp}: measurement-configuration") for l in rep["limitations"]))

    def test_changed_input_with_unchanged_dut_is_rejected_naming_experiment_and_group(self):
        for exp, rel, old, new, group in STALE_CASES:
            with self.subTest(f"{exp}: {group}: {old[:30]}"):
                self.fresh()
                self.stamp(exp)
                self.edit(rel, old, new)
                with self.assertRaisesRegex(
                        cr.ReportError,
                        rf"stale measurement configuration.*{re.escape(exp)}: changed [^;]*{group}.*"
                        rf"Experiments needing a rerun: [\w, -]*{re.escape(exp)}"):
                    cr.build(self.root, self.m)

    def test_archival_discloses_stale_config(self):
        for exp, rel, old, new, group in STALE_CASES[::4]:
            with self.subTest(exp):
                self.fresh()
                self.stamp(exp)
                self.edit(rel, old, new)
                rep = cr.build(self.root, self.m, archival=True)
                self.assertEqual(rep["sources"][exp]["measurement_config"]["status"], "stale")
                self.assertTrue(any(l.startswith(f"{exp}: measurement configuration differs") and "archival report only" in l
                                    for l in rep["limitations"]))

    def test_formatting_comments_and_workspace_paths_do_not_change_fingerprint(self):
        for exp, f in CLEAN_CASES:
            with self.subTest(exp):
                self.fresh()
                self.stamp(exp)
                p = self.root / EXP_BENCH[exp]
                t = f(p.read_text()).replace("'design.ngspice'", "'/some/other/checkout/work/design.ngspice'")
                self.assertNotEqual(t, p.read_text())
                p.write_text(t)
                rep = cr.build(self.root, self.m)
                self.assertEqual(rep["sources"][exp]["measurement_config"]["status"], "current")

    def test_fingerprint_independent_of_record_id_and_checkout(self):
        for exp in EXP_BENCH:
            with self.subTest(exp):
                self.fresh()
                self.stamp(exp)
                a = cr.build(self.root, self.m)["sources"][exp]["measurement_config"]["fingerprint"]
                with tempfile.TemporaryDirectory() as d:
                    root2 = make_root(Path(d) / "elsewhere")
                    rel = self.sel[exp]
                    other = rel.replace(Path(rel).stem, "20991231-235959-0000000")
                    shutil.move(root2 / rel, root2 / other)
                    corners = root2 / "sim" / exp / "corners"  # retained evidence follows the record id
                    if (corners / Path(rel).stem).is_dir():
                        shutil.move(corners / Path(rel).stem, corners / "20991231-235959-0000000")
                    # issue #240: cited evidence whose bytes are a tracked copy the record declares
                    # byte-identical follows as well (a copy of the copy under the new record id)
                    for cited, (tracked, _) in cr.stored_twins((root2 / other).read_text(), exp)["exact"].items():
                        new_cited = root2 / cited.replace(Path(rel).stem, "20991231-235959-0000000")
                        new_cited.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(root2 / tracked, new_cited)
                    stamp_record(root2, exp, other)
                    m2 = manifest(**{exp.replace("-", "_"): other})
                    b = cr.build(root2, m2)["sources"][exp]["measurement_config"]["fingerprint"]
                self.assertEqual(a, b)

    def test_tampered_inputs_block_rejected(self):
        for exp in EXP_BENCH:
            with self.subTest(exp):
                self.fresh()
                self.stamp(exp)
                p = self.root / self.sel[exp]
                t = p.read_text()
                self.assertIn('"experiment":"' + exp + '"', t)
                p.write_text(t.replace('"fingerprint_version":1', '"fingerprint_version":1,"extra":0', 1))
                with self.assertRaisesRegex(cr.ReportError, r"retained measurement-fingerprint inputs hash"):
                    cr.build(self.root, self.m)

    def test_dut_gate_still_applies(self):
        self.stamp("noise")
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        with self.assertRaisesRegex(cr.ReportError, r"stale DUT"):
            cr.build(self.root, self.m)

    # ---- slew / swing / power: per-figure selection ----

    def ssp_key(self, rec):
        # one record judging all three figures is keyed by the experiment alone (no per-row split)
        return "slew-swing-power"

    def test_ssp_full_record_stale_names_the_changed_figure(self):
        for rel, old, new, fig in (
            ("sim/slew-swing-power/testbench/tb_slew.spice", "CL vout 0 2p", "CL vout 0 3p", "slew"),
            ("sim/slew-swing-power/testbench/tb_power.spice", "Ibias vdd ibias dc 10u", "Ibias vdd ibias dc 12u", "power"),
            ("sim/slew-swing-power/measurement_config.py", "SWING_VIN_STEP_V = 5e-3", "SWING_VIN_STEP_V = 1e-2", "swing"),
            ("sim/slew-swing-power/measurement_config.py", "SLEW_STEP_V = 1.0 ", "SLEW_STEP_V = 0.8 ", "slew"),
        ):
            with self.subTest(f"{fig}: {old[:25]}"):
                self.fresh()
                stamp_record(self.root, "slew-swing-power", self.SSP_REC, ("power", "slew", "swing"))
                self.edit(rel, old, new)
                with self.assertRaisesRegex(cr.ReportError, rf"slew-swing-power(?: \([^)]*\))?: changed [^;]*figures\.{fig}\."):
                    cr.build(self.root, self.m)

    def test_ssp_swing_only_record_is_not_invalidated_by_other_figures(self):
        stamp_record(self.root, "slew-swing-power", self.SWING_REC, ("swing",))
        self.edit("sim/slew-swing-power/testbench/tb_slew.spice", "CL vout 0 2p", "CL vout 0 3p")
        self.edit("sim/slew-swing-power/testbench/tb_power.spice", "Ibias vdd ibias dc 10u", "Ibias vdd ibias dc 12u")
        self.edit("sim/slew-swing-power/measurement_config.py", "SLEW_STEP_V = 1.0 ", "SLEW_STEP_V = 0.8 ")
        rep = cr.build(self.root, self.m)
        self.assertEqual(rep["sources"][self.ssp_key(self.SWING_REC)]["measurement_config"]["status"], "current")
        # ... while its own figure's bench still invalidates it
        self.edit("sim/slew-swing-power/testbench/tb_swing.spice", "Rf vout vinn 1Meg", "Rf vout vinn 2Meg")
        with self.assertRaisesRegex(cr.ReportError, r"changed [^;]*figures\.swing\.bench"):
            cr.build(self.root, self.m)

    def test_ssp_swing_only_record_retains_only_swing(self):
        stamp_record(self.root, "slew-swing-power", self.SWING_REC, ("swing",))
        fp = cr.parse_fingerprint((self.root / self.SWING_REC).read_text(), "swing")
        self.assertEqual(sorted(fp["inputs"]["figures"]), ["swing"])

    def test_ssp_formatting_does_not_change_fingerprint(self):
        stamp_record(self.root, "slew-swing-power", self.SSP_REC, ("power", "slew", "swing"))
        p = self.root / "sim/slew-swing-power/testbench/tb_slew.spice"
        p.write_text("* more\n\n" + p.read_text().replace("CL vout 0 2p", "cl  vout  0 2p ; x")
                     .replace("'design.ngspice'", "'/elsewhere/design.ngspice'"))
        rep = cr.build(self.root, self.m)
        self.assertEqual(rep["sources"][self.ssp_key(self.SSP_REC)]["measurement_config"]["status"], "current")

    def test_ssp_archival_discloses_stale(self):
        stamp_record(self.root, "slew-swing-power", self.SSP_REC, ("power", "slew", "swing"))
        self.edit("sim/slew-swing-power/testbench/tb_slew.spice", "CL vout 0 2p", "CL vout 0 3p")
        rep = cr.build(self.root, self.m, archival=True)
        self.assertEqual(rep["sources"][self.ssp_key(self.SSP_REC)]["measurement_config"]["status"], "stale")
        self.assertTrue(any("archival report only" in l and "figures.slew.bench" in l for l in rep["limitations"]))


class OffsetGridRecord(ScratchRootTest):
    """Issue #120: the committed full-PVT offset Monte Carlo record (issue #106) is selected,
    validated point by point and cross-checked against its retained samples; the nominal
    format stays supported; the row stays measured-no-bound (spec issue #62 owns the bound)."""

    WORST_ROW = "| typical | 27 | 3.30 | 300 | -0.619 | 4.946 | 14.839 | 15.458 | -11.254 | +12.615 | +0.12 | -0.59 |"
    OTHER_ROW = "| ff | 125 | 3.63 | 300 | +0.275 | 4.832 | 14.497 | 14.772 | -12.374 | +11.787 | -0.06 | -0.38 |"

    # ---- the committed row ----

    def test_committed_proposed_row_is_not_graded(self):
        rep = cr.build(REPO, cr.load_manifest(MANIFEST))
        r = rows_by_key(rep)["offset"]
        self.assertEqual(json.loads(MANIFEST.read_text())["experiments"]["offset-mc"], OFF_GRID_MD)
        self.assertEqual((r["status"], r["verdict"], r["points_pass"], r["bound_open"]),
                         ("proposed-not-graded", None, None, False))
        self.assertIsNone(r["worst"])
        self.assertIsNone(r["worst_corner"])
        self.assertIsNone(r["points_total"])
        self.assertTrue(r["spec_bound"].startswith("proposed, not ratified: "), r["spec_bound"])
        self.assertIn("[DR-12]", r["spec_bound"])
        self.assertIn("0.5319 mV", r["spec_bound"])
        self.assertIn("[DR-12]", r["spec_status"])
        cov = r["coverage"]
        self.assertEqual((cov["points"], cov["mc_samples_per_point"], cov["temps_c"], cov["vdd_v"], cov["corners"]),
                         (45, 300, [-40, 27, 125], ["2.97", "3.30", "3.63"], ["typical", "ff", "ss", "fs", "sf"]))
        self.assertIn("N=300 mismatch samples per point", cr.coverage_text(cov))
        self.assertTrue(r["figures"])
        self.assertTrue(all("information only" in f["label"] for f in r["figures"]))
        fig = {f["label"]: f for f in r["figures"]}
        ws = fig["worst sigma over the grid (information only, not graded)"]
        self.assertEqual((ws["value"], ws["corner"]), ("4.946 mV (3 sigma 14.839 mV)", "typical / 27 C / 3.30 V"))
        self.assertTrue(any("15.458 mV" in f["value"] for f in r["figures"]), r["figures"])
        self.assertTrue(any(l.startswith("bound proposed by a decision record and not ratified")
                            for l in r["limitations"]))
        self.assertTrue(any("DR-0012 is proposed, not ratified" in l for l in r["limitations"]))
        src = rep["sources"]["offset-mc"]
        self.assertEqual((src["record_id"], src["measurement_config"]["status"]), (OFF_GRID_REC, "current"))
        self.assertEqual(r["source"]["sha256"], hashlib.sha256((REPO / OFF_GRID_MD).read_bytes()).hexdigest())
        self.assertIn("offset_drift", rep)
        md = cr.render_md(rep)
        line = next(l for l in md.splitlines() if l.startswith("| Input-referred offset |"))
        self.assertEqual(len(cr.split_cells(line.replace("\\|", "/"))), 8, line)
        cells = [c.strip() for c in line.strip("|").split("|")]
        self.assertTrue(cells[1].startswith("proposed, not ratified: "), line)
        self.assertEqual(cells[2:7], ["proposed-not-graded", "none", "-", "-", "-"], line)
        self.assertNotIn("14.839", line)
        self.assertNotRegex(line, r"\*\*(PASS|FAIL)\*\*")
        self.assertIn("4 proposed, not ratified (not graded)", md)

    def test_untagged_row_is_measured_no_bound(self):
        self.open_offset_row()
        rep = self.build()
        r = rows_by_key(rep)["offset"]
        self.assertEqual((r["status"], r["verdict"], r["points_pass"], r["bound_open"]),
                         ("measured-no-bound", None, None, True))
        self.assertEqual(r["spec_bound"], "open")
        self.assertEqual(r["points_total"], 45)
        self.assertEqual(r["worst_corner"], "typical / 27 C / 3.30 V")
        self.assertTrue(r["worst"].startswith("|mean| + 3 sigma 15.458 mV"), r["worst"])
        fig = {f["label"]: f for f in r["figures"]}
        self.assertEqual(fig["worst sigma over the grid"]["value"], "4.946 mV (3 sigma 14.839 mV)")
        self.assertEqual(fig["sigma range over the 45 points, N=300 each"]["value"], "4.286 .. 4.946 mV")
        self.assertEqual(sum(1 for l in fig if l.startswith("worst |mean| + 3 sigma at ")), 9)
        self.assertIn("13500 samples at 45 points agree", fig["per-point statistics re-derived from the retained samples"]["value"])
        md = cr.render_md(rep)
        line = next(l for l in md.splitlines() if l.startswith("| Input-referred offset |"))
        self.assertIn("\\|mean\\| + 3 sigma 15.458 mV", line)
        self.assertNotRegex(line, r"\*\*(PASS|FAIL)\*\*")

    def test_statistics_match_the_driver(self):
        # the report re-implements the driver's stats_of (no import of a simulation driver); pin them together
        sys.path.insert(0, str(REPO / "sim" / "offset-mc"))
        try:
            import run_offset_mc as drv
        finally:
            sys.path.pop(0)
        import csv
        by: dict = {}
        with (REPO / OFF_GRID_TWIN).open(newline="") as fh:  # the tracked copy the selected record declares
            for row in csv.DictReader(fh):
                by.setdefault((row["corner"], row["temperature_c"], row["vdd_v"]), []).append(float(row["offset_v"]))
        for k in list(by)[:5] + list(by)[-2:]:
            a, b = cr.offset_stats(by[k]), drv.stats_of(by[k])
            for mine, theirs in (("mean", b.mean * 1e3), ("sigma", b.sigma * 1e3), ("abs3", b.worst_extreme * 1e3),
                                 ("min", b.vmin * 1e3), ("max", b.vmax * 1e3), ("skew", b.skew), ("ex_kurt", b.ex_kurt)):
                self.assertAlmostEqual(a[mine], theirs, places=9, msg=f"{k} {mine}")

    def test_nominal_format_still_supported(self):
        # (the committed nominal record measures the pre-retune DUT, whose offset RZ/CC do not change:
        # retarget its DUT prefix in the scratch copy so it can be selected beside the current records)
        self.edit(OFF_NOM_MD, "81fbd914f8254a49", "33b58dac62c747de")
        r = rows_by_key(self.build(manifest(offset_mc=OFF_NOM_MD)))["offset"]
        self.assertEqual((r["status"], r["verdict"], r["worst"], r["points_total"]),
                         ("proposed-not-graded", None, None, None))
        self.assertTrue(all("information only" in f["label"] for f in r["figures"]))
        self.open_offset_row()
        rep = self.build(manifest(offset_mc=OFF_NOM_MD))
        r = rows_by_key(rep)["offset"]
        self.assertEqual((r["status"], r["verdict"], r["points_total"]), ("measured-no-bound", None, 5))
        self.assertEqual(r["worst"], "sigma 5.006 mV (3 sigma 15.017 mV)")
        self.assertEqual(r["worst_corner"], "sf (corner only; 27 C / 3.30 V)")
        self.assertIn({"label": "worst |mean| + 3 sigma", "value": "15.635 mV", "corner": "sf"}, r["figures"])
        self.assertEqual(r["coverage"]["mc_samples_per_corner"], 300)
        self.assertEqual(rep["sources"]["offset-mc"]["measurement_config"]["status"], "unknown")

    def test_untagged_numeric_bound_is_never_left_ungraded(self):
        # dropping only the tag leaves a numeric bound: neither record format may report it as open
        self.edit("spec/target-spec.md", "[DR-12] — proposed, not ratified** (the", "[DR-12]** (the")
        rx = r"Input-referred offset: the spec row states a numeric bound .* no grader for the input-referred offset"
        self.rejects(rx)
        self.edit(OFF_NOM_MD, "81fbd914f8254a49", "33b58dac62c747de")
        self.rejects(rx, manifest(offset_mc=OFF_NOM_MD))

    def test_tbd_in_prose_does_not_open_a_numeric_bound(self):
        self.edit("spec/target-spec.md", "[DR-12] — proposed, not ratified** (the",
                  "[DR-12]** — replaces the former [TBD] target (the")
        rx = r"Input-referred offset: the spec row states a numeric bound .* no grader for the input-referred offset"
        self.rejects(rx)
        self.edit(OFF_NOM_MD, "81fbd914f8254a49", "33b58dac62c747de")
        self.rejects(rx, manifest(offset_mc=OFF_NOM_MD))

    def test_proposed_tag_is_never_ignored_for_a_row_with_a_record(self):
        self.edit("spec/target-spec.md", "| Input-referred noise | **[TBD]**",
                  "| Input-referred noise | **[TBD] — proposed, not ratified**")
        self.rejects(r"Input-referred noise: the spec row is tagged 'proposed, not ratified', but this report "
                     r"would place a measured value beside it")

    def test_unknown_offset_format_rejected(self):
        self.edit(OFF_GRID_MD, "# Offset Monte Carlo PVT grid record", "# Offset Monte Carlo sweep")
        self.rejects(r"unknown offset record format")

    # ---- point set and sample count ----

    def test_missing_point_rejected(self):
        self.edit(OFF_GRID_MD, self.OTHER_ROW + "\n", "")
        self.rejects(r"per-point table is missing 1 of 45 grid points \(first: ff / 125 C / 3.63 V\)")

    def test_duplicate_point_rejected(self):
        self.edit(OFF_GRID_MD, self.OTHER_ROW + "\n", self.OTHER_ROW + "\n" + self.OTHER_ROW + "\n")
        self.rejects(r"duplicate grid point ff / 125 C / 3.63 V")

    def test_unexpected_point_rejected(self):
        self.edit(OFF_GRID_MD, self.OTHER_ROW, self.OTHER_ROW.replace("| ff | 125 | 3.63 |", "| ff | 85 | 3.63 |"))
        self.rejects(r"unexpected grid point ff / 85 C / 3.63 V")

    def test_insufficient_samples_in_table_rejected(self):
        self.edit(OFF_GRID_MD, self.OTHER_ROW, self.OTHER_ROW.replace("| 300 |", "| 299 |"))
        self.rejects(r"insufficient samples at ff / 125 C / 3.63 V: N=299")

    def test_insufficient_samples_in_retained_evidence_rejected(self):
        p = self.root / OFF_GRID_TWIN
        lines = p.read_text().splitlines(keepends=True)
        drop = next(i for i, l in enumerate(lines) if l.startswith("sf,125.0,3.63,"))
        p.write_text("".join(lines[:drop] + lines[drop + 1:]))
        self.rehash(OFF_GRID_MD, OFF_GRID_CSV, OFF_GRID_TWIN)
        self.rejects(r"insufficient samples in .*offset_samples\.csv at sf / 125 C / 3\.63 V: 299")

    def test_request_below_the_ratified_sample_count_rejected(self):
        # a grid measured at N=200 (fingerprint-consistent) still fails the N >= 300 basis
        self.edit(f"{OFF}/measurement_config.py", "MC_N = 300", "MC_N = 200")
        stamp_record(self.root, "offset-mc", OFF_GRID_MD)
        self.rejects(r"insufficient samples: .*N=200 per point.*N >= 300")

    def test_duplicate_sample_index_rejected(self):
        p = self.root / OFF_GRID_TWIN
        lines = p.read_text().splitlines(keepends=True)
        i = next(i for i, l in enumerate(lines) if l.startswith("ss,27.0,2.97,1.485,7,"))
        lines[i + 1] = re.sub(r"^(ss,27\.0,2\.97,1\.485,)8,", r"\g<1>7,", lines[i + 1])
        p.write_text("".join(lines))
        self.rehash(OFF_GRID_MD, OFF_GRID_CSV, OFF_GRID_TWIN)
        self.rejects(r"duplicate sample index 7 at ss / 27 C / 2\.97 V")

    def test_missing_retained_evidence_rejected(self):
        # the cited path holds no bytes (issue #271): the record declares the tracked copy it is
        # byte-identical to, and the loss of that copy is named
        (self.root / OFF_GRID_TWIN).unlink()
        self.rejects(r"retained per-sample evidence is missing: sim/offset-mc/corners/20261102-180605-ce516ce/"
                     r"offset_samples\.csv \(declared byte-identical to the tracked sim/offset-mc/corners/"
                     r"20261010-185141-e4be1ac/offset_samples\.csv, which is not in the checkout\)")
        # with the declaration gone too, nothing pins or holds the samples
        self.edit(OFF_GRID_MD,
                  "| `sim/offset-mc/corners/20261102-180605-ce516ce/offset_samples.csv` | "
                  "`sim/offset-mc/corners/20261010-185141-e4be1ac/offset_samples.csv` | 1019240 | ", "| x | y | 0 | ")
        self.rejects(r"retained per-sample evidence is missing: sim/offset-mc/corners/20261102-180605-ce516ce/"
                     r"offset_samples\.csv \(not in the checkout, no tracked byte-identical copy declared, and no "
                     r"entry in manifests/artifacts/\)")

    # ---- summaries vs each other and vs the samples ----

    def test_internally_inconsistent_summary_rejected(self):
        self.edit(OFF_GRID_MD, self.WORST_ROW, self.WORST_ROW.replace("| 4.946 |", "| 4.996 |"))
        self.rejects(r"inconsistent summary at typical / 27 C / 3\.30 V")

    def test_summary_disagreeing_with_samples_rejected(self):
        # self-consistent columns, but the skew disagrees with the committed samples
        self.edit(OFF_GRID_MD, self.OTHER_ROW, self.OTHER_ROW.replace("| -0.06 |", "| +0.06 |"))
        self.rejects(r"inconsistent summary at ff / 125 C / 3\.63 V: the record's skew .*retained evidence")

    def test_tampered_sample_rejected(self):
        p = self.root / OFF_GRID_TWIN
        lines = p.read_text().splitlines(keepends=True)
        i = next(i for i, l in enumerate(lines) if l.startswith("fs,-40.0,3.3,1.65,0,"))
        cells = lines[i].rstrip("\n").split(",")
        cells[-1] = repr(float(cells[-1]) + 0.002)
        lines[i] = ",".join(cells) + "\n"
        p.write_text("".join(lines))
        self.rehash(OFF_GRID_MD, OFF_GRID_CSV, OFF_GRID_TWIN)
        self.rejects(r"inconsistent summary at fs / -40 C / 3\.30 V: .*retained evidence")

    def test_twin_copy_not_matching_its_declared_hash_rejected(self):
        # issue #240: the tracked copy alone changed (the record still declares the original
        # sha256): refused before any statistics are re-derived
        p = self.root / OFF_GRID_TWIN
        p.write_text(p.read_text() + "\n")
        self.rejects(r"sim/offset-mc/corners/20261010-185141-e4be1ac/offset_samples\.csv is declared "
                     r"byte-identical to sim/offset-mc/corners/20261102-180605-ce516ce/offset_samples\.csv "
                     r"\(sha256 67932852d4984cf5\) but hashes to")

    def test_wrong_vcm_in_samples_rejected(self):
        self.edit(OFF_GRID_TWIN, "typical,-40.0,2.97,1.485,0,", "typical,-40.0,2.97,1.65,0,")
        self.rehash(OFF_GRID_MD, OFF_GRID_CSV, OFF_GRID_TWIN)
        self.rejects(r"invalid sample 0 at typical / -40 C / 2\.97 V .*not the commanded 1\.485 V")

    def test_headline_worst_disagreeing_rejected(self):
        self.edit(OFF_GRID_MD, "**15.458 mV** at `typical / 27 C / 3.30 V`", "**15.458 mV** at `sf / 27 C / 3.30 V`")
        self.rejects(r"headline worst \|mean\| \+ 3 sigma")
        self.tearDown(); self.setUp()
        self.edit(OFF_GRID_MD, "**Worst sigma over the grid**: 4.946 mV", "**Worst sigma over the grid**: 4.938 mV")
        self.rejects(r"headline worst sigma")

    def test_temperature_supply_table_disagreeing_rejected(self):
        self.edit(OFF_GRID_MD, "| 27 C | 14.843 (fs) | 15.458 (typical) |", "| 27 C | 14.843 (fs) | 15.458 (ff) |")
        self.rejects(r"temperature x supply table at 27 C / 3\.30 V")

    def test_validation_problems_rejected(self):
        self.edit(OFF_GRID_MD, "Result: all 13500 samples valid;", "**Problems:**\n- something;")
        self.rejects(r"extraction validation does not state all 13500 samples valid")

    # ---- freshness ----

    def test_grid_record_without_fingerprint_rejected(self):
        p = self.root / OFF_GRID_MD
        p.write_text(re.sub(r"(?m)^- \*\*Measurement fingerprint\*\*:.*\n", "", p.read_text()))
        self.rejects(r"carries no measurement fingerprint")

    def test_nominal_inputs_on_a_grid_record_rejected(self):
        # hash-consistent nominal inputs on a grid record: the population would be mislabelled
        stamp_record(self.root, "offset-mc", OFF_GRID_MD, grid="nominal")
        self.rejects(r"do not describe a full offset grid")

    def test_stale_grid_configuration_rejected_and_archival_discloses(self):
        self.edit(f"{OFF}/measurement_config.py", "round(v / 2, 6)", "round(v / 2 + 0.01, 6)")
        self.rejects(r"stale measurement configuration.*offset-mc: changed corners\.vcm_v.*needing a rerun: offset-mc")
        rep = cr.build(self.root, manifest(), archival=True)
        self.assertEqual(rep["sources"]["offset-mc"]["measurement_config"]["status"], "stale")

    def test_stale_dut_names_offset(self):
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        self.rejects(r"stale DUT.*Experiments needing a rerun: .*offset-mc")

    def test_mixed_dut_rejected(self):
        self.edit(OFF_GRID_MD, "33b58dac62c747de", "0123456789abcdef")
        self.rejects(r"different DUT versions")


class OffsetDriftView(unittest.TestCase):
    """Issue #184: the derived offset temperature drift / systematic-vs-statistical split. Synthetic
    samples with a known drift and noise are checked against independently computed expected values;
    the committed view is checked for provenance, byte-reproducibility and freshness."""

    TEMPS = (-40.0, 27.0, 125.0)  # unevenly spaced, as the committed grid
    N = 100

    @staticmethod
    def samples(mean_v: float, sigma_v: float, n: int = 100) -> list:
        # n/2 pairs at mean +/- sigma: sample sigma is exactly sigma * sqrt(n / (n - 1))
        return [mean_v + sigma_v * z for z in ([-1.0, 1.0] * (n // 2))]

    def make_ex(self, groups: dict, n: int = 100) -> dict:
        """groups: {(process, vdd): {T: (mean_V, sigma_V)}} -> the extractor dict the view reads."""
        order, stats = [], {}
        for (proc, vdd), pts in groups.items():
            for t, (m, s) in pts.items():
                k = cr._okey(proc, t, vdd)
                order.append(k)
                stats[k] = cr.offset_stats(self.samples(m, s, n))
        return {"grid": True, "order": order, "stats": stats, "n_per_point": n,
                "retained": {"path": "x.csv", "sha256": "0" * 64}}

    REC = {"path": "r.md", "sha256": "1" * 64}

    def lin(self, drift_uv_per_c: float, sigma_v: float, mean27_uv: float = 50.0) -> dict:
        return {t: ((mean27_uv + drift_uv_per_c * (t - 27.0)) * 1e-6, sigma_v) for t in self.TEMPS}

    def view(self, groups: dict, n: int = 100) -> dict:
        return cr.offset_drift_view(self.make_ex(groups, n), self.REC)

    def test_known_drifts_units_and_uncertainties(self):
        import math
        sig_v = 1e-3
        v = self.view({("typical", "3.30"): self.lin(+2.0, sig_v), ("ff", "3.30"): self.lin(-1.5, sig_v),
                       ("ss", "3.30"): self.lin(0.0, sig_v)})
        sig_uv = sig_v * 1e6 * math.sqrt(self.N / (self.N - 1))  # exact sample sigma of the +/- pairs
        se = sig_uv / math.sqrt(self.N)
        sxx = (-40 - 37 - 1 / 3) ** 2 + (27 - 37 - 1 / 3) ** 2 + (125 - 37 - 1 / 3) ** 2
        self.assertEqual(v["temps_c"], [-40.0, 27.0, 125.0])
        for g, d in zip(v["groups"], (2.0, -1.5, 0.0)):
            e2e, fit = g["drift_end_to_end"], g["drift_fit"]
            self.assertAlmostEqual(e2e["uv_per_c"], d, places=5)
            self.assertAlmostEqual(fit["uv_per_c"], d, places=5)
            self.assertAlmostEqual(e2e["se_uv_per_c"], se * math.sqrt(2) / 165.0, places=5)
            self.assertAlmostEqual(fit["se_uv_per_c"], se / math.sqrt(sxx), places=5)
            self.assertEqual([s_["from_c"] for s_ in g["segments"]], [-40.0, 27.0])
            for s_ in g["segments"]:
                self.assertAlmostEqual(s_["uv_per_c"], d, places=5)
            for p in g["points"]:
                self.assertAlmostEqual(p["sigma_uv"], sig_uv, places=4)
                self.assertAlmostEqual(p["se_mean_uv"], se, places=4)
                self.assertAlmostEqual(p["abs_mean_uv"], abs(50.0 + d * (p["temp_c"] - 27.0)), places=4)
                self.assertAlmostEqual(p["three_sigma_uv"], 3 * sig_uv, places=3)
                self.assertAlmostEqual(p["abs3_uv"], p["abs_mean_uv"] + p["three_sigma_uv"], places=3)
                self.assertAlmostEqual(p["systematic_fraction"], p["abs_mean_uv"] / p["abs3_uv"], places=5)
        # the worst |mean| + 3 sigma point of the +2 uV/C group is its hottest (largest |mean|)
        self.assertEqual(v["groups"][0]["worst_point"]["temp_c"], 125.0)
        self.assertEqual(v["groups"][1]["worst_point"]["temp_c"], -40.0)
        self.assertEqual((v["worst_overall"]["process"], v["worst_overall"]["temp_c"]), ("typical", 125.0))

    def test_unequal_segments_are_two_segment_not_extrapolated(self):
        # kinked mean: flat to 27 C, then +10 uV/C: segments differ, no value outside the grid is produced
        pts = {-40.0: (0.0, 1e-3), 27.0: (0.0, 1e-3), 125.0: (980e-6, 1e-3)}
        g = self.view({("typical", "3.30"): pts})["groups"][0]
        self.assertAlmostEqual(g["segments"][0]["uv_per_c"], 0.0, places=6)
        self.assertAlmostEqual(g["segments"][1]["uv_per_c"], 10.0, places=5)
        self.assertAlmostEqual(g["drift_end_to_end"]["uv_per_c"], 980 / 165, places=5)
        self.assertNotAlmostEqual(g["drift_fit"]["uv_per_c"], g["drift_end_to_end"]["uv_per_c"], places=2)
        self.assertTrue(any("two-segment" in l and "extrapolated" in l for l in self.view({("a", "3.30"): pts})["limitations"]))

    def test_resolution_threshold(self):
        quiet = self.view({("typical", "3.30"): self.lin(5.0, 0.2e-3)})["groups"][0]
        noisy = self.view({("typical", "3.30"): self.lin(5.0, 20e-3)})["groups"][0]
        for key in ("drift_end_to_end", "drift_fit"):
            self.assertTrue(quiet[key]["resolved"], key)
            self.assertFalse(noisy[key]["resolved"], key)
            self.assertAlmostEqual(quiet[key]["uv_per_c"], noisy[key]["uv_per_c"], places=5)
        # the documented threshold: |drift| just above / below K standard errors
        se = noisy["drift_end_to_end"]["se_uv_per_c"]
        k = cr.DRIFT_RESOLVE_K
        self.assertEqual(cr._drift_entry(k * se * 1.01, se)["resolved"], True)
        self.assertEqual(cr._drift_entry(k * se * 0.99, se)["resolved"], False)
        self.assertEqual(cr._drift_entry(-k * se * 1.01, se)["resolved"], True)

    def test_row_order_invariance_and_group_isolation(self):
        g1, g2 = self.lin(2.0, 1e-3), self.lin(-3.0, 2e-3, mean27_uv=-20.0)
        a = self.view({("typical", "3.30"): g1, ("ff", "3.63"): g2})
        rev = {("ff", "3.63"): dict(reversed(list(g2.items()))), ("typical", "3.30"): dict(reversed(list(g1.items())))}
        ex = self.make_ex(rev)
        ex["order"] = list(reversed(ex["order"]))
        ex["stats"] = dict(reversed(list(ex["stats"].items())))
        b = cr.offset_drift_view(ex, self.REC)
        key = lambda g: (g["process"], g["vdd_v"])
        self.assertEqual({key(g): g for g in a["groups"]}, {key(g): g for g in b["groups"]})
        self.assertEqual(a["worst_overall"], b["worst_overall"])
        # changing one corner/supply leaves the others untouched
        c = self.view({("typical", "3.30"): g1, ("ff", "3.63"): self.lin(9.0, 2e-3)})
        self.assertEqual(a["groups"][0], c["groups"][0])
        self.assertNotEqual(a["groups"][1], c["groups"][1])

    def test_sigma_versus_temperature(self):
        pts = {-40.0: (0.0, 1e-3), 27.0: (0.0, 2e-3), 125.0: (0.0, 4e-3)}
        g = self.view({("typical", "3.30"): pts})["groups"][0]
        self.assertAlmostEqual(g["sigma_vs_t"]["max_over_min"], 4.0, places=5)
        self.assertEqual(g["worst_point"]["temp_c"], 125.0)
        self.assertAlmostEqual(g["worst_point"]["systematic_fraction"], 0.0, places=9)

    def test_defined_handling_of_degenerate_data(self):
        # zero spread and zero mean: no NaN / Infinity anywhere, share undefined (None), drift exactly zero, unresolved
        v = self.view({("typical", "3.30"): {t: (0.0, 0.0) for t in self.TEMPS}})
        json.dumps(v, allow_nan=False)
        g = v["groups"][0]
        self.assertIsNone(g["worst_point"]["systematic_fraction"])
        self.assertIsNone(g["sigma_vs_t"]["max_over_min"])
        self.assertEqual((g["drift_fit"]["uv_per_c"], g["drift_fit"]["resolved"]), (0.0, False))
        # zero spread but a real drift: zero standard error, resolved, still finite
        v = self.view({("typical", "3.30"): self.lin(1.0, 0.0)})
        json.dumps(v, allow_nan=False)
        self.assertTrue(v["groups"][0]["drift_end_to_end"]["resolved"])
        # one temperature only: no drift, defined
        g = self.view({("typical", "3.30"): {27.0: (1e-4, 1e-3)}})["groups"][0]
        self.assertEqual((g["drift_end_to_end"], g["drift_fit"], g["segments"]), (None, None, []))
        # nominal-only selection: unavailable, with a reason
        self.assertFalse(cr.offset_drift_view({"grid": False}, self.REC)["available"])
        # non-finite and too-few samples are refused, never rendered
        with self.assertRaises(cr.ReportError):
            cr._fin(float("nan"))
        with self.assertRaises(ValueError):
            cr.offset_stats([float("nan"), 0.0])
        with self.assertRaises(ValueError):
            cr.offset_stats([0.0])

    # ---- the committed view ----

    def committed(self):
        return cr.build(REPO, cr.load_manifest(MANIFEST))

    def test_committed_view_provenance_and_consistency(self):
        rep = self.committed()
        od = rep["offset_drift"]
        self.assertTrue(od["available"])
        self.assertEqual((od["n_per_point"], od["temps_c"], len(od["groups"])), (300, [-40.0, 27.0, 125.0], 15))
        self.assertEqual(od["input_sha256"], hashlib.sha256((REPO / OFF_GRID_TWIN).read_bytes()).hexdigest())
        self.assertEqual(od["record_sha256"], hashlib.sha256((REPO / OFF_GRID_MD).read_bytes()).hexdigest())
        self.assertEqual(od["seed_independence"], "independent")
        # agrees with the row's own worst point (15.458 mV at typical / 27 C / 3.30 V)
        w = od["worst_overall"]
        self.assertEqual((w["process"], w["temp_c"], w["vdd_v"]), ("typical", 27.0, "3.30"))
        self.assertEqual(w["abs3_uv"], 15458.0)
        self.assertEqual(w["three_sigma_uv"], 14839.0)
        self.assertAlmostEqual(w["abs_mean_uv"] + w["three_sigma_uv"], w["abs3_uv"], places=3)
        # Compare all 45 points to the independently rounded columns of the record.
        ex = em.extract_offset_grid((REPO / OFF_GRID_MD).read_text(), OFF_GRID_MD)
        seen = set()
        for group in od["groups"]:
            for point in group["points"]:
                k = cr._okey(group["process"], point["temp_c"], group["vdd_v"])
                seen.add(k)
                self.assertEqual(point["three_sigma_uv"], round(ex["stats"][k]["three_sigma"] * 1e3, 6), k)
                self.assertEqual(point["abs3_uv"], round(ex["stats"][k]["abs3"] * 1e3, 6), k)
            self.assertEqual(group["worst_point"]["abs3_uv"], max(p["abs3_uv"] for p in group["points"]))
        self.assertEqual(seen, set(ex["order"]))
        # no verdict anywhere; the ratified-row summary is untouched
        self.assertNotIn("\"verdict\"", json.dumps(od))
        self.assertEqual(rows_by_key(rep)["offset"]["verdict"], None)
        md = cr.render_md(rep)
        self.assertIn("## Offset temperature drift and systematic-vs-statistical split (derived; not graded)", md)
        self.assertIn("| typical | 3.30 | 27 | 619.0 | 14839.0 | 15458.0 | 4.0 % |", md)
        ev = json.loads(cr.render_evidence(cr.render_json(rep)))
        self.assertEqual(ev["report_derived"]["offset_temperature_drift"]["input_sha256"], od["input_sha256"])
        self.assertFalse(ev["report_derived"]["offset_temperature_drift"]["graded"])

    def test_editing_committed_drift_output_fails_check(self):
        out = REPO / cr.OUT_DIR_REL
        with tempfile.TemporaryDirectory() as d:
            for f in out.glob("characterization-report*"):
                shutil.copy(f, d)
            self.assertEqual(cr.main(["--check", "--out-dir", d]), 0)
            j = Path(d) / "characterization-report.json"
            rep = json.loads(j.read_text())
            rep["offset_drift"]["groups"][0]["drift_fit"]["uv_per_c"] += 0.5
            j.write_text(cr.render_json(rep))
            self.assertEqual(cr.main(["--check", "--out-dir", d]), 1)

    def test_mutated_samples_are_rejected_or_rehashed(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_root(Path(d))
            base = cr.build(root, manifest())["offset_drift"]

            def rehash():
                # the record declares the sha256 of the tracked copy its samples are (issue #240):
                # keep that declaration truthful after each mutation, so the re-derivation checks
                # are what refuses the record, not the declared-hash comparison
                p = root / OFF_GRID_MD
                t = p.read_text()
                ((_, declared),) = cr.stored_twins(t, "offset-mc")["exact"].values()
                p.write_text(t.replace(declared, hashlib.sha256((root / OFF_GRID_TWIN).read_bytes()).hexdigest(), 1))

            # a tampered sample no longer agrees with the record's summary: refused, not silently re-derived
            p = root / OFF_GRID_TWIN
            lines = p.read_text().splitlines(keepends=True)
            i = next(i for i, l in enumerate(lines) if l.startswith("fs,-40.0,3.3,1.65,0,"))
            c = lines[i].rstrip("\n").split(",")
            c[-1] = repr(float(c[-1]) + 0.002)
            lines[i] = ",".join(c) + "\n"
            p.write_text("".join(lines))
            rehash()
            with self.assertRaisesRegex(cr.ReportError, r"inconsistent summary"):
                cr.build(root, manifest())
            # non-finite sample
            lines[i] = ",".join(c[:-1] + ["nan"]) + "\n"
            p.write_text("".join(lines))
            rehash()
            with self.assertRaisesRegex(cr.ReportError, r"invalid sample 0"):
                cr.build(root, manifest())
            # Changes confined to seed columns leave the table-based drift figures unchanged.
            p.write_text((REPO / OFF_GRID_TWIN).read_text())
            t = p.read_text().splitlines(keepends=True)
            a = next(i for i, l in enumerate(t) if l.startswith("typical,-40.0,2.97,1.485,0,"))
            b = next(i for i, l in enumerate(t) if l.startswith("typical,27.0,2.97,1.485,0,"))
            cb = t[b].split(",")
            cb[6] = t[a].split(",")[6]
            t[b] = ",".join(cb)
            p.write_text("".join(t))
            rehash()
            od = cr.build(root, manifest())["offset_drift"]
            self.assertEqual(base["seed_independence"], "independent")
            self.assertEqual(od["seed_independence"], "shared")
            self.assertIn("paired", " ".join(od["limitations"]))
            self.assertEqual(od["groups"], base["groups"])
            self.assertNotEqual(od["input_sha256"], base["input_sha256"])

    def test_seed_independence_compares_temperatures_across_sample_indices(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_root(Path(d))
            selection = manifest()
            sample_path = root / OFF_GRID_TWIN
            record_path = root / OFF_GRID_MD
            record = record_path.read_text()
            ((_, declared),) = cr.stored_twins(record, "offset-mc")["exact"].values()
            baseline = cr.build(root, selection)["offset_drift"]
            self.assertEqual(baseline["seed_independence"], "independent")
            lines = sample_path.read_text().splitlines(keepends=True)
            source = next(line for line in lines if line.startswith("typical,-40.0,2.97,1.485,7,"))
            seed = source.split(",")[6]

            for prefix, replacement, expected in (
                ("typical,27.0,2.97,1.485,8,", seed, "shared"),
                ("typical,125.0,2.97,1.485,8,", "0" + seed, "shared"),
                ("typical,27.0,3.3,1.65,8,", seed, "independent"),
                ("ff,27.0,2.97,1.485,8,", seed, "independent"),
                ("typical,-40.0,2.97,1.485,8,", seed, "unknown"),
                ("typical,27.0,2.97,1.485,8,", "", "unknown"),
                ("typical,27.0,2.97,1.485,8,", "invalid", "unknown"),
            ):
                with self.subTest(target=prefix, replacement=replacement):
                    changed = lines.copy()
                    i = next(i for i, line in enumerate(changed) if line.startswith(prefix))
                    cells = changed[i].split(",")
                    cells[6] = replacement
                    changed[i] = ",".join(cells)
                    sample_path.write_text("".join(changed))
                    record_path.write_text(record.replace(declared, hashlib.sha256(sample_path.read_bytes()).hexdigest(), 1))
                    report = cr.build(root, selection)
                    drift = report["offset_drift"]
                    self.assertEqual(drift["seed_independence"], expected)
                    self.assertEqual(drift["groups"], baseline["groups"])
                    if expected == "shared":
                        self.assertIn("Those samples are paired", cr.render_md(report))

    def test_nominal_only_selection_reports_drift_unavailable(self):
        with tempfile.TemporaryDirectory() as d:
            root = make_root(Path(d))
            p = root / OFF_NOM_MD
            p.write_text(p.read_text().replace("81fbd914f8254a49", "33b58dac62c747de"))
            rep = cr.build(root, manifest(offset_mc=OFF_NOM_MD))
            self.assertFalse(rep["offset_drift"]["available"])
            self.assertIn("Not available", cr.render_md(rep))


class CmrrMismatchRecord(ScratchRootTest):
    """Issue #124: the committed CMRR mismatch Monte Carlo record (issue #61) is selected, re-derived
    from its own tables and its retained samples, and shown beside (never merged with) the
    systematic PVT figures of the proposed CMRR row. No verdict, no worst value."""

    DC_TYP = "| typical / 27 C / 3.30 V | 300 | 96.06 | 9.07 | +1.45 | 80.81 | 82.54 | 84.94 | **82.71** |"
    DC_FF = "| ff / 27 C / 3.30 V | 300 | 96.53 | 8.96 | +1.10 | 81.42 | 83.26 | 85.67 | **83.01** |"

    # ---- the committed row ----

    def test_committed_selection_and_row(self):
        sel = json.loads(MANIFEST.read_text())["experiments"]
        self.assertEqual(sel["cmrr-mc"], CMC_MD)
        self.assertEqual(sel["cmrr"], CMRR_MD)
        rep = cr.build(REPO, cr.load_manifest(MANIFEST))
        r = rows_by_key(rep)["cmrr"]
        # the row stays proposed-not-graded: no verdict, no worst value, no point counts
        self.assertEqual((r["status"], r["verdict"], r["worst"], r["worst_corner"], r["points_pass"]),
                         ("proposed-not-graded", None, None, None, None))
        self.assertEqual(r["coverage"]["points"], 45)  # the systematic grid still covers T and VDD
        self.assertEqual(r["source"]["experiment"], "cmrr")
        sysf = [f for f in r["figures"] if f["label"].startswith("systematic (mismatch-free)")]
        self.assertEqual(sysf[0]["value"], "95.42 dB")
        self.assertEqual(len(sysf), 6)
        mc = r["cmrr_mc"]
        self.assertEqual(mc["population"], {"processes": ["typical", "ff", "ss", "fs", "sf"], "temperature_c": "27",
                                            "vdd_v": "3.30", "n_per_point": 300, "samples": 1500, "seed": 45,
                                            "vary": "mismatch", "temperature_and_supply_sampled": False})
        w = mc["worst_per_figure"]
        self.assertEqual((w["dc"]["lin3"]["value"], w["dc"]["db3"]["value"]), (82.71, 68.84))
        self.assertEqual(w["10k"]["lin3"]["value"], 82.65)
        self.assertEqual(w["fu"]["lin3"]["at"], "ss / 27 C / 3.30 V")
        self.assertEqual(w["dc"]["min"]["at"], "sf / 27 C / 3.30 V")
        self.assertEqual(set(mc["per_point"]), {"dc", "1k", "10k", "100k", "1m", "fu"})
        self.assertEqual(mc["controls"]["imbalance_shift_acm_vv"], 0.5461)
        self.assertEqual(mc["retained_evidence"]["samples"], 1500)
        self.assertEqual(mc["retained_evidence"]["points"], 5)
        self.assertEqual(mc["retained_evidence"]["pinned_by"], "committed bytes")  # issue #240: re-derived
        self.assertEqual(rep["sources"]["cmrr-mc"]["retained_evidence"], mc["retained_evidence"])
        self.assertRegex(rep["sources"]["cmrr-mc"]["retained_evidence"]["sha256"], r"^[0-9a-f]{64}$")
        # linear and dB 3-sigma are distinct, labelled figures; the mismatch population is stated
        lin = [f for f in r["figures"] if "linear 3-sigma" in f["label"]]
        db = [f for f in r["figures"] if "dB 3-sigma" in f["label"]]
        self.assertEqual((len(lin), len(db)), (6, 6))
        self.assertEqual((lin[0]["value"], db[0]["value"]), ("82.71 dB", "68.84 dB"))
        for f in lin + db:
            self.assertIn("27 C / 3.30 V only", f["label"])
            self.assertIn("information only, not graded", f["label"])
        lim = " ".join(r["limitations"])
        self.assertIn("NOT the statistic of the proposed row", lim)
        self.assertIn("temperature and supply are NOT sampled under mismatch", lim)
        self.assertIn("seed 45", lim)
        self.assertIn("no numeric bound proposed or judged", lim)
        # the 77.1 dB PVT estimate of the decision record is an estimate: never a measured figure here
        # (the spec status column is quoted verbatim and labels that figure an estimate; skip it)
        text = json.dumps({k: v for k, v in r.items() if k != "spec_status"}) + "\n".join(
            l for l in cr.render_md(rep).splitlines() if "Spec status column" not in l and "| Proposed [DR-6]" not in l)
        self.assertNotRegex(text, r"(?<![\d.])77\.1\d* dB")
        self.assertEqual(rep["sources"]["cmrr-mc"]["measurement_config"]["status"], "current")
        self.assertFalse(any(l.startswith("cmrr-mc: measurement-configuration") for l in rep["limitations"]))

    def test_markdown_shows_both_blocks(self):
        md = cr.render_md(cr.build(REPO, cr.load_manifest(MANIFEST)))
        self.assertIn("5 MOS corners (typical, ff, ss, fs, sf) x N=300 mismatch samples at 27 C, 3.30 V only", md)
        self.assertIn("systematic (mismatch-free) CMRR DC plateau", md)
        self.assertIn("mismatch CMRR DC plateau (0.1-1 Hz), linear 3-sigma lowest", md)
        self.assertIn("| cmrr-mc |", md)
        cmrr_line = next(l for l in md.splitlines() if l.startswith("| CMRR |"))
        self.assertIn("proposed-not-graded", cmrr_line)
        for frag in ("82.71", "68.84", "77.1 dB"):
            self.assertNotIn(frag, cmrr_line)

    def test_systematic_only_selection_still_builds(self):
        rep = self.build(manifest(cmrr_mc=None))
        r = rows_by_key(rep)["cmrr"]
        self.assertEqual(r["status"], "proposed-not-graded")
        self.assertNotIn("cmrr_mc", r)
        self.assertNotIn("cmrr-mc", rep["sources"])
        self.assertTrue(any("this report does not ingest that record" in l for l in r["limitations"]))
        self.assertTrue(any(l.startswith("no record selected for cmrr-mc") for l in rep["limitations"]))

    def test_grid_selection_deferred(self):
        # the 45-point grid record 20261115-185812-3ece683 (issue #98) IS committed, but the nominal
        # record stays selected DELIBERATELY (issue #373):
        # 1. the report has no cmrr-mc grid extractor -- extract_cmrr_mc's Population regex expects
        #    one T/VDD pair and the grid record declares three of each, so the report build would
        #    fail with "no Population line";
        # 2. its per-sample samples.csv is only in the artifact store: under the issue #240 ruling a
        #    store-only file is pinned by its manifest entry rather than re-derived, so selecting the
        #    grid record would put mismatch statistics in the report that no checkout re-derives;
        # 3. the record is listed in DEFERRED_RECORDS, so --latest never picks it by recency.
        # Ingesting the grid is the issue #98 follow-up, not the issue #240 re-pin (which selects the
        # nominal record's f6eeac7 counterpart).
        # Pointing cmrr-mc at the grid record without that work breaks the report; do not delete or
        # weaken this test to make such a swap pass silently.
        sel = json.loads(MANIFEST.read_text())["experiments"]
        self.assertEqual(sel["cmrr-mc"], CMC_MD)
        # the deferred record itself stays committed and append-only
        grid = f"{CMC}/records/20261115-185812-3ece683.md"
        self.assertTrue((REPO / grid).is_file())
        self.assertIn(grid, cr.DEFERRED_RECORDS)

    # ---- the record's own summaries ----

    def test_altered_lin3s_cell_rejected(self):
        self.edit(CMC_MD, self.DC_TYP, self.DC_TYP.replace("**82.71**", "**83.71**"))
        self.rejects(r"inconsistent summary at typical / 27 C / 3\.30 V under '### DC plateau")

    def test_altered_db3s_cell_rejected(self):
        self.edit(CMC_MD, "| **82.71** | 68.84 |", "| **82.71** | 60.84 |")
        self.rejects(r"inconsistent summary at typical / 27 C / 3\.30 V under '### DC plateau")

    def test_altered_worst_table_rejected(self):
        self.edit(CMC_MD, "| DC plateau (0.1-1 Hz) | **82.71** |", "| DC plateau (0.1-1 Hz) | **81.71** |")
        self.rejects(r"worst-point table \(DC plateau \(0\.1-1 Hz\), lin3: 81\.71\) disagrees")

    def test_worst_table_wrong_point_rejected(self):
        self.edit(CMC_MD, "| **82.71** | typical / 27 C / 3.30 V | 68.84 |", "| **82.71** | ff / 27 C / 3.30 V | 68.84 |")
        self.rejects(r"names 'ff / 27 C / 3\.30 V'")

    def test_summary_consistent_with_itself_but_not_with_samples_rejected(self):
        # edit the mean and the dB 3-sigma together so the record is self-consistent: only the
        # retained samples can catch it
        self.edit(CMC_MD, "| ff / 27 C / 3.30 V | 300 | 96.53 | 8.96 | +1.10 | 81.42 | 83.26 | 85.67 | **83.01** | 69.65 |",
                  "| ff / 27 C / 3.30 V | 300 | 97.03 | 8.96 | +1.10 | 81.42 | 83.26 | 85.67 | **83.01** | 70.15 |")
        self.rejects(r"disagree\(s\) with the retained evidence .*samples\.csv")

    # ---- population ----

    def test_malformed_sample_count_rejected(self):
        self.edit(CMC_MD, self.DC_TYP, self.DC_TYP.replace("| 300 |", "| 299 |"))
        self.rejects(r"insufficient samples at typical / 27 C / 3\.30 V under '### DC plateau.*N=299")

    def test_duplicate_point_rejected(self):
        self.edit(CMC_MD, self.DC_FF, self.DC_FF.replace("| ff /", "| typical /"))
        self.rejects(r"duplicate grid point typical / 27 C / 3\.30 V")

    def test_missing_point_rejected(self):
        p = self.root / CMC_MD
        p.write_text("\n".join(l for l in p.read_text().split("\n") if not l.startswith(self.DC_FF)))
        self.rejects(r"missing 1 of 5 grid points \(first: ff / 27 C / 3\.30 V\)")

    def test_unexpected_point_rejected(self):
        self.edit(CMC_MD, self.DC_FF, self.DC_FF.replace("| ff / 27 C", "| ff / 125 C"))
        self.rejects(r"unexpected grid point ff / 125 C / 3\.30 V")

    def test_n_below_ratified_basis_rejected(self):
        self.edit(CMC_MD, "n: 300, seed: 45", "n: 200, seed: 45")
        self.rejects(r"insufficient samples: the record's Monte Carlo request is N=200")

    def test_non_mismatch_population_rejected(self):
        self.edit(CMC_MD, 'vary: "mismatch"}` per grid point', 'vary: "process"}` per grid point')
        self.rejects(r"varies 'process'")

    def test_failed_control_rejected(self):
        self.edit(CMC_MD, "Result: **PASS**", "Result: **FAIL**", count=2)
        self.rejects(r"controls section lacks a passing")

    def test_failed_blocking_checks_rejected(self):
        self.edit(CMC_MD, "All blocking checks passed: yes.", "All blocking checks passed: NO.")
        self.rejects(r"All blocking checks passed: yes")

    # ---- retained evidence and selection ----

    def test_missing_record_rejected(self):
        (self.root / CMC_MD).unlink()
        self.rejects(r"cmrr-mc: selected record is missing")

    def test_missing_samples_csv_rejected(self):
        (self.root / CMC_CSV).unlink()
        self.rejects(r"retained per-sample evidence is missing: .*samples\.csv")

    def test_tampered_samples_csv_rejected(self):
        t = (self.root / CMC_CSV).read_text().split("\n")
        cols = t[0].split(",")
        i = cols.index("cmc_cmrr_dc")
        r = t[1].split(",")
        r[i] = str(float(r[i]) + 100.0)
        t[1] = ",".join(r)
        (self.root / CMC_CSV).write_text("\n".join(t))
        self.rejects(r"disagree\(s\) with the retained evidence")

    def test_short_samples_csv_rejected(self):
        t = (self.root / CMC_CSV).read_text().split("\n")
        (self.root / CMC_CSV).write_text("\n".join(t[:5] + t[6:]))
        self.rejects(r"insufficient samples in .*samples\.csv at typical")

    def test_invalid_sample_rejected(self):
        t = (self.root / CMC_CSV).read_text().split("\n")
        i = t[0].split(",").index("valid")
        r = t[1].split(",")
        r[i] = "0"
        t[1] = ",".join(r)
        (self.root / CMC_CSV).write_text("\n".join(t))
        self.rejects(r"invalid sample 0 at typical")

    def test_record_outside_its_experiment_directory_rejected(self):
        self.rejects(r"is not a record under sim/cmrr-mc/records", manifest(cmrr_mc="sim/cmrr/records/20261009-105631-30ec86d.md"))

    # ---- DUT identity and hash binding ----

    def test_stale_dut_names_cmrr_mc(self):
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        self.rejects(r"stale DUT.*Experiments needing a rerun: [^.]*cmrr-mc")
        self.assertEqual(cr.build(self.root, manifest(), archival=True)["sources"]["cmrr-mc"]["record_id"], CMC_REC)

    def test_mixed_dut_names_cmrr_mc(self):
        self.edit(CMC_MD, "33b58dac62c747de", "0123456789abcdef")
        self.rejects(r"different DUT versions .*0123456789abcdef: cmrr-mc")

    def test_record_edit_changes_sha_and_check_fails(self):
        out = self.root / cr.OUT_DIR_REL
        out.mkdir(parents=True, exist_ok=True)
        for n in ("md", "json", "evidence.json"):
            shutil.copy(REPO / cr.OUT_DIR_REL / f"{cr.OUT_NAME}.{n}", out / f"{cr.OUT_NAME}.{n}")
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        base = ["--root", str(self.root), "--manifest", str(mp), "--check"]
        self.assertEqual(cr.main(base), 0)
        before = self.build()["sources"]["cmrr-mc"]["sha256"]
        self.edit(CMC_MD, "N = 300 cannot resolve", "N = 301 cannot resolve")  # prose only: one byte
        self.assertNotEqual(self.build()["sources"]["cmrr-mc"]["sha256"], before)
        self.assertEqual(cr.main(base), 1)


class PsrrMismatchRecord(ScratchRootTest):
    """Issue #182: the committed PSRR mismatch Monte Carlo record (issue #99) is selected, re-derived
    from its own tables and its retained samples, and shown beside (never merged with) the systematic
    PVT figures of the proposed PSRR row. No verdict, no worst value."""

    P_DC_TYP = "| typical / 27 C / 3.30 V | 300 | 101.09 | 3.35 | +1.80 | 94.79 | 95.43 | 97.11 | **94.78** | 91.04 |"
    P_DC_FF = "| ff / 27 C / 3.30 V | 300 | 101.47 |"

    def test_committed_selection_and_row(self):
        # the 45-point grid record 20261108-220319-bb1a6a0 (issue #190) IS committed, but the nominal
        # record's f6eeac7 counterpart is the selected one deliberately: the grid record is a new
        # campaign, not a re-pin counterpart, it is listed in DEFERRED_RECORDS (issue #240), and its
        # per-sample samples.csv is only in the artifact store
        sel = json.loads(MANIFEST.read_text())["experiments"]
        self.assertEqual(sel["psrr-mc"], PMC_MD)
        self.assertIn(f"{PMC}/records/20261108-220319-bb1a6a0.md", cr.DEFERRED_RECORDS)
        rep = cr.build(REPO, cr.load_manifest(MANIFEST))
        r = rows_by_key(rep)["psrr"]
        self.assertEqual((r["status"], r["verdict"], r["worst"], r["worst_corner"], r["points_pass"]),
                         ("proposed-not-graded", None, None, None, None))
        self.assertEqual(r["coverage"]["points"], 45)  # the systematic grid still covers T and VDD
        self.assertEqual(r["source"]["experiment"], "psrr")
        mc = r["psrr_mc"]
        self.assertEqual(mc["population"], {"processes": ["typical", "ff", "ss", "fs", "sf"], "temperature_c": "27",
                                            "vdd_v": "3.30", "n_per_point": 300, "samples": 1500, "seed": 45,
                                            "vary": "mismatch", "temperature_and_supply_sampled": False})
        w = mc["worst_per_figure"]
        self.assertEqual(w["PSRR+ 10k"]["lin3"], {"value": 63.59, "at": "ss / 27 C / 3.30 V"})
        self.assertEqual(w["PSRR- dc"]["lin3"], {"value": 82.59, "at": "sf / 27 C / 3.30 V"})
        self.assertEqual(w["PSRR- dc"]["db3"]["value"], 67.72)
        self.assertEqual(w["PSRR- dc"]["min"]["value"], 79.46)
        self.assertEqual(len(w), 12)
        self.assertEqual(mc["knee_rails"], 4)
        self.assertEqual(mc["controls"]["imbalance"]["PSRR-"]["shift_asup_vv"], 0.7145)
        self.assertEqual((mc["retained_evidence"]["samples"], mc["retained_evidence"]["points"]), (1500, 5))
        # issue #240: the cited samples.csv is not in git; the record declares the tracked copy the
        # report re-derives from (its stated sha256 is checked against the copy)
        self.assertEqual((mc["retained_evidence"]["pinned_by"], mc["retained_evidence"]["read_from"]),
                         ("tracked byte-identical copy", PMC_TWIN))
        self.assertEqual(mc["retained_evidence"]["sha256"],
                         hashlib.sha256((REPO / PMC_TWIN).read_bytes()).hexdigest())
        self.assertEqual(rep["sources"]["psrr-mc"]["retained_evidence"], mc["retained_evidence"])
        self.assertEqual(rep["sources"]["psrr-mc"]["measurement_config"]["status"], "current")
        lin = [f for f in r["figures"] if "linear 3-sigma" in f["label"]]
        db = [f for f in r["figures"] if "dB 3-sigma" in f["label"]]
        self.assertEqual((len(lin), len(db)), (12, 12))
        for f in lin + db:
            self.assertIn("27 C / 3.30 V only", f["label"])
            self.assertIn("information only, not graded", f["label"])
        lim = " ".join(r["limitations"])
        self.assertIn("temperature and supply are NOT sampled under mismatch", lim)
        self.assertIn("4 near-cancellation knee rail(s)", lim)
        self.assertIn("supply rejection of the bias generator is excluded", lim)
        self.assertIn("no numeric bound proposed or judged", lim)

    def test_markdown_shows_both_blocks(self):
        md = cr.render_md(self.build(manifest(psrr_mc=PMC_MD)))
        self.assertIn("mismatch PSRR+ DC plateau (0.1-1 Hz), linear 3-sigma lowest", md)
        self.assertIn("mismatch PSRR- 10 kHz, dB 3-sigma lowest", md)
        self.assertIn("| psrr-mc |", md)
        line = next(l for l in md.splitlines() if l.startswith("| PSRR |"))
        self.assertIn("proposed-not-graded", line)
        self.assertNotIn("63.59", line)

    def test_systematic_only_selection_still_builds(self):
        rep = self.build(manifest(psrr_mc=None))
        r = rows_by_key(rep)["psrr"]
        self.assertEqual(r["status"], "proposed-not-graded")
        self.assertNotIn("psrr_mc", r)
        self.assertNotIn("psrr-mc", rep["sources"])

    def test_altered_lin3s_cell_rejected(self):
        self.edit(PMC_MD, self.P_DC_TYP, self.P_DC_TYP.replace("**94.78**", "**95.78**"))
        self.rejects(r"inconsistent summary at typical / 27 C / 3\.30 V under '### PSRR\+ DC plateau", manifest(psrr_mc=PMC_MD))

    def test_altered_worst_table_rejected(self):
        self.edit(PMC_MD, "| PSRR+ 10 kHz | **63.59** |", "| PSRR+ 10 kHz | **62.59** |")
        self.rejects(r"worst-point table \(PSRR\+ 10 kHz, lin3: 62\.59\) disagrees", manifest(psrr_mc=PMC_MD))

    def test_summary_consistent_with_itself_but_not_with_samples_rejected(self):
        self.edit(PMC_MD, "| typical / 27 C / 3.30 V | 300 | 101.09 | 3.35 | +1.80 | 94.79 | 95.43 | 97.11 | **94.78** | 91.04 |",
                  "| typical / 27 C / 3.30 V | 300 | 101.59 | 3.35 | +1.80 | 94.79 | 95.43 | 97.11 | **94.78** | 91.54 |")
        self.rejects(r"disagree\(s\) with the retained evidence .*samples\.csv", manifest(psrr_mc=PMC_MD))

    def test_malformed_sample_count_rejected(self):
        self.edit(PMC_MD, "| typical / 27 C / 3.30 V | 300 | 101.09 |", "| typical / 27 C / 3.30 V | 299 | 101.09 |")
        self.rejects(r"insufficient samples at typical / 27 C / 3\.30 V under '### PSRR\+ DC plateau.*N=299", manifest(psrr_mc=PMC_MD))

    def test_missing_point_rejected(self):
        p = self.root / PMC_MD
        p.write_text("\n".join(l for l in p.read_text().split("\n") if not l.startswith(self.P_DC_FF)))
        self.rejects(r"missing 1 of 5 grid points \(first: ff / 27 C / 3\.30 V\)", manifest(psrr_mc=PMC_MD))

    def test_n_below_basis_and_non_mismatch_rejected(self):
        self.edit(PMC_MD, "n: 300, seed: 45", "n: 200, seed: 45")
        self.rejects(r"insufficient samples: the record's Monte Carlo request is N=200", manifest(psrr_mc=PMC_MD))

    def test_failed_control_rejected(self):
        self.edit(PMC_MD, "Result: **PASS**", "Result: **FAIL**", count=2)
        self.rejects(r"controls section lacks a passing", manifest(psrr_mc=PMC_MD))

    def test_knee_accounting_must_agree(self):
        self.edit(PMC_MD, "### Near-cancellation knees (4 sample rails)", "### Near-cancellation knees (5 sample rails)")
        self.rejects(r"do not sum to the 5 knee rails", manifest(psrr_mc=PMC_MD))

    def test_missing_samples_csv_rejected(self):
        (self.root / PMC_TWIN).unlink()
        self.rejects(r"retained per-sample evidence is missing: .*20261102-164715-66ddda7/samples\.csv "
                     r"\(declared byte-identical to the tracked " + re.escape(PMC_TWIN) + r", which is not in the checkout\)",
                     manifest(psrr_mc=PMC_MD))

    def test_tampered_samples_csv_rejected(self):
        p = self.root / PMC_TWIN
        t = p.read_text().split("\n")
        i = t[0].split(",").index("pmc_psrr_vss_1k")
        r = t[1].split(",")
        r[i] = str(float(r[i]) + 100.0)
        t[1] = ",".join(r)
        p.write_text("\n".join(t))
        self.rehash(PMC_MD, PMC_CSV, PMC_TWIN)
        self.rejects(r"disagree\(s\) with the retained evidence", manifest(psrr_mc=PMC_MD))

    def test_knee_flags_in_samples_csv_must_agree(self):
        p = self.root / PMC_TWIN
        t = p.read_text().split("\n")
        i = t[0].split(",").index("knee_rails")
        r = t[1].split(",")
        r[i] = "vdd"
        t[1] = ",".join(r)
        p.write_text("\n".join(t))
        self.rehash(PMC_MD, PMC_CSV, PMC_TWIN)
        self.rejects(r"knee rail|disagree\(s\) with the retained evidence", manifest(psrr_mc=PMC_MD))

    def test_stale_dut_names_psrr_mc(self):
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        self.rejects(r"stale DUT.*Experiments needing a rerun: [^.]*psrr-mc", manifest(psrr_mc=PMC_MD))

    def test_record_edit_changes_sha_and_check_fails(self):
        out = self.root / cr.OUT_DIR_REL
        out.mkdir(parents=True, exist_ok=True)
        for n in ("md", "json", "evidence.json"):
            shutil.copy(REPO / cr.OUT_DIR_REL / f"{cr.OUT_NAME}.{n}", out / f"{cr.OUT_NAME}.{n}")
        m = manifest(psrr_mc=PMC_MD)
        mp = self.root / "m.json"
        mp.write_text(json.dumps(m))
        base = ["--root", str(self.root), "--manifest", str(mp), "--check"]
        self.assertEqual(cr.main(base), 0)
        before = self.build(m)["sources"]["psrr-mc"]["sha256"]
        self.edit(PMC_MD, "N = 300 cannot resolve", "N = 301 cannot resolve")
        self.assertNotEqual(self.build(m)["sources"]["psrr-mc"]["sha256"], before)
        self.assertEqual(cr.main(base), 1)


class PsrrGridDisplayTiedCorner(unittest.TestCase):
    """Issue #190: in the full-grid record's T x VDD tables, two corners can be tied at the
    two-decimal display precision the per-point table is printed to (`typical` and `sf` both
    at 82.56 dB for PSRR- dc, 27 C / 3.30 V). The writer names its full-precision minimum,
    which need not be the one re-derivation rounds to first, so `_psrr_mc_grid_tv` accepts any
    corner tied within `_CM_TOL` -- while still rejecting an untied corner or a wrong value."""

    TEMPS = [27.0]
    SUPS = [3.30]
    ORDER = [em._okey("typical", 27.0, 3.30), em._okey("sf", 27.0, 3.30)]

    def text(self, cell):
        """A record carrying only the T x VDD section, every table holding the same cell."""
        out = ["## Linear 3-sigma by temperature and supply", ""]
        for s, _, _ in em.PSRR_MC_SIDES:
            for h, k, _ in em.PSRR_MC_FIGS:
                if k in ("dc", "1k", "10k"):
                    out += [f"### {s} {h}", "", "| T | 3.30 V |", "|---|---|", f"| 27 C | {cell} |", ""]
        return "\n".join(out) + "\n"

    def stats(self, typical, sf):
        """lin3 per grid point, identical for every side and figure."""
        per = {self.ORDER[0]: {"lin3": typical}, self.ORDER[1]: {"lin3": sf}}
        return {em._pm_key(s, k): dict(per) for s, _, _ in em.PSRR_MC_SIDES
                for _, k, _ in em.PSRR_MC_FIGS if k in ("dc", "1k", "10k")}

    def check(self, cell, typical, sf):
        em._psrr_mc_grid_tv(self.text(cell), "psrr-mc:tied", self.stats(typical, sf),
                            self.ORDER, self.TEMPS, self.SUPS)

    def test_display_tied_corner_accepted(self):
        # sf is the full-precision minimum; the record names typical, tied at the printed 82.56
        self.assertLess(abs(82.5600 - 82.5570), em._CM_TOL)
        self.check("82.56 (typical)", typical=82.5600, sf=82.5570)

    def test_either_tied_corner_accepted(self):
        # the same record is accepted when it names the minimum itself
        self.check("82.56 (sf)", typical=82.5600, sf=82.5570)

    def test_exact_minimum_still_accepted(self):
        self.check("82.56 (sf)", typical=83.1000, sf=82.5600)

    def test_untied_corner_still_rejected(self):
        # typical is 0.54 dB above the minimum: not a display tie, so the names must agree
        with self.assertRaisesRegex(cr.ReportError, r"at 27 C / 3\.30 V \(82\.56 \(typical\)\) disagrees"):
            self.check("82.56 (typical)", typical=83.1000, sf=82.5600)

    def test_corner_just_outside_tolerance_rejected(self):
        with self.assertRaisesRegex(cr.ReportError, r"disagrees with its own per-point table"):
            self.check("82.56 (typical)", typical=82.5600 + 2 * em._CM_TOL, sf=82.5600)

    def test_wrong_value_on_a_tied_corner_still_rejected(self):
        # the tie admits the other corner's name, never a value the per-point table does not carry
        with self.assertRaisesRegex(cr.ReportError, r"\(85\.00 \(typical\)\) disagrees"):
            self.check("85.00 (typical)", typical=82.5600, sf=82.5570)

    def test_missing_cell_rejected(self):
        bad = self.text("82.56 (typical)").replace("| 27 C | 82.56 (typical) |", "| 125 C | 82.56 (typical) |")
        with self.assertRaisesRegex(cr.ReportError, r"does not carry exactly the grid's temperatures"):
            em._psrr_mc_grid_tv(bad, "psrr-mc:tied", self.stats(82.56, 82.5570),
                                self.ORDER, self.TEMPS, self.SUPS)


class GainGbwPmMismatchRecord(ScratchRootTest):
    """Issue #172: the committed gain/GBW/PM mismatch Monte Carlo record (issue #129) is selected,
    re-derived from its retained samples, and shown beside (never merged with) the deterministic
    graded AC rows. No verdict, no worst value, no yield claim."""

    TYP_GAIN = "| typical / 27 C / 3.30 V | gain (>= 60.00 dB) | 300 / 300 | 95.98 dB | 0.05 dB | 95.83 dB | 0 | 0 | 0/300 = 0.0000 |"
    TYP_GBW = "| typical / 27 C / 3.30 V | gbw (>= 10.000 MHz) | 300 / 300 | 16.417 MHz | 0.239 MHz | 15.700 MHz | 0 | 0 | 0/300 = 0.0000 |"
    TYP_PM = "| typical / 27 C / 3.30 V | pm (>= 60.00 deg) | 300 / 300 | 77.60 deg | 0.21 deg | 76.98 deg | 0 | 0 | 0/300 = 0.0000 |"
    SS_GBW = "| ss / 27 C / 3.30 V | gbw (>= 10.000 MHz) | 300 / 300 | 15.451 MHz | 0.225 MHz | 14.776 MHz | 0 | 0 | 0/300 = 0.0000 |"
    FF_GAIN = "| ff / 27 C / 3.30 V | gain (>= 60.00 dB) | 300 / 300 | 96.09 dB | 0.05 dB | 95.93 dB | 0 | 0 | 0/300 = 0.0000 |"
    SAMPLE0 = "typical,27,3.30,0,1240223581,1073930998,250201949,pass,1,,96.01688145891897"
    SAMPLE1 = "typical,27,3.30,1,1176304945,1947764510,250201949,pass,1,,95.98895491623537"

    def edit_csv(self, old, new, count=1):
        self.edit(GMC_CSV, old, new, count)

    # ---- the committed rows ----

    def test_committed_selection_and_rows(self):
        sel = json.loads(MANIFEST.read_text())["experiments"]
        self.assertEqual(sel["gain-gbw-pm-mc"], GMC_MD)
        rep = cr.build(REPO, cr.load_manifest(MANIFEST))
        r = rows_by_key(rep)
        # the graded AC rows stay deterministic: same verdict, same 45-point counts, same worst values
        for k, worst, corner in (("gain", "93.79 dB", "ss / 125 C / 2.97 V"),
                                 ("gbw", "11.910 MHz", "ss / 125 C / 2.97 V"),
                                 ("pm", "71.99 deg", "fs / 125 C / 2.97 V")):
            row = r[k]
            self.assertEqual((row["status"], row["verdict"], row["points_pass"], row["points_total"]),
                             ("measured-verdict", "PASS", 45, 45), k)
            self.assertEqual((row["worst"], row["worst_corner"]), (worst, corner), k)
            self.assertEqual(row["source"]["experiment"], "gain-gbw-pm", k)
        # summary counts: the mismatch evidence is not a verdict, point or row
        self.assertEqual(rep["summary"], {"ratified_rows_judged": 6, "pass": 6, "fail": 0,
                                          "not_measured": 2, "measured_no_bound": 1,
                                          "proposed_not_graded": 4})
        gmc = r["gain"]["gain_gbw_pm_mc"]
        self.assertEqual(gmc["population"], {"processes": ["typical", "ff", "ss", "fs", "sf"],
                                             "temperature_c": "27", "vdd_v": "3.30", "n_per_point": 300,
                                             "samples": 1500, "seed": 45, "vary": "mismatch",
                                             "temperature_and_supply_sampled": False})
        self.assertEqual(gmc["bounds"], {"gain": ">= 60.00 dB", "gbw": ">= 10.000 MHz", "pm": ">= 60.00 deg"})
        self.assertEqual(set(gmc["per_corner"]), {f"{p} / 27 C / 3.30 V" for p in ("typical", "ff", "ss", "fs", "sf")})
        self.assertEqual(gmc["per_corner"]["ss / 27 C / 3.30 V"]["gbw"]["mean_minus_3sigma"], 14.776)
        self.assertEqual(gmc["per_corner"]["fs / 27 C / 3.30 V"]["pm"]["mean_minus_3sigma"], 75.75)
        for pt, stats in gmc["per_corner"].items():
            for rk, s in stats.items():
                self.assertEqual((s["n"], s["valid"], s["below_bound"], s["invalid"], s["fail_fraction"]),
                                 (300, 300, 0, 0, 0.0), f"{pt}/{rk}")
        rv = gmc["retained_evidence"]
        self.assertEqual((rv["samples"], rv["points"], rv["pinned_by"]), (1500, 5, "committed bytes"))
        self.assertEqual(rv["sha256"], hashlib.sha256((REPO / GMC_CSV).read_bytes()).hexdigest())
        self.assertEqual(rep["sources"]["gain-gbw-pm-mc"]["retained_evidence"], rv)
        self.assertEqual(rep["sources"]["gain-gbw-pm-mc"]["measurement_config"]["status"], "current")
        self.assertEqual(gmc["measurement_config"], rep["sources"]["gain-gbw-pm-mc"]["measurement_config"])
        self.assertFalse(any(l.startswith("gain-gbw-pm-mc: measurement-configuration") for l in rep["limitations"]))
        # every row carries the population, its per-corner statistics and the honest disclosures
        for k in ("gain", "gbw", "pm"):
            figs = r[k]["figures"]
            self.assertEqual(len([f for f in figs if f["label"].startswith("mismatch ")]), 17, k)
            for f in figs:
                if f["label"].startswith("mismatch ") and "population" not in f["label"] \
                        and "re-derived" not in f["label"]:
                    self.assertIn("information only, not graded", f["label"], k)
            lim = " ".join(r[k]["limitations"])
            self.assertIn("not graded, and are not combined with the deterministic PVT figures", lim, k)
            self.assertIn("temperature and supply are NOT sampled under mismatch", lim, k)
            self.assertIn("typical passives only", lim, k)
            self.assertIn("fleet runner klt version differs", lim, k)
            self.assertIn("mean - 3 sigma is a descriptive figure", lim, k)
            self.assertIn("does not establish yield: T1 signoff item 6", lim, k)
            self.assertNotIn("freshness unknown", lim, k)  # the selected record carries its fingerprint

    def test_markdown_shows_the_mismatch_block(self):
        md = cr.render_md(cr.build(REPO, cr.load_manifest(MANIFEST)))
        self.assertIn("5 MOS corners (typical, ff, ss, fs, sf) x N=300 mismatch samples at 27 C, 3.30 V only", md)
        self.assertIn("mismatch gbw at ss / 27 C / 3.30 V", md)
        self.assertIn("mean 15.451 MHz, sigma 0.225 MHz, mean - 3 sigma 14.776 MHz", md)
        self.assertIn("samples.csv, sha256 ", md)
        self.assertIn("| gain-gbw-pm-mc |", md)

    def test_absent_selection_still_builds(self):
        rep = self.build(manifest(gain_gbw_pm_mc=None))
        r = rows_by_key(rep)
        for k in ("gain", "gbw", "pm"):
            self.assertNotIn("gain_gbw_pm_mc", r[k])
        self.assertNotIn("gain-gbw-pm-mc", rep["sources"])
        self.assertTrue(any(l.startswith("no record selected for gain-gbw-pm-mc") for l in rep["limitations"]))
        self.assertTrue(any("the AC rows carry no mismatch-inclusive evidence" in l
                            for l in rep["limitations"]))

    def test_selection_without_the_deterministic_record_rejected(self):
        self.rejects(r"gain-gbw-pm-mc: selected but not shown", manifest(gain_gbw_pm=None))

    # ---- the record's own statistics table ----

    def test_altered_mean_and_mean3_rejected_by_samples(self):
        # mean and mean-3sigma moved together (self-consistent): only the retained samples catch it
        self.edit(GMC_MD, self.SS_GBW,
                  self.SS_GBW.replace("15.451 MHz", "15.951 MHz").replace("14.776 MHz", "15.276 MHz"))
        self.rejects(r"inconsistent summary at ss / 27 C / 3\.30 V \(gbw\): the record's .* disagree\(s\) "
                     r"with the retained evidence .*samples\.csv")

    def test_altered_mean3sigma_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("95.83 dB", "96.83 dB"))
        self.rejects(r"inconsistent summary at typical / 27 C / 3\.30 V \(gain\): its mean-3sigma column "
                     r"disagrees with its own mean and sigma")

    def test_altered_fail_fraction_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("0/300 = 0.0000", "0/300 = 0.1000"))
        self.rejects(r"inconsistent failure fraction at typical / 27 C / 3\.30 V \(gain\)")

    def test_altered_valid_count_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("300 / 300", "299 / 300"))
        self.rejects(r"inconsistent population at typical / 27 C / 3\.30 V \(gain\): valid 299 \+ invalid 0 != N 300")

    def test_fixed_denominator_violated_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("| 300 / 300 |", "| 300 / 250 |"))
        self.rejects(r"fixed denominator violated at typical / 27 C / 3\.30 V \(gain\): the table states N=250, "
                     r"the request is N=300")

    def test_missing_corner_row_rejected(self):
        p = self.root / GMC_MD
        lines = p.read_text().splitlines(keepends=True)
        p.write_text("".join(ln for ln in lines if not ln.startswith("| sf / 27 C / 3.30 V | gain ")))
        self.rejects(r"statistics table is missing 1 of 15 rows \(first: gain at sf / 27 C / 3\.30 V\)")

    def test_missing_entire_corner_rejected(self):
        p = self.root / GMC_MD
        lines = p.read_text().splitlines(keepends=True)
        p.write_text("".join(ln for ln in lines if not ln.startswith("| sf / 27 C / 3.30 V |")))
        self.rejects(r"statistics table is missing 3 of 15 rows \(first: gain at sf / 27 C / 3\.30 V\)")

    def test_duplicate_row_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN + "\n", self.TYP_GAIN + "\n" + self.TYP_GAIN + "\n")
        self.rejects(r"duplicate gain row at typical / 27 C / 3\.30 V")

    def test_unexpected_point_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN,
                  self.TYP_GAIN.replace("typical / 27 C", "tt / 27 C", 1) + "\n" + self.TYP_GAIN)
        self.rejects(r"unexpected grid point tt / 27 C / 3\.30 V in the statistics table")

    def test_malformed_row_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("95.98 dB", "dB"))
        self.rejects(r"malformed statistics row")

    def test_malformed_row_label_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("gain (>= 60.00 dB)", "gain (>= 60)"))
        self.rejects(r"malformed statistics row label")

    def test_inconsistent_unit_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("95.98 dB", "95.98 deg"))
        self.rejects(r"gain row at typical / 27 C / 3\.30 V carries unit 'deg', but its bound is 'dB'")

    def test_non_finite_mean_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("95.98 dB", "nan dB", 1))
        self.rejects(r"non-finite mean at typical / 27 C / 3\.30 V \(gain\): the published statistics must be finite")

    def test_non_finite_sigma_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("0.05 dB", "nan dB", 1))
        self.rejects(r"non-finite sigma at typical / 27 C / 3\.30 V \(gain\): the published statistics "
                     r"must be finite")

    def test_non_finite_mean3sigma_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("95.83 dB", "nan dB", 1))
        self.rejects(r"non-finite mean-3sigma at typical / 27 C / 3\.30 V \(gain\): the published statistics "
                     r"must be finite")

    # ---- population ----

    def test_n_below_basis_rejected(self):
        self.edit(GMC_MD, "monte_carlo = {n: 300, seed: 45", "monte_carlo = {n: 200, seed: 45")
        self.rejects(r"insufficient samples: .* N=200 per corner; the mismatch statistic needs N >= 300")

    def test_population_count_inconsistent_rejected(self):
        self.edit(GMC_MD, "-> 5 x 300 = 1500 samples", "-> 5 x 300 = 1600 samples")
        self.rejects(r"Population line is inconsistent \(5 x 300 = 1600 samples for 5 processes at N=300\)")

    def test_duplicate_process_rejected(self):
        self.edit(GMC_MD, "process typical, ff, ss, fs, sf;", "process typical, ff, ss, fs, ff;")
        self.rejects(r"Population line is inconsistent")

    def test_non_mismatch_population_rejected(self):
        self.edit(GMC_MD, 'vary: "mismatch"', 'vary: "process"')
        self.rejects(r"varies 'process', not the mismatch population")

    def test_missing_population_line_rejected(self):
        self.edit(GMC_MD, "- **Population**: process typical", "- **Subjects**: process typical")
        self.rejects(r"no Population line")

    # ---- bounds ----

    def test_bound_must_match_the_ratified_bound(self):
        # every corner carries the (uniformly wrong) 70 dB bound: the cross-corner agreement gate
        # passes and the shared bound itself is rejected against the ratified spec bound
        self.edit(GMC_MD, "gain (>= 60.00 dB)", "gain (>= 70.00 dB)", 5)
        self.rejects(rf"gain-gbw-pm-mc:{GMC_REC}: record bound '>= 70\.00 dB' for Open-loop DC gain "
                     r"is not the current ratified bound \('>= 60 dB'\)")

    def test_stale_bound_unit_rejected(self):
        self.edit(GMC_MD, self.SS_GBW, self.SS_GBW.replace("gbw (>= 10.000 MHz)", "gbw (>= 10.000 dB)"))
        self.rejects(r"gbw row at ss / 27 C / 3\.30 V carries unit 'MHz', but its bound is 'dB'")

    def test_non_first_corner_bound_mismatch_rejected(self):
        # the shared bounds were previously taken from the first corner only: a bound retuned on a
        # later corner escaped both the ratified-bound comparison (which sees only the shared bound)
        # and the retained-sample crosscheck (whose below-bound count moved with the altered bound)
        self.edit(GMC_MD, self.FF_GAIN, self.FF_GAIN.replace("gain (>= 60.00 dB)", "gain (>= 70.00 dB)"))
        self.rejects(r"gain bound at ff / 27 C / 3\.30 V is '>= 70\.00 dB', but the shared bound at "
                     r"typical / 27 C / 3\.30 V is '>= 60\.00 dB': the ratified bound must be identical "
                     r"at every corner")

    # ---- the retained samples ----

    def test_missing_samples_csv_rejected(self):
        (self.root / GMC_CSV).unlink()
        self.rejects(rf"retained per-sample evidence is missing: {re.escape(GMC_CSV)}")

    def test_tampered_sample_rejected(self):
        self.edit_csv(self.SAMPLE0, self.SAMPLE0.replace("96.01688145891897", "91.01688145891897"))
        self.rejects(r"inconsistent summary at typical / 27 C / 3\.30 V \(gain\): the record's .* disagree\(s\) "
                     r"with the retained evidence")

    def test_duplicate_sample_index_rejected(self):
        rows = (self.root / GMC_CSV).read_text().splitlines(keepends=True)
        (self.root / GMC_CSV).write_text("\n".join(rows + [rows[1]]))
        self.rejects(r"duplicate sample index 0 at typical / 27 C / 3\.30 V")

    def test_missing_sample_index_rejected(self):
        rows = (self.root / GMC_CSV).read_text().splitlines(keepends=True)
        (self.root / GMC_CSV).write_text("".join(r for r in rows if not r.startswith("typical,27,3.30,299,")))
        self.rejects(r"1 sample indices missing at typical / 27 C / 3\.30 V \(first: 299; the identity is "
                     r"exactly 0\.\.299, each once\)")

    def test_index_out_of_range_rejected(self):
        self.edit_csv("typical,27,3.30,299,", "typical,27,3.30,300,")
        self.rejects(r"sample index 300 at typical / 27 C / 3\.30 V is outside the declared identity 0\.\.299")

    def test_non_finite_metric_rejected(self):
        self.edit_csv("96.01688145891897,16259883.348597879", "nan,16259883.348597879")
        self.rejects(r"sample 0 at typical / 27 C / 3\.30 V carries a non-finite metric")

    def test_malformed_sample_row_rejected(self):
        self.edit_csv("96.01688145891897,16259883.348597879", "96.01688145891897,16.259e6x")
        self.rejects(r"malformed sample row")

    def test_invalid_sample_rejected(self):
        self.edit_csv("250201949,pass,1,,96.01688145891897", "250201949,pass,0,,96.01688145891897")
        self.rejects(r"invalid sample 0 at typical / 27 C / 3\.30 V discloses no reason")

    def test_klt_status_not_pass_rejected(self):
        self.edit_csv("250201949,pass,1,,96.01688145891897", "250201949,fail,1,,96.01688145891897")
        self.rejects(r"marked valid but its klt status is 'fail'")

    def test_missing_columns_rejected(self):
        rows = (self.root / GMC_CSV).read_text().splitlines()
        bad = [ln for ln in rows]
        bad[0] = bad[0].replace(",dc_gain_db", "")
        bad[1] = ",".join(c for c in bad[1].split(",")[:-2])
        (self.root / GMC_CSV).write_text("\n".join(bad) + "\n")
        self.rejects(r"lacks the columns it needs")

    def test_invalid_population_disclosed_not_dropped(self):
        # one sample retires with a reason; the record's typical rows are updated consistently
        # (all three rows: valid 299/300, invalid 1, fraction 1/300): the report builds and
        # discloses the invalid population
        new1 = self.SAMPLE1.replace(",pass,1,,", ",pass,0,no plateau,")
        self.edit_csv(self.SAMPLE1, new1)
        for row in (self.TYP_GAIN, self.TYP_GBW, self.TYP_PM):
            new = (row.replace("300 / 300 |", "299 / 300 |")
                   .replace("| 0 | 0 | 0/300 = 0.0000", "| 0 | 1 | 1/300 = 0.0033"))
            if row is self.TYP_GBW:  # the published figures are over the valid samples only
                new = new.replace("15.700 MHz", "15.699 MHz")
            self.edit(GMC_MD, row, new)
        rep = self.build()
        r = rows_by_key(rep)["gain"]["gain_gbw_pm_mc"]
        self.assertEqual((r["per_corner"]["typical / 27 C / 3.30 V"]["gain"]["valid"],
                          r["per_corner"]["typical / 27 C / 3.30 V"]["gain"]["invalid"]), (299, 1))
        self.assertTrue(any("discloses an invalid population (1 samples" in l
                            for l in rows_by_key(rep)["gain"]["limitations"]))

    def test_rows_disagreeing_on_the_shared_population_rejected(self):
        self.edit(GMC_MD, self.TYP_GAIN, self.TYP_GAIN.replace("300 / 300", "299 / 300")
                  .replace("| 0 | 0 | 0/300 = 0.0000", "| 0 | 1 | 1/300 = 0.0033"))
        self.rejects(r"the three rows disagree on the shared population at typical / 27 C / 3\.30 V")

    # ---- DUT identity and hash binding ----

    def test_stale_dut_names_gain_gbw_pm_mc(self):
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        self.rejects(r"stale DUT.*Experiments needing a rerun: [^.]*gain-gbw-pm-mc")
        self.assertEqual(cr.build(self.root, manifest(), archival=True)["sources"][cr.GAIN_MC_EXP]["record_id"],
                         GMC_REC)

    def test_mixed_dut_names_gain_gbw_pm_mc(self):
        self.edit(GMC_MD, "sha256 `33b58dac62c747de", "sha256 `0123456789abcdef")
        self.rejects(r"different DUT versions .*0123456789abcdef: gain-gbw-pm-mc")


class ICMREvidence(ScratchRootTest):
    """Issue #90: the committed ICMR record is selected, extracted and cross-checked against its
    retained per-sample evidence, and attached to the proposed row without grading it."""

    PT = "ss / -40 C / 2.97 V"
    NEW = "29991231-235959-0000000"

    # ---- the committed row ----

    def test_committed_row_is_structured_measured_and_ungraded(self):
        rep = cr.build(REPO, cr.load_manifest(MANIFEST))
        r = rows_by_key(rep)[cr.ICMR_ROW_KEY]
        self.assertEqual((r["status"], r["verdict"], r["worst"], r["worst_corner"], r["points_total"], r["points_pass"]),
                         ("proposed-not-graded", None, None, None, None, None))
        self.assertTrue(r["spec_bound"].startswith("proposed, not ratified: "))
        src = rep["sources"][cr.ICMR_EXP]
        self.assertEqual(src["path"], ICMR_MD)
        self.assertEqual(src["sha256"], hashlib.sha256((REPO / ICMR_MD).read_bytes()).hexdigest())
        self.assertEqual(r["source"]["sha256"], src["sha256"])
        self.assertEqual(src["dut_sha256"], "33b58dac62c747de")
        self.assertEqual(src["pdk_open_pdks"], "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")  # the issue #240 re-pin
        self.assertEqual(r["coverage"]["points"], 45)
        ic = r["icmr"]
        self.assertFalse(ic["graded"])
        self.assertEqual([(c["low_mv"], c["high_mv"]) for c in ic["common_interval_components"]], [(1185, 2705)])
        comp = ic["component_containing_1v20"]
        self.assertEqual((comp["low_binding_point"], comp["high_binding_point"]), (self.PT, "fs / 125 C / 2.97 V"))
        self.assertEqual((comp["low_bracket_mv"], comp["high_bracket_mv"]), (5, 5))
        self.assertEqual(ic["transition_resolution"]["max_endpoint_bracket_mv"], 5)
        self.assertEqual(ic["explicit_1v20"], {"verdict_in_record": "meets", "points": 45, "pass": 45, "fail": 0,
                                               "invalid": 0})
        sm = ic["smallest_saturation_margin"]
        self.assertEqual((sm["at_1v20"]["device"], sm["at_1v20"]["margin_mv"], sm["at_1v20"]["point"]),
                         ("XM5", 11.1, self.PT))
        self.assertEqual((sm["inside_component"]["margin_mv"], sm["inside_component"]["vcm_mv"]), (0.6, 1185))
        self.assertEqual(len(ic["per_point_intervals"]), 45)
        self.assertEqual(ic["samples"]["total"], 6165)
        rv = ic["retained_evidence"]
        self.assertEqual((rv["path"], rv["samples"], rv["points"]), (ICMR_CSV, 6165, 45))
        # issue #240: the cited samples.csv is not in git (issue #271); the record declares the tracked
        # copy it is byte-identical to, and that copy is what the cross-check re-derives from
        self.assertEqual((rv["pinned_by"], rv["read_from"]), ("tracked byte-identical copy", ICMR_TWIN))
        self.assertEqual(rv["sha256"], hashlib.sha256((REPO / ICMR_TWIN).read_bytes()).hexdigest())
        self.assertEqual(ic["provenance"]["record_sha256"], src["sha256"])
        self.assertTrue(r["figures"])
        self.assertTrue(all("information only" in f["label"] for f in r["figures"]))
        joined = " ".join(r["limitations"])
        for frag in ("not ratified", "follower-biased", "mismatch not covered"):
            self.assertIn(frag, joined)
        self.assertNotIn("freshness unknown", joined)  # the re-pin record carries its fingerprint
        # the revised-design record carries its disclosures itself: no separate addendum (the pre-retune one has)
        self.assertIsNone(ic["addendum"])
        # excluded from ratified compliance counts
        s = rep["summary"]
        self.assertEqual((s["ratified_rows_judged"], s["proposed_not_graded"]), (6, 4))
        md = cr.render_md(rep)
        line = next(l for l in md.splitlines() if l.startswith("| Input common-mode range |"))
        cells = [c.strip() for c in line.strip("|").split("|")]
        self.assertEqual(cells[2:7], ["proposed-not-graded", "none", "-", "-", "-"])
        self.assertIn(ICMR_REC, cells[7])
        self.assertNotIn("1.185", line)
        self.assertIn(f"`{ICMR}/corners/{ICMR_REC}/samples.csv`", md)

    def test_latest_selection_includes_icmr(self):
        self.assertEqual(cr.latest_selection(REPO)[cr.ICMR_EXP], ICMR_MD)
        self.assertEqual(json.loads(MANIFEST.read_text())["experiments"][cr.ICMR_EXP], ICMR_MD)

    # ---- measurement-configuration freshness (issue #180) ----

    def test_unfingerprinted_record_freshness_is_unknown_and_disclosed(self):
        # the selected record carries the fingerprint its driver writes (issue #240 re-pin, PR #294):
        # current. Without it, availability and structure are unaffected and the configuration
        # freshness is just unknown, never "current" and never back-filled
        self.assertEqual(self.build()["sources"][cr.ICMR_EXP]["measurement_config"]["status"], "current")
        p = self.root / ICMR_MD
        t = p.read_text()
        t = re.sub(r"(?m)^- \*\*Measurement fingerprint\*\*:.*\n", "", t)
        t = re.sub(r"(?ms)^## Measurement fingerprint inputs\n.*?^```\n(\n|\Z)", "", t)
        p.write_text(t)
        rep = self.build()
        mcst = rep["sources"][cr.ICMR_EXP]["measurement_config"]
        self.assertEqual(mcst["status"], "unknown")
        self.assertIn("predates measurement fingerprinting", mcst["detail"])
        self.assertNotIn("fingerprint", mcst)
        self.assertIn(f"{cr.ICMR_EXP}: measurement-configuration freshness unknown",
                      " ".join(rep["limitations"]))

    def test_stamped_record_is_current(self):
        stamp_record(self.root, cr.ICMR_EXP, ICMR_MD)
        rep = self.build()
        self.assertEqual(rep["sources"][cr.ICMR_EXP]["measurement_config"]["status"], "current")
        self.assertNotIn(f"{cr.ICMR_EXP}: measurement-configuration freshness unknown",
                         " ".join(rep["limitations"]))

    def test_setting_change_rejects_the_stamped_selection_and_archival_discloses(self):
        cases = (
            (f"{ICMR}/testbench/tb_input_common_mode.spice", "CL vout 0 2p", "CL vout 0 3p", "bench"),
            (f"{ICMR}/measurement_config.py", "SCAN_STEP_MV = 50", "SCAN_STEP_MV = 25", "scan"),
            (f"{ICMR}/measurement_config.py", "MAX_REFINE_ROUNDS = 3", "MAX_REFINE_ROUNDS = 4", "refinement"),
            (f"{ICMR}/measurement_config.py",
             "AC_FSTART, AC_FSTOP, AC_PPD = _GAIN.AC_FSTART, 10.0, _GAIN.AC_PPD",
             "AC_FSTART, AC_FSTOP, AC_PPD = _GAIN.AC_FSTART, 12.0, _GAIN.AC_PPD", "analysis"),
        )
        for rel, old, new, group in cases:
            with self.subTest(group):
                with tempfile.TemporaryDirectory() as d:
                    root = make_root(Path(d))
                    stamp_record(root, cr.ICMR_EXP, ICMR_MD)
                    p = root / rel
                    t = p.read_text()
                    self.assertEqual(t.count(old), 1, rel)
                    p.write_text(t.replace(old, new, 1))
                    with self.assertRaisesRegex(
                            cr.ReportError,
                            rf"stale measurement configuration.*input-common-mode: changed [^;]*{group}"
                            rf".*Experiments needing a rerun: [\w, -]*input-common-mode"):
                        cr.build(root, manifest())
                    rep = cr.build(root, manifest(), archival=True)
                    self.assertEqual(rep["sources"][cr.ICMR_EXP]["measurement_config"]["status"], "stale")
                    self.assertTrue(any(
                        l.startswith("input-common-mode: measurement configuration differs") and "archival report only" in l
                        for l in rep["limitations"]))

    # ---- missing evidence ----

    def test_missing_icmr_evidence_stays_explicitly_missing(self):
        rep = self.build(manifest(input_common_mode=None))
        r = rows_by_key(rep)[cr.ICMR_ROW_KEY]
        self.assertEqual(r["status"], "proposed-not-graded")
        self.assertIsNone(r["source"])
        self.assertIsNone(r["coverage"])
        self.assertEqual(r["figures"], [])
        self.assertNotIn("icmr", r)
        self.assertNotIn(cr.ICMR_EXP, rep["sources"])
        self.assertTrue(any("explicitly missing" in l for l in r["limitations"]))
        self.assertTrue(any(l.startswith(f"no record selected for {cr.ICMR_EXP}") and "explicitly missing" in l
                            for l in rep["limitations"]))
        # the spec prose cites a record and numbers; none of it becomes a measurement
        self.assertIn("1.185", r["spec_status"])
        self.assertNotIn("1.185", json.dumps(r["figures"]))
        self.assertEqual(rep["summary"]["proposed_not_graded"], 4)

    def test_missing_retained_evidence_rejected(self):
        (self.root / ICMR_TWIN).unlink()  # the tracked copy the cited samples.csv is declared identical to
        self.rejects(r"retained per-point evidence is missing: " + re.escape(ICMR_CSV)
                     + r" \(declared byte-identical to the tracked " + re.escape(ICMR_TWIN)
                     + r", which is not in the checkout\)")

    # ---- stale DUT ----

    def test_stale_icmr_dut_rejected(self):
        only = {"experiments": {cr.ICMR_EXP: ICMR_MD}}
        self.edit(ICMR_MD, "`33b58dac62c747de`", "`0123456789abcdef`")
        with self.assertRaisesRegex(cr.ReportError, r"stale DUT.*Experiments needing a rerun: input-common-mode"):
            self.build(only)
        with self.assertRaisesRegex(cr.ReportError, "different DUT versions"):
            self.build()

    def test_netlist_change_names_icmr_for_rerun(self):
        p = self.root / "design/netlist/opamp_two_stage.spice"
        p.write_text(p.read_text().replace("W=72u", "W=73u", 1))
        with self.assertRaisesRegex(cr.ReportError, r"stale DUT.*rerun: [^.]*input-common-mode"):
            self.build()

    # ---- superseded / newer selection ----

    def mint_newer(self, supersedes: bool) -> str:
        """Fixture: a newer copy of the ICMR record (and its retained samples) under a new id."""
        text = (self.root / ICMR_MD).read_text().replace(ICMR_REC, self.NEW)
        if supersedes:
            text = re.sub(r"(?m)^(- \*\*DUT\*\*:.*\n)", lambda m: m.group(1) + f"- **Supersedes**: `{ICMR_REC}`\n",
                          text, count=1)
        rel = f"{ICMR}/records/{self.NEW}.md"
        (self.root / rel).write_text(text)
        # the samples follow the record id: the selected record's bytes are the tracked copy its
        # `## Stored evidence` section declares byte-identical (issue #240), so copy those
        dst = self.root / ICMR / "corners" / self.NEW / "samples.csv"
        dst.parent.mkdir(parents=True)
        shutil.copy(self.root / ICMR_TWIN, dst)
        return rel

    def test_superseded_icmr_selection_rejected(self):
        self.mint_newer(supersedes=True)
        with self.assertRaisesRegex(cr.ReportError, f"superseded by {self.NEW}"):
            self.build()

    def test_latest_selects_newly_minted_icmr_record(self):
        rel = self.mint_newer(supersedes=True)
        sel = cr.latest_selection(self.root)
        self.assertEqual(sel[cr.ICMR_EXP], rel)
        rep = cr.build(self.root, {"experiments": sel})
        self.assertEqual(rows_by_key(rep)[cr.ICMR_ROW_KEY]["source"]["record_id"], self.NEW)
        self.assertEqual(rep["sources"][cr.ICMR_EXP]["record_id"], self.NEW)

    # ---- malformed / inconsistent interval data ----

    CASES = (
        # (what, old, new, expected error)
        ("headline intersection", "(every contiguous component): [1.185, 2.705] V.",
         "(every contiguous component): [1.180, 2.705] V.", "headline intersection .* disagrees"),
        ("headline flattens a gap", "(every contiguous component): [1.185, 2.705] V.",
         "(every contiguous component): [1.185, 2.400] V, [2.500, 2.705] V.", "headline intersection .* disagrees"),
        ("per-point edge", "| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 |", "| ss / -40 C / 2.97 V | [1.190, 2.785] V | 52 |",
         "disagrees with its own per-point table"),
        ("malformed interval", "| ss / -40 C / 2.97 V | [1.185, 2.785] V |", "| ss / -40 C / 2.97 V | [1.185 .. 2.785] V |",
         "malformed interval"),
        ("low above high", "| ss / -40 C / 2.97 V | [1.185, 2.785] V |", "| ss / -40 C / 2.97 V | [2.785, 1.185] V |",
         "low > high"),
        ("overlapping components", "| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 | 5 mV | fail | 5 mV | fail | pass | [1.185, 2.785] V |",
         ("| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 | 5 mV | fail | 5 mV | fail | pass | [1.185, 2.785] V |\n"
          "| ss / -40 C / 2.97 V | [2.700, 2.900] V | 3 | 5 mV | fail | 5 mV | fail | pass | [1.185, 2.785] V |"),
         "overlap"),
        ("1.20 V status vs interval", "| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 | 5 mV | fail | 5 mV | fail | pass |",
         "| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 | 5 mV | fail | 5 mV | fail | fail |", "1.20 V status"),
        ("bracket", "| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 | 5 mV |", "| ss / -40 C / 2.97 V | [1.185, 2.785] V | 52 | 50 mV |",
         "(exceeds the record's stated refinement|disagrees)"),
        ("binding corner", "low endpoint 1.185 V set by ss / -40 C / 2.97 V", "low endpoint 1.185 V set by ss / 27 C / 2.97 V",
         "binding corners"),
        ("1.20 V count", "**MEETS** (45 pass, 0 fail", "**MEETS** (44 pass, 1 fail", "1.20 V sample line disagrees"),
        ("1.20 V margin", "Smallest device margin at 1.20 V: XM5 +11.1 mV", "Smallest device margin at 1.20 V: XM5 +12.1 mV",
         "smallest 1.20 V margin"),
        ("component margin", "Smallest device margin inside that component: XM5 +0.6 mV",
         "Smallest device margin inside that component: XM5 +1.6 mV", "retained evidence"),
        ("sample counts", "3450 pass, 2247 fail, 468 invalid.", "3451 pass, 2246 fail, 468 invalid.", "retained evidence|holds"),
        ("missing point", "| typical / 27 C / 3.30 V | [1.060, 3.095] V | 84 | 5 mV | fail | 5 mV | fail | pass | [1.060, 3.090] V |\n",
         "", "claims 45 PVT points|explicit 1.20 V table covers"),
    )

    def test_malformed_or_inconsistent_interval_data_rejected(self):
        for what, old, new, err in self.CASES:
            with self.subTest(what):
                self.tearDown(); self.setUp()
                self.edit(ICMR_MD, old, new)
                with self.assertRaisesRegex(cr.ReportError, err):
                    self.build()

    def test_record_disagreeing_with_retained_samples_rejected(self):
        p = self.root / ICMR_TWIN
        lines = p.read_text().splitlines(keepends=True)
        i = next(n for n, l in enumerate(lines) if l.startswith("typical,27,3.300,2.000,pass,"))
        lines[i] = lines[i].replace("typical,27,3.300,2.000,pass,pass,", "typical,27,3.300,2.000,fail,fail,", 1)
        # keep the header counts consistent, so only the per-point intervals can disagree
        j = next(n for n, l in enumerate(lines) if l.startswith("typical,27,3.300,0.600,fail,fail,"))
        lines[j] = lines[j].replace("typical,27,3.300,0.600,fail,fail,", "typical,27,3.300,0.600,pass,pass,", 1)
        p.write_text("".join(lines))
        self.rehash(ICMR_MD, ICMR_CSV, ICMR_TWIN)
        with self.assertRaisesRegex(cr.ReportError, r"typical / 27 C / 3\.30 V disagree with the retained evidence"):
            self.build()

    def test_malformed_retained_samples_rejected(self):
        p = self.root / ICMR_TWIN
        t = p.read_text()
        first = t.splitlines()[1]
        p.write_text(t + first + "\n")  # duplicate sample
        self.rehash(ICMR_MD, ICMR_CSV, ICMR_TWIN)
        with self.assertRaisesRegex(cr.ReportError, "duplicate sample"):
            self.build()

    def test_disjoint_intervals_preserved_not_flattened(self):
        """A point whose passing range splits yields two common components, never one bridged range."""
        old_row = "| typical / 27 C / 3.30 V | [1.060, 3.095] V | 84 | 5 mV | fail | 5 mV | fail | pass | [1.060, 3.090] V |"
        split = ("| typical / 27 C / 3.30 V | [1.060, 2.400] V | 60 | 5 mV | fail | 5 mV | fail | pass | [1.060, 3.090] V |\n"
                 "| typical / 27 C / 3.30 V | [2.500, 3.095] V | 24 | 5 mV | fail | 5 mV | fail | pass | [1.060, 3.090] V |")
        text = (REPO / ICMR_MD).read_text()
        self.assertIn(old_row, text)
        text = text.replace(old_row, split)
        # the record's own headline still claims one range: rejected rather than flattened
        with self.assertRaisesRegex(cr.ReportError, "headline intersection .* disagrees"):
            cr.extract_icmr(text, "fixture")
        text = (text.replace("(every contiguous component): [1.185, 2.705] V.",
                             "(every contiguous component): [1.185, 2.400] V, [2.500, 2.705] V.")
                .replace("Intersection with the 1 mV tolerance: [1.185, 2.705] V;",
                         "Intersection with the 1 mV tolerance: [1.185, 2.400] V, [2.500, 2.705] V;")
                .replace("**Component containing 1.20 V**: [1.185, 2.705] V;", "**Component containing 1.20 V**: [1.185, 2.400] V;")
                .replace("high endpoint 2.705 V set by fs / 125 C / 2.97 V", "high endpoint 2.400 V set by typical / 27 C / 3.30 V")
                .replace("at fs / 125 C / 2.97 V / VCM 2.705 V.", "at fs / 125 C / 2.97 V / VCM 2.400 V.")
                .replace("Interval endpoints (of 90)", "Interval endpoints (of 92)"))
        ex = cr.extract_icmr(text, "fixture")
        self.assertEqual([(c["lo"], c["hi"]) for c in ex["intersection"]], [(1185, 2400), (2500, 2705)])
        self.assertEqual((ex["component"]["lo"], ex["component"]["hi"]), (1185, 2400))
        self.assertEqual(ex["component"]["hi_src"], "typical / 27 C / 3.30 V")
        ex["retained"] = {"path": ICMR_CSV}
        figs = cr.icmr_figures(ex)

        def fig(prefix):
            return next(f["value"] for f in figs if f["label"].startswith(prefix))
        self.assertEqual(fig("conservative common interval over all 45 PVT points"), "[1.185, 2.400] V, [2.500, 2.705] V")
        self.assertTrue(fig("PVT points with disjoint passing intervals").startswith("1 of 45: typical / 27 C / 3.30 V"))

    def test_generation_is_offline_and_deterministic_with_icmr(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        args = ["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o")]
        self.assertEqual(cr.main(args), 0)
        first = (self.root / "o" / f"{cr.OUT_NAME}.json").read_bytes()
        self.assertEqual(cr.main(args + ["--check"]), 0)
        self.assertEqual(cr.main(args), 0)
        self.assertEqual(first, (self.root / "o" / f"{cr.OUT_NAME}.json").read_bytes())
        self.assertNotIn(str(self.root), first.decode())


class SupplementaryPassiveStudies(ScratchRootTest):
    """Issue #121: the explicitly selected passive-corner side studies are hashed, parsed and
    checked, and their observations are derived from their tables -- outside every verdict."""

    GKEY, SKEY = "gain-gbw-pm-passive-corners", "slew-swing-power-passive-corners"
    GFULL, SFULL = "gain-gbw-pm-passive-corners-full", "slew-swing-power-passive-corners-full"  # issue #150
    PFULL = "psrr-passive-corners-full"  # issue #173 (bound-free)
    STEP = "step-response-follower"  # issue #198 (bound-free, no rows; own test class below)
    ALL_KEYS = {GKEY, SKEY, GFULL, SFULL, PFULL, STEP}

    def sup(self, **over):
        m = manifest()
        for k, v in over.items():
            if v is None:
                m["supplementary"].pop(k, None)
            else:
                m["supplementary"][k] = v
        return m

    # ---- positive ----
    def test_committed_selection_is_explicit(self):
        sel = json.loads(MANIFEST.read_text())
        sup = sel["supplementary"]
        self.assertEqual({k: sup[k] for k in (self.GKEY, self.SKEY)}, {self.GKEY: GAIN_STUDY_MD, self.SKEY: SSP_STUDY_MD})
        self.assertEqual(set(sup), self.ALL_KEYS)
        for rel in sup.values():  # never also a verdict source
            self.assertNotIn(rel, json.dumps(sel["experiments"]))

    def test_both_studies_hashed_with_exact_scope(self):
        rep = self.build()
        for key, rel in ((self.GKEY, GAIN_STUDY_MD), (self.SKEY, SSP_STUDY_MD)):
            st = rep["supplementary"][key]
            self.assertFalse(st["graded"])
            self.assertEqual(st["path"], rel)
            self.assertEqual(st["sha256"], hashlib.sha256((REPO / rel).read_bytes()).hexdigest())
            self.assertEqual(st["dut_check"], {"matches_selected_records": True, "matches_current_netlist": True})
            sc = st["scope"]
            self.assertEqual(sc["cells"], 27)
            self.assertFalse(sc["full_pvt_cross_product"])
            self.assertEqual(sc["points"], ["fs / 125 C / 2.97 V", "ss / 125 C / 2.97 V", "typical / 27 C / 3.30 V"])
            self.assertIn("not a full passive-by-PVT cross product", sc["text"])
            self.assertEqual(st["measurement_config"]["status"], "unknown")
            self.assertTrue(any("freshness unknown" in l for l in st["limitations"]))
            self.assertTrue(any(l.startswith(f"supplementary {key}: measurement-configuration freshness unknown")
                                for l in rep["limitations"]))

    def test_full_grid_studies_are_405_cell_full_scope(self):
        """Issue #150: the full-envelope records are selected under their own keys, parsed with
        the same strictness, and described as the full passive-by-PVT cross product. The
        slew/swing/power one is the DR-0009 record (issue #322): each figure sweeps only the
        passive axes it responds to, so it holds 585 cells, not 405 per figure."""
        rep = self.build()
        st = rep["supplementary"][self.GFULL]
        self.assertFalse(st["graded"])
        sc = st["scope"]
        self.assertEqual(sc["cells"], 405)
        self.assertEqual(len(sc["points"]), 45)
        self.assertTrue(sc["full_pvt_cross_product"])
        self.assertIn("FULL passive-by-PVT cross product", sc["text"])
        for f in st["figures"].values():
            self.assertEqual(f["total"], 405)
            self.assertEqual(f["pass"] + f["fail"], 405)
        st = rep["supplementary"][self.SFULL]
        self.assertFalse(st["graded"])
        sc = st["scope"]
        self.assertEqual((sc["cells"], len(sc["points"])), (585, 45))
        self.assertFalse(sc["full_pvt_cross_product"])  # per-figure axes, not the uniform 3 x 3
        self.assertIn("FULL passive-by-PVT envelope", sc["text"])
        self.assertIn("DR-0009", sc["text"])
        cells = {k: (f["total"], f["pass"] + f["fail"]) for k, f in st["figures"].items()}
        self.assertEqual(cells, {"power": (45, 45), "slew": (405, 405), "swing": (135, 135)})
        self.assertEqual(sum(t for t, _ in cells.values()), 585)
        # the limited studies keep their 27-cell scope beside them
        self.assertEqual(rep["supplementary"][self.GKEY]["scope"]["cells"], 27)
        self.assertFalse(rep["supplementary"][self.GKEY]["scope"]["full_pvt_cross_product"])
        self.assertEqual(rep["supplementary"][self.SKEY]["scope"]["cells"], 27)

    def test_scope_must_match_the_selected_key(self):
        sel = json.loads(MANIFEST.read_text())["supplementary"]
        self.rejects(r"scope mismatch", self.sup(**{self.GKEY: sel[self.GFULL]}))
        self.rejects(r"scope mismatch", self.sup(**{self.GFULL: sel[self.GKEY]}))

    def test_incomplete_full_study_rejected(self):
        rel = json.loads(MANIFEST.read_text())["supplementary"][self.GFULL]
        p = self.root / rel
        t = p.read_text()
        i = t.index("\n### ", t.index("## Results"))
        j = t.index("\n### ", i + 5)
        p.write_text(t[:i] + t[j:])  # drop one point's table
        self.rejects(r"no results table for study point")

    def test_gain_study_observations_derived_from_tables(self):
        f = self.build()["supplementary"][self.GKEY]["figures"]
        self.assertEqual((f["gbw"]["pass"], f["gbw"]["total"], f["gbw"]["fail"]), (27, 27, 0))
        self.assertEqual((f["pm"]["pass"], f["pm"]["total"]), (27, 27))
        self.assertEqual(f["pm"]["range"], ["64.47", "84.93"])
        self.assertEqual(f["gbw"]["worst"], {"value": "10.726", "point": "ss / 125 C / 2.97 V", "rz": "best", "cc": "worst"})
        self.assertEqual(f["gbw"]["failing_cells"], [])
        self.assertNotIn("gain", f)

    def test_ssp_study_observations_derived_from_tables(self):
        f = self.build()["supplementary"][self.SKEY]["figures"]
        self.assertEqual(sorted(f), ["power", "slew", "swing"])
        for k in f:
            self.assertEqual((f[k]["pass"], f[k]["total"], f[k]["verdict_in_record"]), (27, 27, "PASS"))
        self.assertEqual(f["slew"]["worst"]["value"], "14.25")
        self.assertEqual(f["power"]["range"], ["239.2", "273.7"])
        self.assertEqual(f["swing"]["worst"]["value"], "2.465")

    def test_studies_never_change_verdicts_points_or_counts(self):
        with_s = self.build()
        without = self.build(self.sup(**{k: None for k in self.ALL_KEYS}))
        self.assertEqual(with_s["summary"], without["summary"])
        self.assertEqual(without["supplementary"], {})
        for a, b in zip(with_s["rows"], without["rows"]):
            for k in ("status", "verdict", "points_pass", "points_total", "worst", "worst_corner", "coverage"):
                self.assertEqual(a[k], b[k], (a["key"], k))
        self.assertTrue(any(l.startswith(f"no supplementary study selected for {self.GKEY}")
                            for l in without["limitations"]))
        self.assertTrue(any(l == f"no supplementary study selected for {self.STEP}: its ungraded observations "
                                "are not shown" for l in without["limitations"]))
        for k in ("gbw", "pm", "slew"):
            self.assertFalse(any("side study" in l for l in rows_by_key(without)[k]["limitations"]))

    def test_markdown_section_and_determinism(self):
        md1, js1 = cr.generate(self.root, MANIFEST)
        md2, js2 = cr.generate(self.root, MANIFEST)
        self.assertEqual((md1, js1), (md2, js2))
        self.assertIn("## Supplementary side studies (measured side evidence; not graded)", md1)
        for rel in (GAIN_STUDY_MD, SSP_STUDY_MD):
            self.assertIn(hashlib.sha256((REPO / rel).read_bytes()).hexdigest(), md1)

    # ---- provenance hash and numeric changes ----
    def test_changing_a_study_changes_its_hash_and_the_report(self):
        before = cr.render_json(self.build())
        self.edit(GAIN_STUDY_MD, "## Artifacts", "## Artifacts\n\n- note appended in a scratch copy")
        rep = self.build()
        self.assertNotEqual(rep["supplementary"][self.GKEY]["sha256"],
                            json.loads(before)["supplementary"][self.GKEY]["sha256"])
        self.assertNotEqual(cr.render_json(rep), before)

    def test_consistent_numeric_change_is_reflected_not_stale_prose(self):
        # move the worst PM cell in both the table and the header: the derived text follows
        self.edit(GAIN_STUDY_MD, "| best | best | 64.47 |", "| best | best | 63.90 |")
        self.edit(GAIN_STUDY_MD, "worst 64.47 deg at fs", "worst 63.90 deg at fs")
        # limited study only: the full-envelope study (issue #150) legitimately still reads 64.47
        rep = self.build(self.sup(**{self.GFULL: None, self.SFULL: None}))
        pm = " ".join(rows_by_key(rep)["pm"]["limitations"])
        self.assertIn("range 63.90 .. 84.93 deg", pm)
        self.assertNotIn("64.47", pm)

    def test_table_change_contradicting_the_header_rejected(self):
        self.edit(GAIN_STUDY_MD, "| best | best | 64.47 |", "| best | best | 63.90 |")
        self.rejects(r"Phase margin summary .* disagrees with its own tables")

    def test_cell_flip_contradicting_counts_rejected(self):
        self.edit(GAIN_STUDY_MD, "| 10.726 | -9.9 | 0.909 | PASS | PASS |", "| 9.726 | -9.9 | 0.909 | PASS | FAIL |")
        self.rejects(r"GBW summary .*27/27 pass.* disagrees with its own tables \(FAIL, 26/27 pass")

    def test_cell_flag_contradicting_its_value_rejected(self):
        self.edit(GAIN_STUDY_MD, "| 10.726 | -9.9 | 0.909 | PASS | PASS |", "| 9.726 | -9.9 | 0.909 | PASS | PASS |")
        self.rejects(r"GBW cell ss / 125 C / 2.97 V, RZ best, CC worst reads 9.726 MHz but is marked 'PASS'")

    def test_header_count_disagreeing_rejected(self):
        self.edit(GAIN_STUDY_MD, "GBW >= 10 MHz: **PASS** -- passes at 27/27 study cells (fails at 0/27)",
                  "GBW >= 10 MHz: **PASS** -- passes at 26/27 study cells (fails at 1/27)")
        self.rejects(r"GBW summary .* disagrees with its own tables")

    def test_ssp_summary_disagreeing_rejected(self):
        self.edit(SSP_STUDY_MD, "worst 14.25 V/us at ss / 125 C / 2.97 V, RZ best, CC worst",
                  "worst 14.6 V/us at ss / 125 C / 2.97 V, RZ best, CC worst")
        self.rejects(r"Slew rate .* summary .* disagrees with its own tables")

    def test_ssp_worst_cell_misnamed_rejected(self):
        self.edit(SSP_STUDY_MD, "worst 14.25 V/us at ss / 125 C / 2.97 V, RZ best, CC worst",
                  "worst 14.25 V/us at ss / 125 C / 2.97 V, RZ best, CC best")
        self.rejects(r"Slew rate .* summary .* disagrees with its own tables")

    # ---- malformed / missing ----
    def test_missing_study_rejected(self):
        (self.root / SSP_STUDY_MD).unlink()
        self.rejects(r"supplementary slew-swing-power-passive-corners: selected record is missing")

    def test_duplicate_cell_rejected(self):
        self.edit(GAIN_STUDY_MD, "| worst | worst | 79.16 |", "| best | best | 79.16 |")
        self.rejects(r"duplicate cell RZ best, CC best under '### fs / 125 C / 2.97 V'")

    def test_missing_cell_rejected(self):
        self.edit(SSP_STUDY_MD, "| worst | worst | 2.893 | -0.0 | PASS |\n", "")
        self.rejects(r"'### Output swing -- typical / 27 C / 3.30 V .*' is missing 1 of 9 RZ x CC cells")

    def test_malformed_cell_rejected(self):
        self.edit(GAIN_STUDY_MD, "| best | best | 64.47 |", "| best | best | 64.4x |")
        self.rejects(r"malformed value '64.4x'")

    def test_unknown_level_rejected(self):
        self.edit(GAIN_STUDY_MD, "| worst | worst | 79.16 |", "| worst | slow | 79.16 |")
        self.rejects(r"malformed RZ x CC row")

    def test_missing_point_table_rejected(self):
        p = self.root / GAIN_STUDY_MD
        t = p.read_text()
        a, b = t.index("### typical / 27 C / 3.30 V"), t.index("## Sensitivity")
        p.write_text(t[:a] + t[b:])
        self.rejects(r"no results table for study point typical / 27 C / 3.30 V")

    def test_missing_header_line_rejected(self):
        self.edit(GAIN_STUDY_MD, "  - GBW >= 10 MHz: **PASS**", "  - GBW at least 10 MHz: **PASS**")
        self.rejects(r"no 'GBW' verdict line")

    # ---- selection / provenance ----
    def test_stale_or_mixed_dut_rejected(self):
        self.edit(SSP_STUDY_MD, "33b58dac62c747de979b33423bb54148cab3eb334fd9fab6051b7ed99226e41b", "0" * 64)
        self.rejects(r"side study measures DUT 0000000000000000, the selected records 33b58dac62c747de")

    def test_stale_dut_without_primary_selection_rejected(self):
        self.edit(SSP_STUDY_MD, "33b58dac62c747de979b33423bb54148cab3eb334fd9fab6051b7ed99226e41b", "0" * 64)
        m = self.sup(**{self.GKEY: None})
        m["experiments"] = {}
        self.rejects(r"stale DUT: supplementary slew-swing-power-passive-corners", m)
        st = self.build(m, archival=True)["supplementary"][self.SKEY]
        self.assertEqual(st["dut_check"], {"matches_selected_records": None, "matches_current_netlist": None})

    def test_grid_record_as_study_rejected(self):
        self.rejects(r"is not a 'gain/GBW/PM passive-corner study' record",
                     self.sup(**{self.GKEY: "sim/gain-gbw-pm/records/20261010-020141-1e51d1c.md"}))

    def test_study_from_other_experiment_dir_rejected(self):
        self.rejects(r"is not a record under sim/slew-swing-power/records",
                     self.sup(**{self.SKEY: GAIN_STUDY_MD}))

    def test_superseded_study_rejected(self):
        self.rejects(r"superseded by 20261009-234014-55b400c",
                     self.sup(**{self.GKEY: "sim/gain-gbw-pm/records/20261009-233341-95dfc2a.md"}))

    def test_unknown_study_key_rejected(self):
        p = self.root / "sel.json"
        m = manifest()
        m["supplementary"]["noise-passive-corners"] = "x.md"
        p.write_text(json.dumps(m))
        with self.assertRaisesRegex(cr.ReportError, r"unknown supplementary study"):
            cr.load_manifest(p)

    def test_study_bound_must_be_the_ratified_bound(self):
        # internally consistent study, judged against a bound other than the ratified >= 10 V/us
        self.edit(SSP_STUDY_MD, "vs ratified >= 10 V/us", "vs ratified >= 12 V/us")
        self.edit(SSP_STUDY_MD, "(bound >= 10 V/us)", "(bound >= 12 V/us)", count=3)
        self.rejects(r"study bound '>= 12 V/us' for Slew rate .* is not the current ratified bound")

    def test_stale_fingerprint_follows_policy_and_unknown_is_disclosed(self):
        h = cr._harness()
        cur = cr.current_measurement_inputs(self.root, "gain-gbw-pm")
        for inputs, want in ((cur, "current"), (dict(cur, analysis="changed-in-a-scratch-copy"), "stale")):
            with self.subTest(want=want):
                p = self.root / GAIN_STUDY_MD
                orig = p.read_text()
                text = orig.replace("- **Issue**:", "\n".join(h.fingerprint_header_lines(inputs, "test")) + "\n- **Issue**:", 1)
                p.write_text(text + "\n" + "\n".join(h.fingerprint_inputs_section(inputs, "x")))
                if want == "stale":
                    self.rejects(r"stale measurement configuration: supplementary gain-gbw-pm-passive-corners")
                    rep = self.build(archival=True)
                    self.assertTrue(any(l.startswith(f"supplementary {self.GKEY}: measurement configuration differs")
                                        for l in rep["limitations"]))
                else:
                    rep = self.build()
                self.assertEqual(rep["supplementary"][self.GKEY]["measurement_config"]["status"], want)
                p.write_text(orig)

    def test_latest_update_manifest_keeps_explicit_studies(self):
        import contextlib
        import io
        mp = self.root / "sel.json"
        mp.write_text(MANIFEST.read_text())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cr.main(["--root", str(self.root), "--manifest", str(mp), "--latest",
                                      "--update-manifest", "--stdout"]), 0)
        self.assertEqual(json.loads(mp.read_text()), json.loads(MANIFEST.read_text()))


class PsrrFullPassiveStudy(SupplementaryStudyTest):
    """Issue #173: the full 405-cell PSRR RZ x CC study (issue #155) is explicitly selected, hashed
    and re-derived from its retained curves as BOUND-FREE information attached to the PSRR row:
    no verdict while DR-6 is proposed, primary selection / graded counts / bounds unchanged."""

    KEY = "psrr-passive-corners-full"
    WORST_10K = "| PSRR+ 10 kHz | **61.09** | ss / 125 C / 2.97 V / RZ worst / CC worst |"
    CELL = "| typical / -40 C / 2.97 V / RZ typical / CC best | 86.11 | 66.32 | 104.83 | 104.64 | +0.897 | +0.032 |"
    BINDING_DAT = f"{PSRR_STUDY_TWIN}/ss__r-worst__c-worst_125c_2.97v.psrr.dat"  # the tracked copy (issue #240)
    PARTITIONS = PSRR_PLAN
    PARTITIONS_MANIFEST = PSRR_MANIFEST

    # ---- positive: selected, hashed, displayed ----
    def test_explicitly_selected_beside_the_unchanged_primary_record(self):
        sel = json.loads(MANIFEST.read_text())
        self.assertEqual(sel["supplementary"][self.KEY], PSRR_STUDY_MD)
        self.assertEqual(sel["experiments"]["psrr"], PSRR_MD)  # the 45-point primary (issue #240 re-pin)
        self.assertNotIn(PSRR_STUDY_MD, json.dumps(sel["experiments"]))

    def test_hashed_population_and_retained_evidence(self):
        st = self.build()["supplementary"][self.KEY]
        self.assertFalse(st["graded"])
        self.assertTrue(st["bound_free"])
        self.assertIsNone(st["verdict"])
        self.assertEqual(st["rows"], ["psrr"])
        self.assertEqual(st["sha256"], hashlib.sha256((REPO / PSRR_STUDY_MD).read_bytes()).hexdigest())
        self.assertEqual(st["dut_check"], {"matches_selected_records": True, "matches_current_netlist": True})
        self.assertEqual(st["measurement_config"]["status"], "current")
        self.assertEqual((st["scope"]["cells"], len(st["scope"]["points"]), st["scope"]["full_pvt_cross_product"]),
                         (405, 45, True))
        self.assertEqual(st["population"], {"cells": 405, "typical_passive_cells": 45, "non_typical_cells": 360,
                                            "excitations": ["dm", "vdd", "vss"]})
        rv = st["retained_evidence"]
        # issue #240: the cited directory holds no bytes in git; the record declares the run's curves
        # byte-identical to tracked ones, and those are what the figures are re-derived from
        self.assertEqual((rv["path"], rv["psrr_dat_files"]), (PSRR_STUDY_DIR, 405))
        self.assertEqual((rv["pinned_by"], rv["read_from"]), ("tracked byte-identical copy", PSRR_STUDY_TWIN))
        self.assertNotIn("manifest", rv)
        # independent recomputation of the aggregate hash over every retained curve
        names = sorted(p.name for p in (REPO / PSRR_STUDY_TWIN).glob("*.psrr.dat"))
        self.assertEqual(len(names), 405)
        listing = {n: f"{hashlib.sha256((REPO / PSRR_STUDY_TWIN / n).read_bytes()).hexdigest()}  {n}\n" for n in names}
        order = [f"{m}__r-{r}__c-{c}_{t}c_{v}v.psrr.dat" for m in ("typical", "ff", "ss", "fs", "sf")
                 for t in ("-40", "27", "125") for v in ("2.97", "3.30", "3.63")
                 for r in ("typical", "best", "worst") for c in ("typical", "best", "worst")]
        self.assertEqual(rv["sha256"], hashlib.sha256("".join(listing[n] for n in order).encode()).hexdigest())
        # the partition plan is the one store-only input of the selection: verified against its
        # manifest entry (operator ruling on #240, option a), never against a same-named file
        pa = rv["partitions"]
        self.assertEqual((pa["path"], pa["excitations"]), (self.PARTITIONS, {"dm": 405, "vdd": 405, "vss": 405}))
        self.assertEqual((pa["pinned_by"], pa["manifest"]), (cr.PIN_MANIFEST, self.PARTITIONS_MANIFEST))
        self.assertNotIn("read_from", pa)
        doc = json.loads((REPO / self.PARTITIONS_MANIFEST).read_text())
        (entry,) = [e for e in doc["entries"] if e["name"] == self.PARTITIONS]
        self.assertEqual(pa["sha256"], entry["sha256"])
        self.assertTrue(entry["uri"].endswith(entry["sha256"]))
        self.assertFalse((REPO / self.PARTITIONS).exists())

    def test_both_rails_both_frequencies_binding_cells_and_deltas(self):
        f = self.build()["supplementary"][self.KEY]["figures"]
        self.assertEqual(list(f), ["PSRR+ 1 kHz", "PSRR+ 10 kHz", "PSRR- 1 kHz", "PSRR- 10 kHz"])
        cell = lambda c: (c["value"], c["point"], c["rz"], c["cc"])
        self.assertEqual(cell(f["PSRR+ 10 kHz"]["worst"]), ("61.09", "ss / 125 C / 2.97 V", "worst", "worst"))
        self.assertEqual(cell(f["PSRR+ 1 kHz"]["worst"]), ("81.02", "ss / 125 C / 2.97 V", "worst", "worst"))
        self.assertEqual(cell(f["PSRR- 1 kHz"]["worst"]), ("101.01", "ss / -40 C / 2.97 V", "best", "worst"))
        self.assertEqual(cell(f["PSRR- 10 kHz"]["worst"]), ("100.88", "ss / -40 C / 2.97 V", "best", "worst"))
        self.assertEqual(cell(f["PSRR- 10 kHz"]["best"]), ("116.24", "ff / 125 C / 3.30 V", "best", "best"))
        p10 = f["PSRR+ 10 kHz"]
        self.assertEqual(p10["typical_passive_worst"], {"value": "61.90", "cells": 45, "primary_record_worst": "61.90"})
        self.assertEqual(p10["passive_shift_of_worst"], "-0.81")
        d = p10["delta_vs_typical"]
        self.assertEqual((d["cells"], d["max_abs"]), (360, "0.899"))
        self.assertEqual(cell(d["most_negative"]), ("-0.815", "ff / 125 C / 3.63 V", "worst", "worst"))
        self.assertEqual(cell(d["most_positive"]), ("+0.899", "ff / 125 C / 3.63 V", "best", "best"))
        self.assertEqual(f["PSRR- 1 kHz"]["delta_vs_typical"]["most_negative"]["value"], "-0.625")
        for fig in f.values():  # no bound, no verdict, no pass counts
            for k in ("bound_text", "bound_value", "verdict", "verdict_in_record", "pass", "fail", "failing_cells"):
                self.assertNotIn(k, fig)

    def test_no_verdict_and_graded_counts_and_bounds_unchanged(self):
        with_s, without = self.build(), self.build(self.without())
        self.assertEqual(with_s["summary"], without["summary"])
        for a, b in zip(with_s["rows"], without["rows"]):
            for k in ("status", "verdict", "points_pass", "points_total", "worst", "worst_corner", "coverage",
                      "spec_bound", "source", "figures"):
                self.assertEqual(a[k], b[k], (a["key"], k))
        r = rows_by_key(with_s)["psrr"]
        self.assertEqual((r["status"], r["verdict"], r["points_total"]), ("proposed-not-graded", None, None))
        self.assertEqual(r["coverage"]["points"], 45)
        self.assertEqual(r["source"]["record_id"], PSRR_REC)
        note = next(l for l in r["limitations"] if PSRR_STUDY_REC in l)
        self.assertIn("no verdict", note)
        self.assertIn("PSRR+ 10 kHz worst 61.09 dB at ss / 125 C / 2.97 V, RZ worst, CC worst", note)
        self.assertNotIn(PSRR_STUDY_REC, " ".join(rows_by_key(with_s)["cmrr"]["limitations"]))
        md = cr.render_md(with_s)
        sec = md.split(f"### {self.KEY}", 1)[1].split("\n### ", 1)[0]
        self.assertIsNone(re.search(r"\b(PASS|FAIL)\b", sec.replace("PASS/FAIL verdict", "")), sec)
        self.assertIn("| PSRR+ 10 kHz | 61.09 | ss / 125 C / 2.97 V / RZ worst / CC worst |", sec)
        for frag in ("bias-generator supply sensitivity is excluded", "no RZ/CC mismatch and no layout parasitics",
                     "matched devices", "in the artifact store, pinned by `"):
            self.assertIn(frag, sec)
        self.assertRegex(sec, r"client-versus-fleet provenance: fleet runner klt [0-9.]+ vs client klt")
        # the plan's store-only pin and the curves' tracked copies are disclosed where they are used
        self.assertIn(f"`{self.PARTITIONS}` (in the artifact store, pinned by `{self.PARTITIONS_MANIFEST}`)", sec)
        self.assertIn(f"read from the tracked byte-identical copies under [`{PSRR_STUDY_TWIN}`]", sec)
        self.assertNotIn(PSRR_STUDY_REC, cr.render_md(without))

    def test_evidence_sidecar_lists_the_study_ungraded(self):
        ev = json.loads(cr.render_evidence(cr.render_json(self.build())))
        s = ev["report_supplementary"][self.KEY]
        self.assertEqual((s["graded"], s["bound_free"], s["verdict"], s["cells"], s["path"]),
                         (False, True, None, 405, PSRR_STUDY_MD))
        self.assertEqual(s["worst_db"], {"PSRR+ 1 kHz": "81.02", "PSRR+ 10 kHz": "61.09", "PSRR- 1 kHz": "101.01",
                                         "PSRR- 10 kHz": "100.88"})
        ev0 = json.loads(cr.render_evidence(cr.render_json(self.build(self.without()))))
        self.assertEqual(ev["report_summary"], ev0["report_summary"])
        self.assertNotIn(self.KEY, ev0["report_supplementary"])

    def test_ratified_psrr_row_has_no_grader(self):
        self.edit("spec/target-spec.md", "≥ 50 dB each at 10 kHz [DR-6] — proposed, not ratified**",
                  "≥ 50 dB each at 10 kHz [DR-6]**")
        self.rejects(r"no longer tags it 'proposed, not ratified'; this report has no grader")

    # ---- population: missing / duplicate / unexpected cells ----
    def test_missing_cell_rejected(self):
        self.edit(PSRR_STUDY_MD, self.CELL, "")
        self.rejects(r"'## All 405 cells' is missing 1 of 405 cells \(first: typical / -40 C / 2.97 V / RZ typical / CC best\)")

    def test_duplicate_cell_rejected(self):
        self.edit(PSRR_STUDY_MD, self.CELL, self.CELL.replace("CC best", "CC typical"))
        self.rejects(r"duplicate cell typical / -40 C / 2.97 V / RZ typical / CC typical")

    def test_unexpected_cell_rejected(self):
        self.edit(PSRR_STUDY_MD, self.CELL, self.CELL.replace("2.97 V", "2.50 V"))
        self.rejects(r"unexpected cell typical / -40 C / 2.50 V / RZ typical / CC best")

    def test_unknown_level_or_corner_rejected(self):
        self.edit(PSRR_STUDY_MD, self.CELL, self.CELL.replace("CC best", "CC slow"))
        self.rejects(r"malformed cell identity")

    def test_missing_retained_curve_rejected(self):
        (self.root / self.BINDING_DAT).unlink()
        self.rejects(r"retained per-cell curve is missing: .*ss__r-worst__c-worst_125c_2.97v.psrr.dat")

    def test_partition_union_must_be_exact(self):
        # the plan present at its cited path (a host that fetched the stored bytes): checked itself
        def drop(d):
            d["plan"]["vss"][2]["cells"].pop(0)
        self.stage_plan(drop)
        self.rejects(r"'vss' partitions are not exactly the 405-cell population \(0 overlapping, 0 unexpected, 1 missing")

        def duplicate(d):
            d["plan"]["vss"][2]["cells"].append(d["plan"]["vss"][0]["cells"][0])
        self.stage_plan(duplicate)
        self.rejects(r"'vss' partitions are not exactly the 405-cell population \(1 overlapping")

        def no_plan(d):
            d["plan"].pop("vdd")
        self.stage_plan(no_plan)
        self.rejects(r"partitions\.json has no 'vdd' partition plan")

    def test_store_only_plan_is_pinned_by_its_manifest_entry(self):
        # issue #240, operator ruling option a: in a clean checkout the plan's bytes are absent, so
        # the report verifies the artifact manifest entry that pins them and checks the record's own
        # coverage lines instead of the plan, and says so
        self.assertFalse((self.root / self.PARTITIONS).exists())
        st = self.build()["supplementary"][self.KEY]
        pa = st["retained_evidence"]["partitions"]
        self.assertEqual((pa["pinned_by"], pa["manifest"], pa["excitations"]),
                         (cr.PIN_MANIFEST, self.PARTITIONS_MANIFEST, {"dm": 405, "vdd": 405, "vss": 405}))
        self.assertTrue(any("its membership is re-read only where the stored bytes are present" in l
                            for l in st["limitations"]))
        # the cited path without its manifest entry, its bytes or a declared twin is missing evidence
        (self.root / self.PARTITIONS_MANIFEST).unlink()
        self.rejects(r"retained partition membership is missing: " + re.escape(self.PARTITIONS))
        # a malformed manifest entry is refused, never skipped
        mp = self.root / self.PARTITIONS_MANIFEST
        shutil.copy(REPO / self.PARTITIONS_MANIFEST, mp)
        d = json.loads(mp.read_text())
        (e,) = [e for e in d["entries"] if e["name"] == self.PARTITIONS]
        e["sha256"] = "not-a-sha"
        e["uri"] = "artifact:evidence/x/not-a-sha"
        mp.write_text(json.dumps(d))
        self.rejects(r"the entry naming " + re.escape(self.PARTITIONS) + r" is not a well-formed evidence pin")
        # no manifest at all
        mp.unlink()
        self.rejects(r"retained partition membership is missing: " + re.escape(self.PARTITIONS))

    def test_store_only_plan_present_but_not_the_stored_bytes_rejected(self):
        # bytes at the cited path that do not hash to the manifest's pin are not the stored object
        p = self.root / self.PARTITIONS
        p.parent.mkdir(parents=True)
        shutil.copy(REPO / PSRR_STUDY_TWIN / "partitions.json", p)
        self.rejects(r"hashes to 62d7faf7457c0b29 but its artifact manifest entry "
                     r"\(manifests/artifacts/psrr-20261018-220353-119ceb4\.manifest\.json\) pins e294782624b2bd14: "
                     r"these are not the stored bytes")

    def test_plan_manifest_must_agree_with_the_record(self):
        mp = self.root / self.PARTITIONS_MANIFEST
        doc = json.loads(mp.read_text())
        plan = next(e for e in doc["entries"] if e["name"] == self.PARTITIONS)
        plan.update(artifact_entry(self.PARTITIONS, (REPO / PSRR_STUDY_TWIN / "partitions.json").read_bytes()))
        mp.write_text(json.dumps(doc))
        self.rejects(r"artifact manifest entry for .*partitions\.json .*disagrees with the selected record")

    def test_missing_plan_manifest_cannot_use_the_older_plan(self):
        shutil.copy(REPO / PSRR_STUDY_TWIN / "partitions.json", self.root / PSRR_STUDY_TWIN)
        (self.root / self.PARTITIONS_MANIFEST).unlink()
        self.rejects(r"partitions\.json \(the record lists it as stored, but its artifact manifest entry is missing\)",
                     require_retained=True)

    def test_reads_the_manifest_once_per_build(self):
        manifest_path = self.root / self.PARTITIONS_MANIFEST
        read_text = Path.read_text
        reads = []

        def count_reads(path, *args, **kwargs):
            if path == manifest_path:
                reads.append(path)
            return read_text(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", count_reads):
            self.build()
            self.assertEqual(len(reads), 1)
            self.build()
            self.assertEqual(len(reads), 2)

    def test_manifest_pinned_plan_requires_one_exact_coverage_claim_per_excitation(self):
        line = ("- **`vdd` coverage**: 5 partitions (typical: 81, ff: 81, ss: 81, fs: 81, sf: 81) "
                "-> union 405 cells, 0 overlapping, 0 missing (exactly the 405-cell population).")
        partial = line.replace("405 cells, 0 overlapping, 0 missing", "404 cells, 0 overlapping, 1 missing")
        vss = line.replace("`vdd`", "`vss`")
        cases = (
            (line, partial, r"'vdd' coverage line states union 404 cells, 0 overlapping, 1 missing "
                            r"\(expected 405 cells, 0 overlapping, 0 missing\)"),
            (line, line + "\n" + partial, r"duplicate 'vdd' coverage line"),
            (line.replace("`vdd`", "`dm`"), "", r"'dm' coverage line is missing"),
            (vss, vss.replace("0 overlapping", "1 overlapping"),
             r"'vss' coverage line states union 405 cells, 1 overlapping, 0 missing"),
        )

        self.stage_plan()
        record = self.root / PSRR_STUDY_MD
        original = record.read_text()
        for fetched in (True, False):
            if not fetched:
                (self.root / self.PARTITIONS).unlink()
            for old, new, error in cases:
                with self.subTest(fetched=fetched, error=error):
                    self.assertEqual(original.count(old), 1)
                    record.write_text(original.replace(old, new))
                    self.rejects(error, require_retained=fetched)

    def test_require_retained_refuses_the_store_only_plan(self):
        # a host that holds the stored bytes asks for the full re-derivation; without them the
        # request is refused rather than silently downgraded
        self.assertFalse((self.root / self.PARTITIONS).parent.exists())
        command = (f"mkdir -p {Path(self.PARTITIONS).parent} && "
                   f"klt artifact get '{self.PARTITIONS_MANIFEST}#{self.PARTITIONS}' -o {self.PARTITIONS}")
        self.rejects(r"partitions\.json is pinned by manifests/artifacts/psrr-20261018-220353-119ceb4\.manifest\.json "
                     r"but its bytes are not in this checkout and --require-retained was given \(fetch it with "
                     + re.escape(f"`{command}`)"), require_retained=True)
        # The fetched plan retains its manifest pin and satisfies the full check.
        self.stage_plan()
        pa = self.build(require_retained=True)["supplementary"][self.KEY]["retained_evidence"]["partitions"]
        self.assertEqual((pa["pinned_by"], pa["excitations"]), (rc.PIN_MANIFEST, {"dm": 405, "vdd": 405, "vss": 405}))
        self.assertEqual(pa["manifest"], self.PARTITIONS_MANIFEST)

    # ---- nonfinite / disagreeing values ----
    def test_nonfinite_table_value_rejected(self):
        self.edit(PSRR_STUDY_MD, self.CELL, self.CELL.replace("| 66.32 |", "| nan |"))
        self.rejects(r"malformed or nonfinite value 'nan'")

    def test_lower_bound_table_value_rejected(self):
        self.edit(PSRR_STUDY_MD, self.CELL, self.CELL.replace("| 66.32 |", "| >= 66.32 |"))
        self.rejects(r"malformed or nonfinite value '>= 66.32'")

    def test_nonfinite_retained_value_rejected(self):
        p = self.root / self.BINDING_DAT
        lines = p.read_text().splitlines()
        i = next(i for i, l in enumerate(lines) if l.startswith("1.00000000e+03"))
        lines[i] = " ".join(lines[i].split()[:4] + ["nan"] + lines[i].split()[5:])
        p.write_text("\n".join(lines) + "\n")
        self.rejects(r"ss__r-worst__c-worst_125c_2.97v.psrr.dat: nonfinite value at 1000 Hz")

    def test_tampered_retained_curve_rejected(self):
        p = self.root / self.BINDING_DAT
        lines = p.read_text().splitlines()
        i = next(i for i, l in enumerate(lines) if l.startswith("1.00000000e+04"))
        c = lines[i].split()
        c[4] = f"{float(c[4]) + 0.5:.8e}"
        lines[i] = " ".join(c)
        p.write_text("\n".join(lines) + "\n")
        self.rejects(r"PSRR\+ 10 kHz of ss / 125 C / 2.97 V / RZ worst / CC worst states 61.09 dB but the retained "
                     r"curves give 61.5876")

    # ---- contradictory extrema vs the rounded header claims ----
    def test_misnamed_binding_cell_rejected(self):
        self.edit(PSRR_STUDY_MD, self.WORST_10K, self.WORST_10K.replace("RZ worst / CC worst", "RZ typical / CC typical"))
        self.rejects(r"PSRR\+ 10 kHz worst names ss / 125 C / 2.97 V / RZ typical / CC typical but the retained curves "
                     r"put it at ss / 125 C / 2.97 V / RZ worst / CC worst .*contradictory extremum")

    def test_wrong_worst_value_rejected(self):
        self.edit(PSRR_STUDY_MD, self.WORST_10K, self.WORST_10K.replace("**61.09**", "**61.19**"))
        self.rejects(r"PSRR\+ 10 kHz worst states 61.19 dB but the retained curves give 61.0876")

    def test_contradictory_delta_extreme_rejected(self):
        row = "| PSRR- 1 kHz | -0.625 | typical / 125 C / 3.63 V / RZ worst / CC worst |"
        self.edit(PSRR_STUDY_MD, row, row.replace("RZ worst / CC worst", "RZ best / CC worst"))
        self.rejects(r"PSRR- 1 kHz most negative delta names .*RZ best / CC worst.*contradictory extremum")

    def test_wrong_typical_passive_worst_rejected(self):
        self.edit(PSRR_STUDY_MD, "| 66.77 | ff / -40 C / 3.63 V / RZ best / CC best | 61.90 | -0.81 |",
                  "| 66.77 | ff / -40 C / 3.63 V / RZ best / CC best | 62.90 | -0.81 |")
        self.rejects(r"PSRR\+ 10 kHz worst over the typical-passive cells states 62.90 dB")

    def test_disagreement_with_the_primary_record_rejected(self):
        self.edit(PSRR_MD, "| 10 kHz | **61.90** |", "| 10 kHz | **61.95** |")
        self.rejects(r"PSRR\+ 10 kHz worst over the typical-passive cells \(61.8991 dB\) disagrees with the selected "
                     r"PSRR grid record \(61.95 dB\)")

    def test_missing_or_duplicate_figure_row_rejected(self):
        self.edit(PSRR_STUDY_MD, self.WORST_10K, self.WORST_10K.replace("PSRR+ 10 kHz", "PSRR+ 1 kHz"))
        self.rejects(r"duplicate figure 'PSRR\+ 1 kHz'")

    def test_record_claiming_a_verdict_rejected(self):
        self.edit(PSRR_STUDY_MD, "- **Status**: measured, **no pass or fail verdict**.", "- **Status**: **PASS**.")
        self.rejects(r"does not state 'measured, \*\*no pass or fail verdict\*\*'")

    def test_missing_limitation_statement_rejected(self):
        self.edit(PSRR_STUDY_MD, "**bias-generator supply sensitivity is excluded**", "bias handled")
        self.rejects(r"does not state its limitation '\*\*bias-generator supply sensitivity is excluded\*\*'")

    # ---- DUT and measurement-configuration freshness ----
    def test_wrong_dut_rejected(self):
        self.edit(PSRR_STUDY_MD, "33b58dac62c747de979b33423bb54148cab3eb334fd9fab6051b7ed99226e41b", "0" * 64)
        self.rejects(rf"supplementary psrr-passive-corners-full:{PSRR_STUDY_REC}: the side study measures DUT "
                     r"0000000000000000, the selected records 33b58dac62c747de")

    def test_stale_dut_without_primary_selection_rejected(self):
        self.edit(PSRR_STUDY_MD, "33b58dac62c747de979b33423bb54148cab3eb334fd9fab6051b7ed99226e41b", "0" * 64)
        m = {"experiments": {}, "supplementary": {self.KEY: PSRR_STUDY_MD}}
        self.rejects(r"stale DUT: supplementary psrr-passive-corners-full", m)

    def test_stale_passive_section_map_rejected_and_archival_discloses(self):
        # the passive factors / sections are fingerprinted (issue #155): a changed map stales ONLY this study
        self.edit("sim/passive_corners.py", 'RES_FACTOR = {"typical": 1.0, "best": 0.8, "worst": 1.2}',
                  'RES_FACTOR = {"typical": 1.0, "best": 0.85, "worst": 1.2}')
        self.rejects(rf"stale measurement configuration: supplementary psrr-passive-corners-full:{PSRR_STUDY_REC} "
                     r"was measured .*passive_study\.rz\.best\.factor")
        rep = self.build(archival=True)
        self.assertEqual(rep["supplementary"][self.KEY]["measurement_config"]["status"], "stale")
        self.assertTrue(any(l.startswith(f"supplementary {self.KEY}: measurement configuration differs")
                            for l in rep["limitations"]))
        self.assertEqual(rep["sources"]["psrr"]["measurement_config"]["status"], "current")  # primary unaffected

    def test_stale_bench_rejected(self):
        self.edit("sim/psrr/testbench/tb_psrr.spice", "CL vout 0 2p", "CL vout 0 3p")
        self.rejects(r"stale measurement configuration")
        self.rejects(r"stale measurement configuration: supplementary psrr-passive-corners-full:.*bench",
                     {"experiments": {}, "supplementary": {self.KEY: PSRR_STUDY_MD}})
        mc = self.build(archival=True)["supplementary"][self.KEY]["measurement_config"]
        self.assertEqual(mc["status"], "stale")
        self.assertIn("bench", mc["differs"])

    def test_tampered_fingerprint_inputs_rejected(self):
        self.edit(PSRR_STUDY_MD, '"cells":405,"levels"', '"cells":404,"levels"')
        self.rejects(r"retained measurement-fingerprint inputs hash to .* \(record altered or corrupt\)")

    def test_historical_artifacts_untouched_by_generation(self):
        # the record, the tracked curves it declares byte-identical, and the manifest that pins its plan
        paths = [self.root / PSRR_STUDY_MD, self.root / self.PARTITIONS_MANIFEST,
                 *(self.root / PSRR_STUDY_TWIN).glob("*.psrr.dat")]
        self.assertEqual(len(paths), 407)
        before = {p: p.read_bytes() for p in paths}
        cr.render_md(self.build())
        self.assertEqual(before, {p: p.read_bytes() for p in before})


class StepExtractionHelpers(unittest.TestCase):
    """Issue #198: the offline re-derivation helpers on synthetic waveforms (no record needed):
    invalid paths return None (never a fast settle), not-settled stays `math.inf`, and the
    drift rule hides nothing inside the reference window."""

    TSTOP, RISE, FALL, SB, RW = 1.1e-6, 100e-9, 600e-9, 10e-9, 50e-9
    P = {"step_v": 0.1, "rise_t": RISE, "fall_t": FALL, "tstop": TSTOP, "sample_before": SB,
         "ref_window": RW, "settle_bands": [0.01, 0.001], "mono_tol": 0.001, "drift_frac": 0.1}

    def wave(self, tau=15e-9, amp=0.1, fall_amp=None):
        """Ideal first-order follower: vi steps `amp` about 1.6 V at RISE and back at FALL;
        vo tracks it with time constant `tau` (`fall_amp` overrides the falling excursion)."""
        fall_amp = -amp if fall_amp is None else fall_amp
        r, f = self.RISE, self.FALL
        t = [k * 1e-9 for k in range(1101)]

        def vo(x):
            if x < r:
                return 1.6 - amp / 2
            if x < f:
                return 1.6 + amp / 2 - amp * math.exp(-(x - r) / tau)
            return 1.6 + amp / 2 + fall_amp * (1 - math.exp(-(x - f) / tau))

        def vi(x):
            return 1.6 - amp / 2 if (x < r or x >= f) else 1.6 + amp / 2
        return t, [vo(x) for x in t], [vi(x) for x in t]

    def edge(self, t, vo, vi, name="fall"):
        n, e0, e1, d = next(e for e in cr._STEP_EDGES if e[0] == name)
        return cr._step_edge(t, vo, vi, self.P[e0], self.P[e1] if e1 else None, d, self.P)

    def test_ideal_first_order_response_settles_monotonically(self):
        e = self.edge(*self.wave())
        self.assertTrue(e["monotonic"])
        for b in self.P["settle_bands"]:
            self.assertLess(e["ts"][b], math.inf)
        self.assertAlmostEqual(e["overshoot_pct"], 0.0, places=9)

    def test_output_not_at_the_input_before_the_edge_is_invalid(self):
        t, vo, vi = self.wave()
        e = self.edge(t, [v - 0.05 for v in vo], vi)  # dead amplifier: output 50 mV off pre-edge
        self.assertIsNone(e)

    def test_output_never_reaching_the_input_is_invalid(self):
        t, vo, vi = self.wave(fall_amp=0.1)  # falling edge drives the output AWAY from the input
        self.assertIsNone(self.edge(t, vo, vi))

    def test_wrong_step_size_is_invalid(self):
        t, vo, vi = self.wave(amp=0.05)  # 50 mV step: outside the required 100 mV +-20 %
        self.assertIsNone(self.edge(t, vo, vi))

    def test_still_outside_the_band_in_the_reference_window_is_not_settled(self):
        t, vo, vi = self.wave(tau=200e-9)  # tau = 200 ns: far from settled inside the 500 ns window
        e = self.edge(t, vo, vi)
        self.assertEqual(e["ts"][0.001], math.inf)

    def test_slow_tail_in_the_reference_window_is_not_settled(self):
        # settles visually, then drifts by > DRIFT_FRAC * band across the reference window
        t, vo, vi = self.wave()

        def drift(tt):
            return -3e-5 * max(0.0, (tt - 1.0e-6) / 1.0e-7)  # -30 uV across the last 100 ns
        vo = [v + drift(x) for v, x in zip(vo, t)]
        e = self.edge(t, vo, vi)
        self.assertEqual(e["ts"][0.001], math.inf)  # 0.03 % drift > 0.1 x 0.1 % band
        self.assertLess(e["ts"][0.01], math.inf)    # 1 % band tolerates the small drift

    def test_ringing_beyond_the_monotonic_tolerance_flags_non_monotonic(self):
        t, vo, vi = self.wave()

        def ring(tt):
            return 8e-3 * math.exp(-(tt - self.RISE) / 40e-9) * math.sin(2 * math.pi * (tt - self.RISE) / 60e-9) \
                if tt >= self.RISE else 0.0
        vo = [v + ring(x) for v, x in zip(vo, t)]
        e = self.edge(t, vo, vi, "rise")
        self.assertFalse(e["monotonic"])
        self.assertGreater(e["overshoot_pct"], 0.0)


class StepResponseFollowerStudy(SupplementaryStudyTest):
    """Issue #198: the follower step-response record is explicitly selected, hashed and
    re-derived offline from its retained per-point transients as UNGRADED evidence with no
    spec row at all: primary selection / ratified counts / verdicts unchanged, not-settled
    results explicit, pre-retune DUT and changed configuration rejected."""

    KEY = "step-response-follower"

    def not_settled_root(self):
        """A consistent record+evidence pair whose worst result is NOT SETTLED: +200 uV held on
        vout inside the falling edge's reference window of one point, with the record's rounded
        table, summary line and worst-points table repaired to what the mutated transient shows."""
        p = self.root / STEP_FIX_DAT
        lines = p.read_text().splitlines()
        out = []
        for ln in lines:
            if not ln.startswith("#") and ln.strip():
                c = ln.split()
                if float(c[0]) >= 1.06e-6:
                    c[1] = f"{float(c[1]) + 2.0e-4:.10e}"
                    ln = " ".join(c)
            out.append(ln)
        p.write_text("\n".join(out) + "\n")
        self.edit(STEP_MD,
                  "| `typical` | 27 | 3.30 | 0.00 / 0.00 | 0.00 | 44.6 / 41.9 | 67.2 / 64.0 | yes | 17.1 / 15.4 | 77.60 | 16.403 | |",
                  "| `typical` | 27 | 3.30 | 0.00 / 0.16 | 0.00 | 44.6 / not settled | 67.2 / not settled | no | 17.1 / 15.3 | 77.60 | 16.403 | |")
        self.edit(STEP_MD,
                  "worst 1 % settling **47.1 ns** at sf / -40 C / 2.97 V; worst 0.1 % settling **72.2 ns** at "
                  "sf / -40 C / 2.97 V; monotonic at 33/45 valid points.",
                  "worst 1 % settling **not settled** at typical / 27 C / 3.30 V; worst 0.1 % settling "
                  "**not settled** at typical / 27 C / 3.30 V; monotonic at 32/45 valid points.")
        self.edit(STEP_MD, "| Settling to 1 % (worse edge) | 47.1 ns | sf / -40 C / 2.97 V |",
                  "| Settling to 1 % (worse edge) | not settled (1 point not settled) | typical / 27 C / 3.30 V |")
        self.edit(STEP_MD, "| Settling to 0.1 % (worse edge) | 72.2 ns | sf / -40 C / 2.97 V |",
                  "| Settling to 0.1 % (worse edge) | not settled (1 point not settled) | typical / 27 C / 3.30 V |")
        self.edit(STEP_MD,
                  "| Non-monotonic points | 12/45 | typical / 125 C / 2.97 V, typical / 125 C / 3.30 V, "
                  "typical / 125 C / 3.63 V, ff / -40 C / 2.97 V, ff / -40 C / 3.30 V, ff / -40 C / 3.63 V ... |",
                  "| Non-monotonic points | 13/45 | typical / 27 C / 3.30 V, typical / 125 C / 2.97 V, "
                  "typical / 125 C / 3.30 V, typical / 125 C / 3.63 V, ff / -40 C / 2.97 V, ff / -40 C / 3.30 V ... |")

    # ---- positive: selected, hashed, displayed ----
    def test_explicitly_selected_beside_the_unchanged_primary_records(self):
        sel = json.loads(MANIFEST.read_text())
        self.assertEqual(sel["supplementary"][self.KEY], STEP_MD)
        self.assertNotIn(STEP_MD, json.dumps(sel["experiments"]))
        self.assertEqual(sel["experiments"]["gain-gbw-pm"], f"{GAIN}{GAIN_REC}.md")

    def test_hashed_population_and_retained_evidence(self):
        st = self.build()["supplementary"][self.KEY]
        self.assertFalse(st["graded"])
        self.assertTrue(st["bound_free"])
        self.assertIsNone(st["verdict"])
        self.assertEqual(st["rows"], [])
        self.assertIn("no spec row", st["grading"])
        self.assertEqual(st["sha256"], hashlib.sha256((REPO / STEP_MD).read_bytes()).hexdigest())
        self.assertEqual(st["dut_check"], {"matches_selected_records": True, "matches_current_netlist": True})
        self.assertEqual(st["measurement_config"]["status"], "current")
        self.assertEqual((st["scope"]["cells"], len(st["scope"]["points"]), st["scope"]["full_pvt_cross_product"]),
                         (45, 45, True))
        self.assertEqual(st["population"], {"points": 45, "valid": 45, "invalid": 0, "monotonic": 33,
                                            "not_settled": {"1 %": 0, "0.1 %": 0}, "edges_per_point": ["rise", "fall"]})
        rv = st["retained_evidence"]
        # issue #240: the cited directory holds no bytes in git; the record declares the run's transients
        # byte-identical to tracked ones, and those are what the figures are re-derived from
        self.assertEqual((rv["path"], rv["dat_files"]), (STEP_DIR, 45))
        self.assertEqual((rv["pinned_by"], rv["read_from"]), ("tracked byte-identical copy", STEP_TWIN))
        names = [f"{m}_{t}c_{v}v.dat" for m in ("typical", "ff", "ss", "fs", "sf")
                 for t in ("-40", "27", "125") for v in ("2.97", "3.30", "3.63")]
        listing = "".join(f"{hashlib.sha256((REPO / STEP_TWIN / n).read_bytes()).hexdigest()}  {n}\n" for n in names)
        self.assertEqual(rv["sha256"], hashlib.sha256(listing.encode()).hexdigest())

    def test_figures_match_the_record_and_the_evidence(self):
        f = self.build()["supplementary"][self.KEY]["figures"]
        self.assertEqual(list(f), ["Overshoot (worse edge)", "Overshoot rising edge", "Overshoot falling edge",
                                   "Settling to 1 % (worse edge)", "Settling to 0.1 % (worse edge)",
                                   "Monotonicity", "Validity"])
        self.assertEqual((f["Overshoot (worse edge)"]["value"], f["Overshoot (worse edge)"]["point"]),
                         ("0.90", "fs / 125 C / 2.97 V"))
        self.assertEqual(f["Overshoot (worse edge)"]["range"], ["0.00", "0.90"])
        self.assertEqual((f["Overshoot rising edge"]["value"], f["Overshoot rising edge"]["point"]),
                         ("0.12", "ss / 125 C / 2.97 V"))
        self.assertEqual((f["Overshoot falling edge"]["value"], f["Overshoot falling edge"]["point"]),
                         ("0.90", "fs / 125 C / 2.97 V"))
        s1 = f["Settling to 1 % (worse edge)"]
        self.assertEqual((s1["value"], s1["point"]), ("47.1", "sf / -40 C / 2.97 V"))
        self.assertEqual(s1["not_settled"]["count"], 0)
        s2 = f["Settling to 0.1 % (worse edge)"]
        self.assertEqual((s2["value"], s2["point"]), ("72.2", "sf / -40 C / 2.97 V"))
        self.assertEqual(f["Monotonicity"], {"unit": "points", "non_monotonic": 12, "of_valid": 45,
                                             "points": ["typical / 125 C / 2.97 V", "typical / 125 C / 3.30 V",
                                                        "typical / 125 C / 3.63 V", "ff / -40 C / 2.97 V",
                                                        "ff / -40 C / 3.30 V", "ff / -40 C / 3.63 V"],
                                             "list_complete": False})
        self.assertEqual(f["Validity"], {"unit": "points", "invalid": 0, "of": 45})
        for k in ("bound_text", "verdict", "pass", "fail"):
            for fig in f.values():
                self.assertNotIn(k, fig)

    def test_no_verdict_and_graded_counts_and_bounds_unchanged(self):
        with_s, without = self.build(), self.build(self.without())
        self.assertEqual(with_s["summary"], without["summary"])
        for a, b in zip(with_s["rows"], without["rows"]):
            for k in ("status", "verdict", "points_pass", "points_total", "worst", "worst_corner", "coverage",
                      "spec_bound", "source", "figures"):
                self.assertEqual(a[k], b[k], (a["key"], k))
        self.assertEqual(with_s["rows"], without["rows"])
        md = cr.render_md(with_s)
        sec = md.split(f"### {self.KEY}", 1)[1].split("\n### ", 1)[0]
        self.assertIsNone(re.search(r"\b(PASS|FAIL)\b", sec.replace("PASS/FAIL verdict", "")), sec)
        self.assertIn("| Overshoot (worse edge) | 0.90 % of the realised step (range 0.00 .. 0.90) | fs / 125 C / 2.97 V |", sec)
        self.assertIn("| Settling to 0.1 % (worse edge) | 72.2 ns from the input edge | sf / -40 C / 2.97 V |", sec)
        self.assertIn("| Monotonicity | 12/45 valid points non-monotonic | - |", sec)
        st = with_s["supplementary"][self.KEY]["figures"]["Monotonicity"]
        self.assertIn("| Monotonicity -- non-monotonic points | first 6 of 12 listed | "
                      + "; ".join(st["points"]) + " |", sec)
        self.assertIn("no settling or overshoot row", sec)
        self.assertNotIn(STEP_REC, cr.render_md(without))
        self.assertTrue(any(l == f"no supplementary study selected for {self.KEY}: its ungraded observations "
                                "are not shown" for l in without["limitations"]))

    def test_evidence_sidecar_lists_the_study_ungraded(self):
        ev = json.loads(cr.render_evidence(cr.render_json(self.build())))
        s = ev["report_supplementary"][self.KEY]
        st = self.build()["supplementary"][self.KEY]
        self.assertEqual((s["graded"], s["bound_free"], s["verdict"], s["cells"], s["path"], s["rows"]),
                         (False, True, None, 45, STEP_MD, []))
        self.assertEqual(s["retained_evidence_sha256"], st["retained_evidence"]["sha256"])
        self.assertEqual(s["worst"], {"Overshoot (worse edge)": "0.90", "Overshoot rising edge": "0.12",
                                      "Overshoot falling edge": "0.90", "Settling to 1 % (worse edge)": "47.1",
                                      "Settling to 0.1 % (worse edge)": "72.2"})
        ev0 = json.loads(cr.render_evidence(cr.render_json(self.build(self.without()))))
        self.assertEqual(ev["report_summary"], ev0["report_summary"])
        self.assertNotIn(self.KEY, ev0["report_supplementary"])

    # ---- population: missing / duplicate / unexpected points ----
    def test_missing_point_rejected(self):
        self.edit(STEP_MD, "| `typical` | 27 | 3.30 | 0.00 / 0.00 | 0.00 | 44.6 / 41.9 | 67.2 / 64.0 | yes | "
                           "17.1 / 15.4 | 77.60 | 16.403 | |", "")
        self.rejects(r"'All 45 points' is missing 1 of 45 points \(first: typical / 27 C / 3\.30 V\)")

    def test_duplicate_point_rejected(self):
        self.edit(STEP_MD, "| `typical` | 27 | 3.63 | 0.00 / 0.00", "| `typical` | 27 | 3.30 | 0.00 / 0.00")
        self.rejects(r"duplicate point typical / 27 C / 3\.30 V under 'All 45 points'")

    def test_unexpected_point_rejected(self):
        self.edit(STEP_MD, "| `typical` | 27 | 3.30 | 0.00 / 0.00", "| `typical` | 27 | 2.50 | 0.00 / 0.00")
        self.rejects(r"unexpected point typical / 27 C / 2\.50 V under 'All 45 points'")

    # ---- header corner-matrix prose vs the fingerprinted population ----
    def test_header_corner_matrix_disagreeing_rejected(self):
        self.edit(STEP_MD, "  - Temperature: -40 C, 27 C, 125 C\n", "  - Temperature: -40 C, 27 C, 150 C\n")
        self.rejects(r"the header's corner-matrix line disagrees with the retained fingerprint population")

    def test_header_corner_matrix_vdd_disagreeing_rejected(self):
        self.edit(STEP_MD, "  - Supply VDD: 2.97 V, 3.30 V, 3.63 V (", "  - Supply VDD: 2.97 V, 3.30 V (")
        self.rejects(r"the header's corner-matrix line disagrees with the retained fingerprint population")

    def test_header_corner_matrix_line_missing_rejected(self):
        self.edit(STEP_MD, "  - Supply VDD: 2.97 V", "  - Supplies: 2.97 V")
        self.rejects(r"corner-matrix line disagrees .* \(a Process / Temperature / Supply VDD line is missing\)")

    # ---- rounded claims vs the retained evidence ----
    def test_summary_worst_value_disagreeing_rejected(self):
        self.edit(STEP_MD, "worst overshoot **0.90 %**", "worst overshoot **0.99 %**")
        self.rejects(r"the summary's worst overshoot states 0\.99 but the retained transients give 0\.90249")

    def test_summary_worst_settling_disagreeing_rejected(self):
        self.edit(STEP_MD, "worst 1 % settling **47.1 ns** at sf / -40 C / 2.97 V",
                  "worst 1 % settling **44.1 ns** at sf / -40 C / 2.97 V")
        self.rejects(r"the summary's worst settling to 1 % states 44\.1 but the retained transients give 47\.05")

    def test_summary_monotonic_count_disagreeing_rejected(self):
        self.edit(STEP_MD, "monotonic at 33/45 valid points", "monotonic at 40/45 valid points")
        self.rejects(r"Result summary states monotonic at 40/45 valid points but the retained transients give 33/45")

    def test_table_cell_disagreeing_with_evidence_rejected(self):
        self.edit(STEP_MD, "| `sf` | -40 | 2.97 | 0.00 / 0.00 | 0.00 | 47.1 / 45.1 | 72.2 / 70.5 | yes |",
                  "| `sf` | -40 | 2.97 | 0.00 / 0.00 | 0.00 | 48.1 / 45.1 | 72.2 / 70.5 | yes |")
        self.rejects(r"settling to 1\.0% of sf / -40 C / 2\.97 V states 48\.1 but the retained transients "
                     r"give 47\.05")

    def test_monotonic_flag_flip_rejected(self):
        self.edit(STEP_MD, "| `typical` | -40 | 2.97 | 0.00 / 0.00 | 0.00 | 45.8 / 43.4 | 70.2 / 68.3 | yes |",
                  "| `typical` | -40 | 2.97 | 0.00 / 0.00 | 0.00 | 45.8 / 43.4 | 70.2 / 68.3 | no |")
        self.rejects(r"monotonic flag of typical / -40 C / 2\.97 V states 'no' but the retained transients give 'yes'")

    def test_claiming_not_settled_when_the_evidence_settles_rejected(self):
        self.edit(STEP_MD, "| `typical` | -40 | 2.97 | 0.00 / 0.00 | 0.00 | 45.8 / 43.4 | 70.2 / 68.3 | yes |",
                  "| `typical` | -40 | 2.97 | 0.00 / 0.00 | 0.00 | 45.8 / 43.4 | not settled / 68.3 | yes |")
        self.rejects(r"settling to 0\.1% of typical / -40 C / 2\.97 V states 'not settled' but the retained "
                     r"transients give 70\.245")

    def test_missing_retained_transient_rejected(self):
        (self.root / f"{STEP_TWIN}/fs_125c_2.97v.dat").unlink()  # the tracked copy the record declares
        self.rejects(r"retained per-point transient is missing: " + re.escape(f"{STEP_DIR}/fs_125c_2.97v.dat")
                     + r" \(declared byte-identical to the tracked same-named files of "
                     + re.escape(Path(STEP_TWIN).name) + r", which are not in the checkout\)")

    def test_tampered_retained_transient_rejected(self):
        p = self.root / f"{STEP_TWIN}/fs_125c_2.97v.dat"
        lines = p.read_text().splitlines()
        i = next(i for i, l in enumerate(lines) if l and not l.startswith("#") and float(l.split()[0]) > 3.0e-7)
        c = lines[i].split()
        c[1] = f"{float(c[1]) + 5e-3:.10e}"
        lines[i] = " ".join(c)
        p.write_text("\n".join(lines) + "\n")
        self.rejects(r"rising overshoot of fs / 125 C / 2\.97 V states 0\.09 but the retained transients "
                     r"give 5\.00")

    # ---- a consistent not-settled record: explicit, never zero or omitted ----
    def test_not_settled_result_stays_explicit(self):
        self.not_settled_root()
        st = self.build()["supplementary"][self.KEY]
        self.assertEqual(st["population"]["monotonic"], 32)
        for band, ts in (("Settling to 1 % (worse edge)", "47.1"), ("Settling to 0.1 % (worse edge)", "72.2")):
            f = st["figures"][band]
            self.assertEqual((f["value"], f["point"]), ("not settled", "typical / 27 C / 3.30 V"))
            self.assertEqual((f["not_settled"]["count"], f["not_settled"]["points"]),
                             (1, ["typical / 27 C / 3.30 V"]))
            # the not-settled result is a named status, never zero or omitted
            self.assertIn("not settled", f["value"])
        md = cr.render_md(self.build())
        self.assertIn("| Settling to 1 % (worse edge) | not settled (1 point not settled) | typical / 27 C / 3.30 V |", md)
        self.assertIn("not settled within the edge window", md)
        ev = json.loads(cr.render_evidence(cr.render_json(self.build())))
        self.assertEqual(ev["report_supplementary"][self.KEY]["worst"]["Settling to 1 % (worse edge)"], "not settled")

    # ---- freshness: --check covers the step section and its sidecar entry ----
    def test_check_mode_covers_the_section_and_sidecar(self):
        mp = self.root / "m.json"
        mp.write_text(json.dumps(manifest()))
        args = ["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o")]
        self.assertEqual(cr.main(args), 0)
        self.assertEqual(cr.main(args + ["--check"]), 0)
        out = self.root / "o"
        md, ev = out / f"{cr.OUT_NAME}.md", out / f"{cr.OUT_NAME}.evidence.json"
        self.assertIn(f"### {self.KEY}", md.read_text())
        self.assertIn(self.KEY, json.loads(ev.read_text())["report_supplementary"])
        good = {p: p.read_bytes() for p in (md, ev)}
        # a hand-edited step section or sidecar entry is stale
        md.write_text(md.read_text().replace("72.2 ns from the input edge", "70.0 ns from the input edge"))
        self.assertEqual(cr.main(args + ["--check"]), 1)
        md.write_bytes(good[md])
        ev.write_text(ev.read_text().replace('"72.2"', '"70.0"'))
        self.assertEqual(cr.main(args + ["--check"]), 1)
        ev.write_bytes(good[ev])
        self.assertEqual(cr.main(args + ["--check"]), 0)
        # consistently changed retained evidence (record + transient) makes the committed bundle stale
        self.not_settled_root()
        self.assertEqual(cr.main(args + ["--check"]), 1)
        self.assertEqual(cr.main(args), 0)
        self.assertEqual(cr.main(args + ["--check"]), 0)
        # deselecting the study makes the committed bundle stale too
        mp.write_text(json.dumps(self.without()))
        self.assertEqual(cr.main(args + ["--check"]), 1)

    # ---- invalid points: counted and excluded, never a value or a fast settle ----
    def truncate_fixture(self):
        """Cut the fixture point's retained transient short of TSTOP (the runner's INVALID rule)."""
        p = self.root / STEP_FIX_DAT
        p.write_text("\n".join(ln for ln in p.read_text().splitlines()
                               if ln.startswith("#") or not ln.strip() or float(ln.split()[0]) < 1.0e-6) + "\n")

    def test_invalid_point_counted_and_excluded(self):
        self.truncate_fixture()
        self.edit(STEP_MD,
                  "| `typical` | 27 | 3.30 | 0.00 / 0.00 | 0.00 | 44.6 / 41.9 | 67.2 / 64.0 | yes | 17.1 / 15.4 | 77.60 | 16.403 | |",
                  "| `typical` | 27 | 3.30 | n/a | n/a | n/a | n/a | n/a | n/a | 77.60 | 16.403 | INVALID: transient ends "
                  "early |")
        self.edit(STEP_MD, "45/45 points measured validly (0 invalid)", "44/45 points measured validly (1 invalid)")
        self.edit(STEP_MD, "monotonic at 33/45 valid points", "monotonic at 32/44 valid points")
        self.edit(STEP_MD, "| Non-monotonic points | 12/45 |", "| Non-monotonic points | 12/44 |")
        st = self.build()["supplementary"][self.KEY]
        self.assertEqual(st["population"], {"points": 45, "valid": 44, "invalid": 1, "monotonic": 32,
                                            "not_settled": {"1 %": 0, "0.1 %": 0}, "edges_per_point": ["rise", "fall"]})
        self.assertEqual(st["figures"]["Validity"], {"unit": "points", "invalid": 1, "of": 45})
        self.assertEqual(st["figures"]["Settling to 0.1 % (worse edge)"]["value"], "72.2")  # worst unchanged
        self.assertIn("| Validity | 1/45 points invalid | - |", cr.render_md(self.build()))

    def test_invalid_evidence_behind_a_valid_row_rejected(self):
        self.truncate_fixture()
        self.rejects(r"typical / 27 C / 3\.30 V is INVALID in the retained transients \(transient ends at .* before "
                     r"1\.1e-06 s\) but the table reports values")

    # ---- DUT identity and measurement-configuration freshness ----
    def test_pre_retune_selection_fails_dut_validation(self):
        rel = f"{STEP}/records/{STEP_PRE_RETUNE_REC}.md"
        self.rejects(r"supplementary step-response-follower:20261010-082214-a2cc91f: the side study measures DUT "
                     r"81fbd914f8254a49, the selected records 33b58dac62c747de",
                     {**manifest(), "supplementary": {self.KEY: rel}})
        self.rejects(r"stale DUT: supplementary step-response-follower",
                     {"experiments": {}, "supplementary": {self.KEY: rel}})

    def test_changed_step_configuration_fails_fingerprint_validation(self):
        self.edit(f"{STEP}/testbench/tb_step.spice", "CL vout 0 2p", "CL vout 0 3p")
        self.rejects(rf"stale measurement configuration: supplementary step-response-follower:{STEP_REC} "
                     r"was measured with a different bench/analysis configuration than the current one "
                     r"\(changed bench\)")
        rep = self.build(archival=True)
        self.assertEqual(rep["supplementary"][self.KEY]["measurement_config"]["status"], "stale")
        self.assertTrue(any(l.startswith(f"supplementary {self.KEY}: measurement configuration differs")
                            for l in rep["limitations"]))
        self.assertEqual(rep["sources"]["gain-gbw-pm"]["measurement_config"]["status"], "current")  # primary unaffected

    def test_tampered_fingerprint_inputs_rejected(self):
        self.edit(STEP_MD, '"settle_bands":[0.01,0.001]', '"settle_bands":[0.01,0.002]')
        self.rejects(r"retained measurement-fingerprint inputs hash to .* \(record altered or corrupt\)")

    # ---- generation never touches the historical evidence ----
    def test_historical_artifacts_untouched_by_generation(self):
        # the record and every tracked transient it declares byte-identical (issue #240), not the
        # empty cited directory a clean checkout holds
        paths = {self.root / STEP_MD, self.root / STEP_FIX_DAT, *(self.root / STEP_TWIN).glob("*.dat")}
        self.assertEqual(len(paths), 46)
        before = {p: p.read_bytes() for p in paths}
        cr.render_md(self.build())
        self.assertEqual(before, {p: p.read_bytes() for p in before})


class RetainedEvidencePins(unittest.TestCase):
    """Issue #240 (operator ruling 2026-12-06, option a): how a record's retained evidence is
    located and what pins it. CI stays offline and run bytes stay out of git (issue #271): bytes
    in the checkout are re-derived, a file that is only in the artifact store is verified against
    its manifest sha256 entry. Unit level: a tiny synthetic tree, no committed records."""

    RID = "20261018-220353-119ceb4"
    OTHER = "20261018-152838-0579f26"
    REL = f"sim/psrr/corners/{RID}/samples.csv"
    TRACKED = f"sim/psrr/corners/{OTHER}/samples.csv"
    MANIFEST = f"manifests/artifacts/psrr-{RID}.manifest.json"
    BYTES = b"a,b\n1,2\n"

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.root = Path(self._t.name)

    def put(self, rel, data=b""):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def entry(self, name=None, data=BYTES, **over):
        sha = hashlib.sha256(data).hexdigest()
        return {"name": name or self.REL, "sha256": sha, "size": len(data), "kind": "evidence",
                "producer": {"tool": "klt"}, "uri": f"artifact:evidence/x/{sha}", **over}

    def manifest(self, entries, version=1):
        self.put(self.MANIFEST, json.dumps({"schema_version": version, "entries": entries}).encode())

    def missing(self, rx, twins=None):
        with self.assertRaisesRegex(cr.ReportError, rx):
            rc.resolve_retained(self.root, self.REL, "lbl", twins)

    # ---- the three pins ----

    def test_committed_bytes(self):
        self.put(self.REL, self.BYTES)
        pin = rc.resolve_retained(self.root, self.REL, "lbl")
        self.assertEqual((pin.pinned_by, pin.present, pin.manifest, pin.read_from, pin.path),
                         (rc.PIN_COMMITTED, True, None, None, self.root / self.REL))
        self.assertEqual(pin.sha256, hashlib.sha256(self.BYTES).hexdigest())
        self.assertEqual(pin.report(), {"pinned_by": "committed bytes"})

    def test_store_only_file_is_pinned_by_its_manifest_entry(self):
        self.manifest([self.entry(), self.entry(f"sim/psrr/corners/{self.RID}/klt-report.json", b"{}")])
        pin = rc.resolve_retained(self.root, self.REL, "lbl")
        self.assertEqual((pin.pinned_by, pin.present, pin.path, pin.manifest),
                         (rc.PIN_MANIFEST, False, None, self.MANIFEST))
        self.assertEqual(pin.sha256, hashlib.sha256(self.BYTES).hexdigest())
        self.assertEqual(pin.report(), {"pinned_by": "artifact manifest", "manifest": self.MANIFEST})
        # a same-named file of another run is never substituted for a stored object
        self.put(self.TRACKED, b"other run\n")
        pin = rc.resolve_retained(self.root, self.REL, "lbl", {"exact": {}, "runs": [self.OTHER]})
        self.assertEqual((pin.pinned_by, pin.present, pin.read_from), (rc.PIN_MANIFEST, False, None))

    def test_fetched_stored_bytes_are_checked_against_their_pin_and_read(self):
        self.manifest([self.entry()])
        self.put(self.REL, self.BYTES)
        pin = rc.resolve_retained(self.root, self.REL, "lbl")
        self.assertEqual((pin.pinned_by, pin.present, pin.manifest), (rc.PIN_MANIFEST, True, self.MANIFEST))
        self.assertEqual(pin.path, self.root / self.REL)
        # ... and bytes at the cited path that are not the stored object are refused
        self.put(self.REL, b"tampered\n")
        self.missing(r"hashes to [0-9a-f]{16} but its artifact manifest entry \(manifests/artifacts/psrr-"
                     r"20261018-220353-119ceb4\.manifest\.json\) pins [0-9a-f]{16}: these are not the stored bytes")

    def test_tracked_copy_declared_byte_identical(self):
        self.put(self.TRACKED, self.BYTES)
        sha = hashlib.sha256(self.BYTES).hexdigest()
        twins = {"exact": {self.REL: (self.TRACKED, sha)}, "runs": []}
        pin = rc.resolve_retained(self.root, self.REL, "lbl", twins)
        self.assertEqual((pin.pinned_by, pin.present, pin.read_from, pin.manifest),
                         (rc.PIN_TWIN, True, self.TRACKED, None))
        self.assertEqual(pin.report(), {"pinned_by": rc.PIN_TWIN, "read_from": self.TRACKED})
        self.assertEqual(pin.identity(1500, 5), {"path": self.REL, "sha256": sha, "samples": 1500, "points": 5,
                                                 "pinned_by": rc.PIN_TWIN, "read_from": self.TRACKED})
        self.put(self.REL, self.BYTES)
        local = rc.resolve_retained(self.root, self.REL, "lbl", twins)
        self.assertEqual(local.identity(1500, 5), pin.identity(1500, 5))
        self.assertEqual(local.path, self.root / self.TRACKED)
        # a count-only declaration names the runs whose same-named files are the tracked copies;
        # the first run that holds the file is read, and no hash is declared for it
        twins = {"exact": {}, "runs": ["20261018-030154-517c6bb", self.OTHER]}
        pin = rc.resolve_retained(self.root, self.REL, "lbl", twins)
        self.assertEqual((pin.pinned_by, pin.read_from), (rc.PIN_TWIN, self.TRACKED))

    # ---- refusals ----

    def test_declared_hash_disagreement_rejected(self):
        self.put(self.TRACKED, self.BYTES)
        wrong = hashlib.sha256(b"something else").hexdigest()
        twins = {"exact": {self.REL: (self.TRACKED, wrong)}, "runs": []}
        with self.assertRaisesRegex(cr.ReportError, re.escape(self.TRACKED) + r" is declared byte-identical to "
                                     + re.escape(self.REL) + r" \(sha256 " + wrong[:16] + r"\) but hashes to"):
            rc.resolve_retained(self.root, self.REL, "lbl", twins)

    def test_declared_copy_missing_rejected(self):
        twins = {"exact": {self.REL: (self.TRACKED, "0" * 64)}, "runs": []}
        self.missing(re.escape(self.TRACKED) + r", which is not in the checkout", twins)
        twins = {"exact": {}, "runs": [self.OTHER]}
        self.missing(r"retained evidence is missing: " + re.escape(self.REL) + r" \(declared byte-identical to the "
                     r"tracked same-named files of " + self.OTHER + r", which are not in the checkout\)", twins)

    def test_no_pin_at_all_is_missing(self):
        self.missing(r"retained evidence is missing: " + re.escape(self.REL)
                     + r" \(not in the checkout, no tracked byte-identical copy declared, and no entry in "
                     r"manifests/artifacts/\)")
        with self.assertRaisesRegex(cr.ReportError, r"retained per-sample evidence is missing"):
            rc.retained_rows(self.root, self.REL, ("a",), "lbl")

    def test_malformed_manifest_rejected(self):
        self.put(self.MANIFEST, b"{not json")
        self.missing(r"is not valid JSON")
        self.manifest([self.entry()], version=2)
        self.missing(r"is not \{schema_version: 1, entries: \[\.\.\.\]\}")
        for bad in ({"sha256": "0" * 63}, {"size": 0}, {"size": True}, {"uri": "artifact:evidence/x/elsewhere"},
                    {"uri": 5}):
            with self.subTest(bad):
                self.manifest([self.entry(**bad)])
                self.missing(r"the entry naming " + re.escape(self.REL) + r" is not a well-formed evidence pin")
        # an entry for another file does not pin this one
        self.manifest([self.entry(f"sim/psrr/corners/{self.RID}/klt-report.json", b"{}")])
        self.assertEqual(rc.manifest_entry(self.root, self.REL), (self.root / self.MANIFEST, None))

    def test_only_corner_evidence_is_manifest_pinned(self):
        self.manifest([self.entry()])
        self.assertEqual(rc.manifest_entry(self.root, "design/netlist/opamp_two_stage.spice"), (None, None))
        self.assertEqual(rc.manifest_entry(self.root, f"sim/psrr/records/{self.RID}.md"), (None, None))

    # ---- the declarations a record makes ----

    def test_stored_twins_read_both_declaration_forms(self):
        sha = "a" * 64
        text = ("# rec\n\n## Stored evidence\n\n"
                f"| `sim/psrr/corners/{self.RID}/b.dat` | 12 | `{sha}` |\n"
                f"| `sim/psrr/corners/{self.RID}/samples.csv` | `{self.TRACKED}` | 12 | `{sha}` |\n"
                "| `sim/psrr/corners/x/other.csv` | `sim/psrr/corners/y/other.csv` | 3 | not-a-hash |\n\n"
                "### Byte-identical\n\n"
                f"`corners/{self.RID}/a.dat` (sha256 `{sha}`) is byte-identical to the tracked "
                f"`sim/psrr/corners/{self.OTHER}/a.dat`, so it is not stored again.\n\n"
                "417 further files of this run are byte-identical (same size and sha256) to files already "
                f"tracked in git (405 in {self.OTHER}, 12 in 20261018-030154-517c6bb) and are not duplicated in "
                "the store; they are not listed here.\n")
        tw = rc.stored_twins(text, "psrr")
        self.assertEqual(tw["stored"], {f"sim/psrr/corners/{self.RID}/b.dat": (sha, 12)})
        self.assertEqual(tw["exact"], {self.REL: (self.TRACKED, sha),
                                       f"sim/psrr/corners/{self.RID}/a.dat": (f"sim/psrr/corners/{self.OTHER}/a.dat", sha)})
        self.assertEqual(tw["runs"], [self.OTHER, "20261018-030154-517c6bb"])
        self.assertEqual(rc.stored_twins("# rec without the section\n", "psrr"), {"stored": {}, "exact": {}, "runs": []})

    def test_retained_figure_wording_follows_the_pin(self):
        rv = {"samples": 1500, "points": 5, "path": self.REL, "sha256": "c" * 64, "pinned_by": rc.PIN_MANIFEST,
              "manifest": self.MANIFEST}
        f = rc.retained_figure("mismatch per-point statistics", rv, " (information only)")
        self.assertEqual(f["label"], "mismatch per-point statistics pinned by the artifact manifest (re-derived only "
                                     "where the stored bytes are present) (information only)")
        self.assertEqual(f["value"], "1500 samples at 5 points as the record states them (" + self.REL
                         + ", sha256 " + "c" * 16 + ", pinned by " + self.MANIFEST + ")")
        rv = {**rv, "pinned_by": rc.PIN_TWIN, "read_from": self.TRACKED}
        del rv["manifest"]
        f = rc.retained_figure("per-point statistics", rv, noun="corners")
        self.assertEqual(f["label"], "per-point statistics re-derived from the retained samples")
        self.assertEqual(f["value"], "1500 samples at 5 corners agree with the record (" + self.REL + ", sha256 "
                         + "c" * 16 + "; read from " + self.TRACKED + ")")

    def test_retained_set_names_the_one_tracked_directory(self):
        def pin(pinned_by, read_from=None):
            return rc.Retained("x", "0" * 64, pinned_by, read_from=read_from)
        a = "sim/psrr/corners/r1/a.dat"
        self.assertEqual(rc.retained_set([pin(rc.PIN_TWIN, a), pin(rc.PIN_TWIN, "sim/psrr/corners/r1/b.dat")]),
                         {"pinned_by": rc.PIN_TWIN, "read_from": "sim/psrr/corners/r1"})
        self.assertEqual(rc.retained_set([pin(rc.PIN_TWIN, a), pin(rc.PIN_TWIN, "sim/psrr/corners/r2/b.dat")]),
                         {"pinned_by": rc.PIN_TWIN})
        self.assertEqual(rc.retained_set([pin(rc.PIN_COMMITTED)]), {"pinned_by": rc.PIN_COMMITTED})
        self.assertEqual(rc.retained_set([pin(rc.PIN_COMMITTED), pin(rc.PIN_TWIN, a)]), {"pinned_by": "mixed"})


class RetainedEvidenceReport(ScratchRootTest):
    """Issue #240 at report level: the inventory of retained evidence and its pins, a store-only
    per-sample file disclosed as manifest-pinned (never silently re-derived from another run's
    bytes), and `--require-retained` for a host that fetched the stored bytes."""

    PMC_MANIFEST = f"manifests/artifacts/psrr-mc-{PMC_REC}.manifest.json"
    PARTITIONS = f"{PSRR_STUDY_DIR}/partitions.json"

    def inventory(self, rep):
        inv = rep["retained_evidence"]
        self.assertEqual([e["path"] for e in inv], sorted(e["path"] for e in inv))
        return {e["path"]: e for e in inv}

    def test_inventory_lists_every_retained_file_with_its_pin(self):
        by = self.inventory(self.build())
        self.assertEqual(len(by), 8)
        self.assertEqual(by[CMC_CSV], {"path": CMC_CSV, "sha256": hashlib.sha256((REPO / CMC_CSV).read_bytes()).hexdigest(),
                                       "pinned_by": rc.PIN_COMMITTED})
        self.assertEqual(by[GMC_CSV]["pinned_by"], rc.PIN_COMMITTED)
        for cited, twin in ((ICMR_CSV, ICMR_TWIN), (PMC_CSV, PMC_TWIN), (OFF_GRID_CSV, OFF_GRID_TWIN),
                            (PSRR_STUDY_DIR, PSRR_STUDY_TWIN), (STEP_DIR, STEP_TWIN)):
            self.assertEqual((by[cited]["pinned_by"], by[cited]["read_from"]), (rc.PIN_TWIN, twin), cited)
            self.assertNotIn("manifest", by[cited])
        pa = by[self.PARTITIONS]
        self.assertEqual((pa["pinned_by"], pa["manifest"]), (rc.PIN_MANIFEST, f"manifests/artifacts/psrr-{PSRR_STUDY_REC}.manifest.json"))
        self.assertNotIn("read_from", pa)
        # every cross-check's own block is the inventory's entry for it
        rep = self.build()
        r = rows_by_key(rep)
        self.assertEqual(r["cmrr"]["cmrr_mc"]["retained_evidence"]["path"], CMC_CSV)
        self.assertEqual(r["psrr"]["psrr_mc"]["retained_evidence"]["read_from"], PMC_TWIN)
        self.assertEqual(r["gain"]["gain_gbw_pm_mc"]["retained_evidence"]["pinned_by"], rc.PIN_COMMITTED)
        self.assertEqual(r[cr.ICMR_ROW_KEY]["icmr"]["retained_evidence"]["pinned_by"], rc.PIN_TWIN)
        # the committed report carries exactly this inventory, and its Markdown the one-line summary
        committed = json.loads((REPO / cr.OUT_DIR_REL / f"{cr.OUT_NAME}.json").read_text())
        self.assertEqual(committed["retained_evidence"], rep["retained_evidence"])
        md = cr.render_md(rep)
        self.assertIn("- **Retained evidence** (how the cross-checked bytes are pinned): 8 entries: 1 artifact "
                      "manifest, 2 committed bytes, 5 tracked byte-identical copy. Bytes in the checkout are "
                      "re-derived and checked against their record; a file that is only in the artifact store is "
                      "verified against its manifests/artifacts/ manifest entry and disclosed where it is used "
                      "(--require-retained demands the full re-derivation once the stored bytes are fetched)", md)
        # nothing in the report resolves to a host path or names a tracked copy as the cited evidence
        self.assertNotIn(str(REPO), json.dumps(rep["retained_evidence"]))

    def store_only_psrr_mc_samples(self):
        """Make the selected psrr-mc record's samples.csv store-only: drop the tracked copy it
        declares byte-identical and that declaration, and pin the cited path in its manifest."""
        (self.root / PMC_TWIN).unlink()
        self.edit(PMC_MD, f"| `{PMC_CSV}` | `{PMC_TWIN}` | 1539795 | ", "| `x` | `y` | 0 | ")
        mp = self.root / self.PMC_MANIFEST
        d = json.loads(mp.read_text())
        data = (REPO / PMC_TWIN).read_bytes()
        d["entries"].append(artifact_entry(PMC_CSV, data))
        mp.write_text(json.dumps(d))
        return data

    def test_store_only_samples_are_pinned_not_rederived_and_disclosed(self):
        self.store_only_psrr_mc_samples()
        rep = self.build()
        rv = rows_by_key(rep)["psrr"]["psrr_mc"]["retained_evidence"]
        self.assertEqual((rv["path"], rv["samples"], rv["points"]), (PMC_CSV, 1500, 5))
        self.assertEqual((rv["pinned_by"], rv["manifest"]), (rc.PIN_MANIFEST, self.PMC_MANIFEST))
        self.assertNotIn("read_from", rv)
        fig = [f for f in rows_by_key(rep)["psrr"]["figures"] if "per-point statistics" in f["label"]]
        self.assertEqual([f["label"] for f in fig], ["mismatch per-point statistics pinned by the artifact manifest "
                                                     "(re-derived only where the stored bytes are present) "
                                                     "(information only)"])
        self.assertEqual(fig[0]["value"], "1500 samples at 5 points as the record states them (" + PMC_CSV
                         + ", sha256 " + rv["sha256"][:16] + ", pinned by " + self.PMC_MANIFEST + ")")
        # the record's statistics still stand on their own tables (nothing was re-derived from
        # another run's bytes), and the inventory and its summary line say so
        self.assertEqual(rows_by_key(rep)["psrr"]["psrr_mc"]["worst_per_figure"]["PSRR+ 10k"]["lin3"],
                         {"value": 63.59, "at": "ss / 27 C / 3.30 V"})
        by = self.inventory(rep)
        self.assertEqual((by[PMC_CSV]["pinned_by"], by[PMC_CSV]["manifest"]), (rc.PIN_MANIFEST, self.PMC_MANIFEST))
        md = cr.render_md(rep)
        self.assertIn("8 entries: 2 artifact manifest, 2 committed bytes, 4 tracked byte-identical copy", md)
        self.assertIn("- mismatch per-point statistics pinned by the artifact manifest (re-derived only where the "
                      "stored bytes are present) (information only): " + fig[0]["value"], md)
        self.assertNotIn("read from", fig[0]["value"])  # no tracked copy was read in its place
        # the committed report (all selected bytes present) is now stale against this scratch tree
        self.assertEqual(cr.main(["--root", str(self.root), "--check"]), 1)

    def test_require_retained_refuses_store_only_samples_and_passes_once_fetched(self):
        data = self.store_only_psrr_mc_samples()
        m = manifest()
        command = (f"mkdir -p {Path(PMC_CSV).parent} && "
                   f"klt artifact get '{self.PMC_MANIFEST}#{PMC_CSV}' -o {PMC_CSV}")
        fetched = self.root / PMC_CSV
        self.assertFalse(fetched.parent.exists())
        self.rejects(re.escape(f"--require-retained was given (fetch them with `{command}`)"),
                     m, require_retained=True)
        # the CLI refuses with exit 2 and publishes nothing
        mp = self.root / "m.json"
        mp.write_text(json.dumps(m))
        args = ["--root", str(self.root), "--manifest", str(mp), "--out-dir", str(self.root / "o"), "--require-retained"]
        self.assertEqual(cr.main(args), 2)
        self.assertFalse((self.root / "o").exists())
        # Execute the printed command with a local klt stub that requires an existing
        # destination parent, just as the pinned artifact-get command does.
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        klt = bin_dir / "klt"
        argv = ["artifact", "get", f"{self.PMC_MANIFEST}#{PMC_CSV}", "-o", PMC_CSV]
        klt.write_text(f"#!{sys.executable}\nimport sys\nfrom pathlib import Path\n"
                       f"assert sys.argv[1:] == {argv!r}\n"
                       f"Path(sys.argv[-1]).write_bytes(Path({str(REPO / PMC_TWIN)!r}).read_bytes())\n")
        klt.chmod(0o755)
        subprocess.run(command, shell=True, check=True, cwd=self.root,
                       env={**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual(fetched.read_bytes(), data)
        rep = self.build(m)
        rv = rows_by_key(rep)["psrr"]["psrr_mc"]["retained_evidence"]
        self.assertEqual((rv["pinned_by"], rv["samples"], rv["points"]), (rc.PIN_MANIFEST, 1500, 5))
        # ... but --require-retained demands every store-only file: the PSRR study's partition
        # plan is store-only too, so it still refuses until that is fetched as well
        self.rejects(r"partitions\.json is pinned by manifests/artifacts/psrr-" + PSRR_STUDY_REC
                     + r"\.manifest\.json but its bytes are not in this checkout and --require-retained was given",
                     m, require_retained=True)
        self.stage_plan()
        self.assertEqual(self.build(m, require_retained=True)["sources"]["psrr-mc"]["record_id"], PMC_REC)
        # ... while bytes that are not the stored object are refused before anything is read
        fetched.write_bytes(data + b"\n")
        self.rejects(r"hashes to [0-9a-f]{16} but its artifact manifest entry .* pins [0-9a-f]{16}: these are not the "
                     r"stored bytes", m)

    def test_fetched_bytes_do_not_change_the_report(self):
        # the report states the pin, not what this host happened to hold: a checkout with the
        # stored bytes fetched renders the same bundle as the clean checkout
        data = self.store_only_psrr_mc_samples()
        clean = cr.render_json(self.build())
        fetched = self.root / PMC_CSV
        fetched.parent.mkdir(parents=True)
        fetched.write_bytes(data)
        self.assertEqual(cr.render_json(self.build()), clean)
        # ... but the fetched bytes are still cross-checked: a record whose table disagrees with
        # them is refused
        self.edit(PMC_MD, "| typical / 27 C / 3.30 V | 300 | 101.09 | 3.35 | +1.80 | 94.79 | 95.43 | 97.11 | **94.78** | 91.04 |",
                  "| typical / 27 C / 3.30 V | 300 | 101.59 | 3.35 | +1.80 | 94.79 | 95.43 | 97.11 | **94.78** | 91.54 |")
        self.rejects(r"disagree\(s\) with the retained evidence .*samples\.csv")

    def test_direct_path_must_match_the_offset_twin_declaration(self):
        cited = self.root / OFF_GRID_CSV
        cited.parent.mkdir(parents=True)
        cited.write_bytes((REPO / OFF_GRID_TWIN).read_bytes() + b"\n")
        self.rejects(r"offset_samples\.csv hashes to .* but the record's byte-identical copy declaration pins")

    def test_local_copies_of_declared_traces_must_match_and_keep_their_citation(self):
        def bundle():
            rep = self.build()
            report_json = cr.render_json(rep)
            return cr.render_md(rep), report_json, cr.render_evidence(report_json)

        baseline = bundle()
        # Both selected studies name prior runs with byte-identical traces in a
        # count-only declaration. Copy two actual traces into their cited paths.
        traces = [
            (STEP_TWIN, STEP_DIR, "ff_-40c_2.97v.dat"),
            (PSRR_STUDY_TWIN, PSRR_STUDY_DIR, "ff__r-best__c-best_-40c_2.97v.psrr.dat"),
        ]
        for tracked, cited, name in traces:
            target = self.root / cited / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(self.root / tracked / name, target)
        self.assertEqual(bundle(), baseline)
        for tracked, cited, name in traces:
            with self.subTest(name=name):
                target = self.root / cited / name
                data = target.read_bytes()
                lines = data.decode().splitlines()
                cols = lines[1].split()
                cols[1] = f"{float(cols[1]) + 1e-6:.12e}"
                lines[1] = " ".join(cols)
                target.write_text("\n".join(lines) + "\n")
                self.rejects(re.escape(f"{cited}/{name}") + r" hashes to .* but its declared byte-identical "
                             r"copy .* hashes to")
                target.write_bytes(data)

    def test_offset_bundle_is_identical_after_fetching_samples(self):
        data = (REPO / OFF_GRID_TWIN).read_bytes()
        mp = self.root / f"manifests/artifacts/offset-mc-{OFF_GRID_REC}.manifest.json"
        doc = json.loads(mp.read_text())
        doc["entries"].append(artifact_entry(OFF_GRID_CSV, data))
        mp.write_text(json.dumps(doc))

        def bundle():
            rep = self.build()
            self.assertEqual(rep["offset_drift"]["seed_independence"], "unknown")
            self.assertEqual(rep["offset_drift"]["groups"][0]["points"][0]["mean_uv"], 31.0)
            report_json = cr.render_json(rep)
            return cr.render_md(rep), report_json, cr.render_evidence(report_json)

        offline = bundle()
        cited = self.root / OFF_GRID_CSV
        cited.parent.mkdir(parents=True)
        cited.write_bytes(data)
        self.assertEqual(bundle(), offline)

    def test_committed_offset_samples_with_and_without_seeds(self):
        selection = {"experiments": {"offset-mc": OFF_GRID_MD}}
        record = (self.root / OFF_GRID_MD).read_text()
        self.edit(OFF_GRID_MD, next(line for line in record.splitlines() if OFF_GRID_TWIN in line), "")
        cited = self.root / OFF_GRID_CSV
        cited.parent.mkdir(parents=True)
        shutil.copy(self.root / OFF_GRID_TWIN, cited)
        drift = self.build(selection)["offset_drift"]
        self.assertEqual(drift["input_pin"]["pinned_by"], rc.PIN_COMMITTED)
        self.assertEqual(drift["seed_independence"], "independent")
        self.edit(OFF_GRID_CSV, ",mismatch_seed,", ",unused,")
        without_seeds = self.build(selection)["offset_drift"]
        self.assertEqual(without_seeds["seed_independence"], "unknown")
        self.assertEqual(without_seeds["groups"], drift["groups"])

    def test_icmr_table_and_sample_checks_before_and_after_fetch(self):
        selection = {"experiments": {cr.ICMR_EXP: ICMR_MD}}
        data = (self.root / ICMR_TWIN).read_bytes()
        (self.root / ICMR_TWIN).unlink()
        entry = artifact_entry(ICMR_CSV, data)
        record = (self.root / ICMR_MD).read_text()
        twin_line = next(line for line in record.splitlines() if ICMR_TWIN in line)
        self.edit(ICMR_MD, twin_line, f"| `{ICMR_CSV}` | {len(data)} | `{entry['sha256']}` |")
        mp = self.root / f"manifests/artifacts/input-common-mode-{ICMR_REC}.manifest.json"
        doc = json.loads(mp.read_text())
        doc["entries"].append(entry)
        mp.write_text(json.dumps(doc))

        report = self.build(selection)
        report_json, md = cr.render_json(report), cr.render_md(report)
        row = rows_by_key(json.loads(report_json))[cr.ICMR_ROW_KEY]
        limitation = next(note for note in row["limitations"] if "per-point tables" in note)
        counts = next(f["value"] for f in row["figures"] if f["label"].startswith("(PVT point, VCM) samples"))
        self.assertIn("wherever the sample bytes are available", limitation)
        self.assertIn("6165", counts)
        self.assertIn("wherever the sample bytes are available", counts)
        self.assertIn(str(mp.relative_to(self.root)), counts)
        for statement in (limitation, counts):
            self.assertIn(statement, md)

        self.rejects(r"samples\.csv is pinned by .*--require-retained", selection, require_retained=True)
        cited = self.root / ICMR_CSV
        cited.parent.mkdir(parents=True)
        cited.write_bytes(data)
        fetched = self.build(selection, require_retained=True)
        self.assertEqual(cr.render_json(fetched), report_json)
        self.assertEqual(cr.render_md(fetched), md)

    def test_fetched_step_response_set_keeps_manifest_in_rendered_bundle(self):
        # Warm the cache with the same record and bytes from the tracked copies.
        self.assertEqual(self.inventory(self.build())[STEP_DIR]["pinned_by"], rc.PIN_TWIN)
        fetched = self.root / STEP_DIR
        fetched.mkdir(parents=True)
        manifest_rel = f"manifests/artifacts/step-response-{STEP_REC}.manifest.json"
        mp = self.root / manifest_rel
        doc = json.loads(mp.read_text()) if mp.exists() else {"schema_version": 1, "entries": []}
        for twin in (self.root / STEP_TWIN).glob("*.dat"):
            data = twin.read_bytes()
            (fetched / twin.name).write_bytes(data)
            doc["entries"].append(artifact_entry(f"{STEP_DIR}/{twin.name}", data))
        mp.write_text(json.dumps(doc))
        rep = self.build()
        self.assertEqual(self.inventory(rep)[STEP_DIR]["manifest"], manifest_rel)
        self.assertIn(f"`{STEP_DIR}` (in the artifact store, pinned by `{manifest_rel}`)", cr.render_md(rep))


class AtomicPublication(ScratchRootTest):
    """Issue #147: a failed candidate leaves the published bundle byte-identical."""

    def setUp(self):
        super().setUp()
        self.mp = self.root / "sel.json"
        self.mp.write_text(MANIFEST.read_text())
        self.out = self.root / "o"
        self.args = ["--root", str(self.root), "--manifest", str(self.mp), "--out-dir", str(self.out)]

    def run_main(self, extra):
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            return cr.main(self.args + extra), err.getvalue()

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*"))
                if p.is_file() and ("o" in p.relative_to(self.root).parts[:1] or p == self.mp)}

    def seed(self):
        self.assertEqual(self.run_main([])[0], 0)
        self.assertEqual(len(list(self.out.iterdir())), 3)

    def test_report_error_leaves_bundle_unchanged(self):
        self.seed()
        self.mp.write_text(json.dumps({"experiments": {}, "stale": True}))  # distinct pre-state
        before = self.snapshot()
        # a newer malformed record makes --latest select something that cannot build
        (self.root / "sim/gain-gbw-pm/records/99999999-000000-feedbee.md").write_text("not a record\n")
        rc, err = self.run_main(["--latest", "--update-manifest"])
        self.assertEqual(rc, 2, err)
        self.assertEqual(self.snapshot(), before)

    def test_missing_output_case_stays_missing(self):
        # no committed bundle yet: a failed refresh must not create any output
        before = self.snapshot()
        (self.root / "sim/gain-gbw-pm/records/99999999-000000-feedbee.md").write_text("not a record\n")
        rc, _ = self.run_main(["--latest", "--update-manifest"])
        self.assertEqual(rc, 2)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.snapshot(), before)

    def test_render_failure_publishes_nothing(self):
        self.seed()
        before = self.snapshot()
        orig = cr.render_json
        cr.render_json = lambda rep: (_ for _ in ()).throw(RuntimeError("render boom"))
        try:
            with self.assertRaises(RuntimeError):
                self.run_main(["--latest", "--update-manifest"])
        finally:
            cr.render_json = orig
        self.assertEqual(self.snapshot(), before)

    def test_staging_failure_publishes_nothing(self):
        self.seed()
        before = self.snapshot()
        orig = os.replace
        os.replace = lambda *a, **k: (_ for _ in ()).throw(OSError("replace boom"))
        try:
            with self.assertRaises(OSError):
                self.run_main(["--latest", "--update-manifest"])
        finally:
            os.replace = orig
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([p for p in self.root.rglob("*.tmp")], [])

    def test_success_publishes_selection_and_matching_bundle(self):
        old = json.loads(MANIFEST.read_text())
        old["experiments"] = {"cmrr": old["experiments"]["cmrr"]}  # stale partial selection, supplementary kept
        self.mp.write_text(json.dumps(old))
        rc, err = self.run_main(["--latest", "--update-manifest"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(self.mp.read_text()), json.loads(MANIFEST.read_text()))
        self.assertEqual(self.run_main(["--check"])[0], 0)  # bundle built from exactly the published selection
        self.assertEqual([p for p in self.root.rglob("*.tmp")], [])

    def test_check_with_update_manifest_writes_nothing(self):
        self.seed()
        self.mp.write_text(json.dumps({"experiments": {}}))
        before = self.snapshot()
        self.run_main(["--latest", "--update-manifest", "--check"])
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main(verbosity=1)
