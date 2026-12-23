#!/usr/bin/env python3
"""Host-init isolation tests for `design/check_dc_op.py` (issue #579).

`check_dc_op.py` prints the operating point `design/opamp_sizing.md` §7
quotes, so it has to print the same numbers on every host. Before it reads a
deck, ngspice sources a `.spiceinit` from the first of these it finds:
`$SPICE_USERINIT_DIR`, its working directory, `$HOME`. One holding
`set wnflag=1` moves the output-stage current of this schematic from 62.972
to 60.750 uA on the pinned PDK, because `wnflag` bins the MOS models by W/nf
instead of by the total W.

The tests run the committed command with that file in each of the three
places and require the printout to equal the printout with no file anywhere.
A control runs the same deck through ngspice the way a host would type it,
without the isolation, and requires the file to move the operating point
there, so a pass cannot come from an ineffective file or an ngspice that
ignores the setting.

Needs ngspice and the pinned gf180mcu PDK: eight local operating points, no
grid, nothing written into the repository.

    python3 design/test_check_dc_op.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim"))

from harness import PdkNotFound, find_pdk, skip_or_fail  # noqa: E402

CHECK = str(HERE / "check_dc_op.py")
INIT_TEXT = "set wnflag=1\n"
#: The directories ngspice searches for an init file, and the scratch
#: directory that stands in for each during a run.
LOCATIONS = {"HOME": "home", "working directory": "cwd", "SPICE_USERINIT_DIR": "userinit"}
#: The two binning settings differ by this much in the M6 / M7 current (uA).
SHIFT_UA = 1.0


def _host(root: Path, where: str | None) -> tuple[dict[str, Path], dict[str, str]]:
    """Fresh `HOME`, working and `SPICE_USERINIT_DIR` directories under `root`.

    `where` names the one that holds a `.spiceinit` with `set wnflag=1`; the
    environment is what a host with that file would hand to a command.
    """
    run_root = Path(tempfile.mkdtemp(dir=root))
    dirs = {name: run_root / sub for name, sub in LOCATIONS.items()}
    for d in dirs.values():
        d.mkdir()
    if where is not None:
        (dirs[where] / ".spiceinit").write_text(INIT_TEXT)
    env = dict(os.environ)
    env.pop("USERPROFILE", None)
    env["HOME"] = str(dirs["HOME"])
    env["SPICE_USERINIT_DIR"] = str(dirs["SPICE_USERINIT_DIR"])
    return dirs, env


def run_check(root: Path, pdk_dir: str, where: str | None = None, *args: str) -> subprocess.CompletedProcess:
    """`python3 check_dc_op.py *args` on a host whose `where` holds the init file."""
    dirs, env = _host(root, where)
    env["GF180_PDK_PATH"] = pdk_dir
    return subprocess.run(
        [sys.executable, CHECK, *args],
        cwd=dirs["working directory"],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def run_ngspice(root: Path, deck: Path, where: str) -> str:
    """`ngspice -b deck` on the same host, without `check_dc_op.py`'s isolation."""
    dirs, env = _host(root, where)
    proc = subprocess.run(
        ["ngspice", "-b", str(deck)],
        cwd=dirs["working directory"],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    return proc.stdout + proc.stderr


def table_id(printout: str, device: str) -> float:
    """ID (uA) of `device` from the device table of a `check_dc_op.py` printout."""
    m = re.search(rf"^\s+{device}\s+.*?(\S+)\s+(\d+\.\d+)\s", printout, re.MULTILINE)
    if not m:
        raise AssertionError(f"no device table row for {device}")
    return float(m.group(2))


def log_id(log: str, inst: str) -> float:
    """|ID| (uA) of subcircuit instance `inst` from the `print` lines of the deck."""
    m = re.search(rf"@m\.xdut\.{inst}\.m0\[id\]\s*=\s*([-+0-9.eE]+)", log)
    if not m:
        raise AssertionError(f"no printed id for {inst}")
    return abs(float(m.group(1))) * 1e6


class InitFileIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("ngspice") is None:
            skip_or_fail("ngspice is not on PATH")
        try:
            cls.pdk_dir = str(find_pdk().path)
        except PdkNotFound as exc:
            skip_or_fail(f"the gf180mcu PDK was not found: {exc}")
        keep = tempfile.TemporaryDirectory(prefix="dcop-init-")
        cls.addClassCleanup(keep.cleanup)
        cls.root = Path(keep.name)
        cls.deck = cls.root / "deck.spice"
        base = run_check(cls.root, cls.pdk_dir, None, "--deck", str(cls.deck))
        if base.returncode != 0:
            raise AssertionError(
                "check_dc_op.py fails on a host with no init file:\n" + base.stdout + base.stderr
            )
        cls.baseline = base.stdout

    def test_init_file_in_any_location_leaves_the_default_printout_unchanged(self):
        for where in LOCATIONS:
            with self.subTest(where=where):
                out = run_check(self.root, self.pdk_dir, where)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                self.assertEqual(
                    out.stdout,
                    self.baseline,
                    f"a .spiceinit holding `set wnflag=1` in the {where} changed the default printout",
                )

    def test_wnflag_flag_lands_on_the_finger_binned_point(self):
        out = run_check(self.root, self.pdk_dir, None, "--wnflag")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("wnflag=1", out.stdout)
        self.assertNotIn("wnflag=1", self.baseline)
        for device in ("M6", "M7"):
            shifted = table_id(self.baseline, device) - table_id(out.stdout, device)
            self.assertGreater(
                shifted,
                SHIFT_UA,
                f"{device} should carry less current binned by W/nf than by total W",
            )

    def test_unisolated_ngspice_sources_the_file_from_each_location(self):
        finger_binned = run_check(self.root, self.pdk_dir, None, "--wnflag").stdout
        for where in LOCATIONS:
            with self.subTest(where=where):
                i7 = log_id(run_ngspice(self.root, self.deck, where), "xm7")
                self.assertAlmostEqual(
                    i7,
                    table_id(finger_binned, "M7"),
                    delta=0.01,
                    msg=f"ngspice without the isolation should land on the --wnflag point "
                    f"with the init file in the {where}",
                )
                self.assertGreater(
                    table_id(self.baseline, "M7") - i7,
                    SHIFT_UA,
                    f"the init file in the {where} should move the un-isolated operating point",
                )


if __name__ == "__main__":
    unittest.main(verbosity=1)
