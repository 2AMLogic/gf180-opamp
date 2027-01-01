"""Shared sim-harness helpers for gf180-opamp (issue #30).

One master copy of the helpers every runner needs: gf180mcu PDK discovery
(`find_pdk`), ngspice version provenance (`ngspice_version`), append-only
record-id allocation (`allocate_record_id` / `git_short_sha`), and the
per-corner ngspice deck executor (`run_corner`), plus the bench-agnostic ASCII
rawfile parsers (real: `parse_ascii_real_raw`, via `read_raw`; complex:
`parse_ascii_complex_raw`). Imported by
`design/check_dc_op.py`, `sim/gm-id-characterization/run_gmid.py` and
every `sim/<experiment>/run_*.py`; deck composition, extraction and
plotting stay per-experiment.

Convention history (recorded per the 2026-10-02 operator ruling on #30):
these helpers were previously copied into each runner -- "copied, not
imported", per the wording this module retired -- and the copies drifted
(`find_pdk`'s failure guidance lost the pinned PDK revision in two of the
three copies; `ngspice_version` diverged into a looser body). The ruling
reversed that convention in favor of one shared module under `sim/`, this
one. Per REUSE.md (rule 9) no fleet-level harness master exists to take by
pinned reference -- `gf180-bandgap/sim/harness` is a single-consumer
in-tree harness and no `reuse.lock.json` in the fleet pins it -- so this
repo's module is the master. A fact-check for stamped copies in the twin
repos found none to stamp: neither twin carries these helpers
(`sky130-opamp` already extracted its own stdlib-only harness,
`sim/lib/spice_harness.py`, from its two runners; `sg13g2-opamp` drives
its sweeps from shell and has no Python PDK-discovery layer), and the
PDK-discovery core here is gf180mcu/volare-specific -- per REUSE.md's
two-PDKs rule, per-PDK harness material is per-repo by design, not
duplication.

The canonical variants kept here resolve the recorded drift: the pinned
`find_pdk` failure message (carrying the cold-start `volare enable`
revision) and the tighter `ngspice_version` body.

PDK resolution order (first hit wins): $GF180_PDK_PATH (a gf180mcu
variant dir containing libs.tech/), else $PDK_ROOT (+ $PDK, default
gf180mcuD), else the default volare install path ~/.volare/gf180mcuD.

`klt sim` wrapper (issue #58): `KltError`, `run_klt` (optional `env`),
`run_klt_retrying` / `_TRANSIENT_SUBMIT`, `remote_of`, `klt_version`,
`batch_block`, `sanitise_report`, plus the record bookkeeping
`claim_record_paths` and the committed-DUT loader `load_dut_text`. These
were previously copied into, or loaded by file path from, the individual
experiment drivers; one copy here means the batch-submit retry policy
(retry the same off-host submit on a capacity refusal, never fall back to
another backend) is fixed in one place.

Work-dir staging (issue #94): `stage_workdir` / `DUT_INCLUDE_NAME` -- the
guard / copy `design.ngspice` / write DUT / rewrite-includes skeleton that
every runner's `materialise()` previously repeated (and on which the copies
had begun to drift).

Generic source guards (issue #105, narrowing the #94 boundary by operator
ruling): `logical_lines` (the one `+`-join / comment-drop line splitter),
`guard_testbench_core` (DUT + `design.ngspice` includes, no hand-declared
MOSFET / PDK device, exactly one `Xdut`, circuit body) and `guard_dut_core`
(the DUT is the committed export). The bench-specific checks -- Xdut port
wiring, servo / load / bias lines, and the `.param` / `Ibias` substitution --
stay per-experiment.

Shared Monte Carlo mismatch-switch guard (issue #226, a bounded revision of
the #105 boundary by operator ruling of 2026-10-19): `guard_mc_mismatch_switch`
/ `mismatch_switch_lines`, called by the four MC runners (cmrr-mc, psrr-mc,
offset-mc, gain-gbw-pm-mc) because they had drifted as hand copies. Only the
common MC invariants live here; each runner keeps its wiring, circuit
equivalence, parameter-key, switch-value, bias/load and control-run checks.

Frequency-domain extraction helpers (issue #337): `ExtractionError`,
`check_axis`, `same_axis`, `finite`, `db`, `interp_db` -- the axis/phasor
validation and dB helpers every frequency-domain bench extracts with. Hoisted
out of `sim/cmrr/run_cmrr.py`, which the psrr and input-common-mode drivers
previously loaded as a library to reach them. `check_axis`'s `n_expect`
defaults to `None` here (no size check); each bench passes its own sweep size.

Grid-run plumbing (also #337): `run_grid_modes`, `require_plotting`,
`work_dir`. `run_grid_modes` takes its corner axes and its bench
collaborators (`materialise`, `with_servo`, `ac_request`, testbench, guard)
as explicit parameters -- the shared copy reads no bench module global.

Corner-point identity helpers (issue #420): `Key`, `point_key`, `fmt_key`,
`point_stem` -- the (process, temperature_c, supply_v) key of a klt corner,
its human label and its filename stem. Hoisted out of
`sim/gain-gbw-pm/run_gain_gbw_pm.py`, which the shared corner index
previously reached through a lazy driver load (and whose NumPy import that
load dragged into corner indexing); the gain driver re-imports them under
their original names, so sibling drivers that load it as a library keep
their API.

Request corner axis (issue #459): `process_axis` -- the `corners.process`
axis of a `klt sim` request, every process corner with the bench's passive
sections appended. Hoisted out of the offset-mc and gain-gbw-pm drivers,
whose byte-identical copies it replaces; each keeps a module-level
`process_axis(corners)` that delegates here with its own `PASSIVE_SECTIONS`,
so sibling drivers calling `G.process_axis` / `g.process_axis` keep their
API. The offset-mc driver's hand copies of `Key` and `fmt_key` became
imports of the #420 helpers above.

Complex rawfile parser (issue #573): `parse_ascii_complex_raw` -- the
ngspice ASCII `.ac` rawfile parser, next to its real counterpart and with
the same deferred NumPy import. Hoisted out of
`sim/gain-gbw-pm/run_gain_gbw_pm.py`, which the buck-load Stage A reader
previously loaded whole to reach it; the gain driver re-imports it under
its original name, so the CMRR and input-common-mode drivers calling
`G.parse_ascii_complex_raw` keep their API.

Whole-request resubmit (issue #648): `run_klt_resubmitting` -- the loop that
re-submits a sharded request whole while its report says a shard's fleet
launch was refused, next to the `lost_shard_refusals` detector it reads
(shared since issue #229). Hoisted out of the offset-mc and psrr-mc
`--grid full` paths, whose two copies it replaces. It returns the last
report with the resubmit count and the units still refused and decides
nothing further: what an exhausted budget means stays with each driver
(offset-mc keeps the report and lets extraction reject the missing samples;
psrr-mc raises `KltError`).
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
#: The committed xschem export of the DUT (every bench measures this).
DUT_EXPORT = REPO_ROOT / "design" / "netlist" / "opamp_two_stage.spice"


def load_sibling(module_name: str, relpath: str):
    """Import a sibling driver by repo-relative path (issue #68).

    Experiment directories contain hyphens, so the drivers cannot be imported
    by name. Guarded by `sys.modules`: a driver already loaded under
    `module_name` (by a test, or by another driver) is reused, so every
    importer shares ONE copy of the module.
    """
    if module_name in sys.modules:
        return sys.modules[module_name]
    path = REPO_ROOT / relpath
    spec = importlib.util.spec_from_file_location(module_name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    # The loaded driver's own directory is on sys.path while it executes, as it
    # would be when run as a script (issue #85: a driver importing a helper that
    # sits next to it must not depend on which directory the importer ran from).
    here = str(path.resolve().parent)
    sys.path.insert(0, here)
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    finally:
        try:
            sys.path.remove(here)
        except ValueError:
            pass
    return mod

#: Measurement-configuration fingerprint (issue #85). Version of the
#: normalisation rules below; bump it when they change so old fingerprints are
#: reported as "different rules" rather than silently compared.
FINGERPRINT_VERSION = 1


def logical_lines(text: str) -> list[str]:
    """SPICE logical lines of `text`: `+` continuations joined to their parent
    (leading whitespace ignored), every line stripped, blank lines and
    full-line `*` comments dropped. The one place a bench is split into
    lines; every source guard and `canonical_bench_lines` build on it."""
    logical: list[str] = []
    for raw in text.splitlines():
        ln = raw.strip()
        if ln.startswith("+") and logical:
            logical[-1] += " " + ln[1:].strip()
        else:
            logical.append(ln)
    return [ln for ln in logical if ln and not ln.startswith("*")]


def canonical_bench_lines(text: str) -> list[str]:
    """Canonical form of a SPICE bench body for freshness comparison.

    Rules (version 1): continuation lines (`+`) are joined to their parent;
    full-line `*` comments, `;`/`$` trailing comments and blank lines are
    dropped; whitespace runs collapse to one space; text is lower-cased
    (SPICE is case-insensitive); `.include`/`.inc` targets are reduced to
    their basename (the driver rewrites them to per-run absolute paths, which
    must not change the fingerprint). Component values are NOT numerically
    re-parsed: `2p` and `2e-12` fingerprint differently, deliberately.
    """
    out: list[str] = []
    for ln in logical_lines(text):
        ln = ln.split(";", 1)[0]
        ln = ln.split(" $", 1)[0]
        ln = " ".join(ln.split()).lower()
        m = re.match(r"^(\.(?:include|inc))\s+['\"]?([^'\"\s]+)['\"]?$", ln)
        if m:
            ln = f"{m.group(1)} '{m.group(2).replace(chr(92), '/').rsplit('/', 1)[-1]}'"
        if ln:
            out.append(ln)
    return out


def fingerprint_json(inputs: dict) -> str:
    """Deterministic JSON of a fingerprint-input dict (sorted keys, no spaces)."""
    return json.dumps(inputs, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def measurement_fingerprint(inputs: dict) -> str:
    """sha256 over the canonical JSON of the effective measurement inputs."""
    import hashlib

    return hashlib.sha256(fingerprint_json(inputs).encode()).hexdigest()


def load_config_module(path: Path, name: str | None = None):
    """Load a stdlib `measurement_config.py` by file path (issues #85, #89).

    Cached per resolved path (not per name), so a scratch checkout used by the
    offline report never shares a module with the real repository. Compiled
    from source (no bytecode cache) so an edited module is never shadowed by a
    stale `.pyc`. `purge_config_modules()` drops the cache.
    """
    import types

    path = Path(path).resolve()
    if name is None:
        try:
            name = "_mcfg_" + re.sub(r"\W", "_", path.relative_to(REPO_ROOT).as_posix())
        except ValueError:  # a scratch checkout: key by its full path
            name = "_mcfg_" + re.sub(r"\W", "_", path.as_posix())
    if name in sys.modules:
        return sys.modules[name]
    mod = types.ModuleType(name)
    mod.__file__ = str(path)
    sys.modules[name] = mod
    try:
        exec(compile(path.read_text(), str(path), "exec"), mod.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


def purge_config_modules() -> None:
    """Forget every config module loaded by `load_config_module`."""
    for k in [k for k in sys.modules if k.startswith("_mcfg_")]:
        del sys.modules[k]


def fingerprint_header_lines(inputs: dict, covers: str) -> list[str]:
    """The `**Measurement fingerprint**` header line a record embeds."""
    return [
        f"- **Measurement fingerprint**: version {inputs['fingerprint_version']}, sha256 "
        f"`{measurement_fingerprint(inputs)}` over the canonical inputs retained in "
        f"the 'Measurement fingerprint inputs' section ({covers}; excludes record IDs, "
        "paths and backend scheduling)",
    ]


def fingerprint_inputs_section(inputs: dict, module_rel: str) -> list[str]:
    """The `## Measurement fingerprint inputs` block a record embeds."""
    return [
        "## Measurement fingerprint inputs",
        "",
        "Canonical JSON (sorted keys, compact separators); its sha256 is the fingerprint in the header. "
        f"Recompute with `{module_rel}`.",
        "",
        "```json",
        fingerprint_json(inputs),
        "```",
        "",
    ]


def fingerprint_api(inputs_fn, covers, module_rel: str):
    """The `(fingerprint, fingerprint_lines, inputs_section)` trio of a `measurement_config.py`.

    Each forwards its arguments to `inputs_fn`. `covers` is the header's
    description string, or a callable taking the same arguments and returning
    it when the description depends on them.
    """

    def fingerprint(*args, **kw) -> str:
        return measurement_fingerprint(inputs_fn(*args, **kw))

    def fingerprint_lines(*args, **kw) -> list[str]:
        return fingerprint_header_lines(inputs_fn(*args, **kw), covers(*args, **kw) if callable(covers) else covers)

    def inputs_section(*args, **kw) -> list[str]:
        return fingerprint_inputs_section(inputs_fn(*args, **kw), module_rel)

    return fingerprint, fingerprint_lines, inputs_section


def corner_axes(corners, passive, temps, supplies, vcm_rule: str | None = "vdd/2", **extra) -> dict:
    """The `corners` block of a `measurement_config.py`'s fingerprint inputs.

    Axes are copied (temperatures and supplies as floats) so the result never
    aliases the module constants. `vcm_rule=None` omits that key; `extra`
    adds further keys (e.g. `vcm_v`). Key names feed the fingerprint.
    """
    out = {
        "process": list(corners),
        "passive_sections": list(passive),
        "temperature_c": [float(t) for t in temps],
        "supply_v": [float(v) for v in supplies],
    }
    if vcm_rule is not None:
        out["vcm_rule"] = vcm_rule
    out.update(extra)
    return out


DEFAULT_VARIANT = "gf180mcuD"
# Pinned open_pdks revision of the gf180mcu PDK (full hash). CI's
# GF180_PDK_REV must equal this; sim/ci_prereqs.py enforces it on the PDK
# find_pdk() selects.
PINNED_PDK_REV = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"


class PdkNotFound(RuntimeError):
    pass


@dataclass(frozen=True)
class Pdk:
    path: Path
    variant: str
    source: str

    @property
    def design_include(self) -> Path:
        return self.path / "libs.tech" / "ngspice" / "design.ngspice"

    @property
    def model_lib(self) -> Path:
        return self.path / "libs.tech" / "ngspice" / "sm141064.ngspice"

    @property
    def version(self) -> str:
        sources = self.path / "SOURCES"
        if sources.is_file():
            for line in sources.read_text().splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "open_pdks":
                    return parts[1]
        return "unknown"


def _valid(path: Path) -> bool:
    return (path / "libs.tech" / "ngspice" / "sm141064.ngspice").is_file()


def find_pdk() -> Pdk:
    direct = os.environ.get("GF180_PDK_PATH")
    if direct:
        path = Path(os.path.expanduser(direct))
        if _valid(path):
            return Pdk(path=path, variant=path.name, source="GF180_PDK_PATH")
        raise PdkNotFound(f"GF180_PDK_PATH={direct} is not a valid gf180mcu variant dir")

    variant = os.environ.get("PDK", DEFAULT_VARIANT)
    pdk_root = os.environ.get("PDK_ROOT")
    if pdk_root:
        path = Path(os.path.expanduser(pdk_root)) / variant
        if _valid(path):
            return Pdk(path=path, variant=variant, source="PDK_ROOT")

    # ciel default install layout (the pinned tree): ~/.ciel/gf180mcuD -> a
    # symlink into ~/.ciel/ciel/gf180mcu/versions/<hash>/gf180mcuD. Searched
    # before ~/.volare so a stale volare tree never shadows the pin.
    ciel_default = Path(os.path.expanduser(f"~/.ciel/{variant}"))
    if _valid(ciel_default):
        return Pdk(path=ciel_default, variant=variant, source="ciel-default")

    # Legacy volare layout (~/.volare/gf180mcuD): only reached when no ciel
    # tree exists; ci_prereqs.py then fails it unless its revision is the pin.
    volare_default = Path(os.path.expanduser(f"~/.volare/{variant}"))
    if _valid(volare_default):
        return Pdk(path=volare_default, variant=variant, source="volare-default")

    raise PdkNotFound(
        "gf180mcu PDK not found. Install with ciel 2.6.1:\n"
        "    pip install ciel==2.6.1\n"
        f"    ciel enable --pdk-family gf180mcu -l gf180mcu_fd_pr {PINNED_PDK_REV}\n"
        "or point at an existing install with GF180_PDK_PATH=/path/to/gf180mcuD"
    )


def require_prereqs() -> bool:
    """True when the CI-strict switch (SIM_REQUIRE_PREREQS=1) is on.

    Local developers keep the skip-when-unavailable behavior; CI sets this so
    a missing klt / ngspice / PDK (or a missing committed dataset) fails the
    test instead of silently skipping it.
    """
    return os.environ.get("SIM_REQUIRE_PREREQS", "") not in ("", "0")


def skip_or_fail(reason: str) -> None:
    """Skip the running test locally; fail under CI-strict.

    Raises `unittest.SkipTest` / `AssertionError`, which unittest attributes to
    the running case or class without being told which one it is.
    """
    import unittest

    if require_prereqs():
        raise AssertionError(f"required prerequisite missing (SIM_REQUIRE_PREREQS=1): {reason}")
    raise unittest.SkipTest(reason)


def ngspice_version() -> str:
    try:
        out = subprocess.run(["ngspice", "-v"], capture_output=True, text=True, check=True)
        lines = out.stdout.splitlines()
        return (lines[1] if len(lines) > 1 else lines[0]).strip().lstrip("*").strip()
    except (OSError, IndexError, subprocess.SubprocessError):
        return "unknown"


def git_short_sha(root: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short=7", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except Exception:
        return "0000000"


def allocate_record_id(root: Path) -> tuple[str, datetime]:
    stamp = datetime.now(timezone.utc)
    sha = git_short_sha(root)
    return f"{stamp:%Y%m%d-%H%M%S}-{sha}", stamp


def run_corner(deck: str, corner: str, temp_c: float, workdir: Path) -> "tuple[str, np.ndarray]":
    """Run one (corner, temperature) point against an already-composed deck.

    `workdir` is scratch space for the composed deck + raw `wrdata` file --
    neither is committed under that name; the caller copies the parsed
    result into its `corners/<record>/` directory. The deck's
    `@@DATFILE@@` placeholder is substituted here with the scratch path.
    """
    import numpy as np  # lazy: only the ngspice-deck executor needs it

    datfile = workdir / f"{corner}_{temp_c:g}c.dat"
    deckfile = workdir / f"{corner}_{temp_c:g}c.spice"
    deckfile.write_text(deck.replace("@@DATFILE@@", str(datfile)))
    result = subprocess.run(
        ["ngspice", "-b", str(deckfile)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    log = result.stdout + result.stderr
    if not datfile.is_file():
        raise RuntimeError(f"ngspice produced no data for {corner}@{temp_c}C:\n{log}")
    data = np.loadtxt(datfile)
    return log, data


# --------------------------------------------------------------------------
# Committed DUT
# --------------------------------------------------------------------------


def normalize_dut_text(export_text: str) -> str:
    """Normalise an xschem export text into the includable subcircuit.

    Reuses `subckt_from_export()` from `design/check_dc_op.py` unchanged, so
    the DC operating-point check, every testbench and the report's stale-DUT
    gate (issue #75) consume the export through one conversion: uncomment
    xschem's `**.subckt`/`**.ends`, drop `.end`.
    """
    design = str(REPO_ROOT / "design")
    if design not in sys.path:
        sys.path.insert(0, design)
    from check_dc_op import subckt_from_export

    return subckt_from_export(export_text)


def load_dut_text() -> str:
    """The committed export as an includable subcircuit (see normalize_dut_text)."""
    return normalize_dut_text(DUT_EXPORT.read_text())


# --------------------------------------------------------------------------
# Per-run work-directory staging
# --------------------------------------------------------------------------

#: Name every committed testbench `.include`s the DUT under; `stage_workdir`
#: writes the DUT to this file and rewrites the include to its absolute path.
DUT_INCLUDE_NAME = "opamp_two_stage.dut.spice"


# --------------------------------------------------------------------------
# Generic source guards (issue #105): the bench must stay tied to the
# committed design. Experiment-specific checks (Xdut port wiring, `.param` /
# `Ibias` substitution) stay in each experiment; only the checks every bench
# shares live here. The one narrower shared group is the Monte Carlo
# mismatch-switch guard below (issue #226): common to the MC benches only, it
# is never applied to the all-bench core and imposes no wiring, parameter-key,
# switch-value, bias/load or control-run requirement.
# --------------------------------------------------------------------------

DEVICE_MODEL_RE = re.compile(
    r"\b(nfet|pfet|nmos|pmos|cap_mim|ppolyf|npolyf|nplus|pplus|diode|bjt)\w*", re.I
)


def guard_testbench_core(tb_text: str) -> list[str]:
    """Reasons the testbench no longer tests the committed design (empty = ok).

    The bench must (1) include the design-derived DUT file and the PDK design
    file, (2) declare no transistor or PDK device of its own, (3) instantiate
    `opamp_two_stage` as `Xdut` exactly once, and (4) be a circuit body (no
    `.lib` / `.temp` / `.control` / `.end`).
    """
    errs: list[str] = []
    code = logical_lines(tb_text)
    targets = []
    for ln in code:
        m = re.match(r"\.include\s+['\"]?([^'\"\s]+)", ln, re.I)
        if m:
            targets.append(m.group(1))
    if DUT_INCLUDE_NAME not in targets:
        errs.append(f"testbench does not `.include '{DUT_INCLUDE_NAME}'` (the design-derived DUT)")
    if "design.ngspice" not in targets:
        errs.append("testbench does not `.include 'design.ngspice'` (PDK global parameters)")
    for ln in code:
        low = ln.split(None, 1)[0].lower()
        if low.startswith("m"):
            errs.append(f"hand-declared MOSFET in the testbench: {ln[:60]}")
        elif low.startswith("x") and low != "xdut":
            errs.append(f"unexpected subcircuit/device instance in the testbench: {ln[:60]}")
        elif low == "xdut":
            if "opamp_two_stage" not in ln.split():
                errs.append("Xdut does not instantiate opamp_two_stage")
        elif DEVICE_MODEL_RE.search(ln) and not ln.startswith("."):
            errs.append(f"PDK device declared in the testbench: {ln[:60]}")
    n_dut = sum(1 for ln in code if ln.split(None, 1)[0].lower() == "xdut")
    if n_dut != 1:
        errs.append(f"expected exactly one Xdut instance, found {n_dut}")
    for ln in code:
        if re.match(r"\.(lib|temp|control|end)\b", ln, re.I):
            errs.append(f"testbench must be a circuit body; found `{ln.split()[0]}`")
    return errs


_MISMATCH_ASSIGN_RE = re.compile(r"(?<![\w.])sw_stat_mismatch\s*=", re.I)
_DESIGN_INCLUDE_RE = re.compile(r"\.(?:include|inc)\s+['\"]?(?:[^'\"\s]*[/\\])?design\.ngspice(?![\w.])", re.I)


def _strip_inline_comment(ln: str) -> str:
    return ln.split(";", 1)[0].split(" $", 1)[0]


def mismatch_switch_lines(code: list[str]) -> list[int]:
    """Indices (into `code`, `logical_lines` output) of `.param` lines assigning
    `sw_stat_mismatch`, one entry per assignment (a line assigning it twice
    appears twice). The key may share a `.param` line with other keys; `;` /
    ` $` trailing comments are ignored."""
    hits: list[int] = []
    for i, ln in enumerate(code):
        ln = _strip_inline_comment(ln)
        if re.match(r"\.param\s", ln, re.I):
            hits.extend([i] * len(_MISMATCH_ASSIGN_RE.findall(ln)))
    return hits


def guard_mc_mismatch_switch(code: list[str]) -> list[str]:
    """The Monte Carlo mismatch-switch invariants (issue #226; empty = ok).

    `code` is `logical_lines` output of the bench. Exactly one
    `sw_stat_mismatch` assignment (alone or among other keys on a `.param`
    line) must exist and sit AFTER every `design.ngspice` include (the PDK
    default 0 would otherwise win); the include may carry a path prefix or
    use `.inc`. `sw_stat_global` must not appear (global spread is the
    corners' job). The switch value, the other `.param` keys and the circuit
    body are the calling runner's own checks.
    """
    errs: list[str] = []
    sw = mismatch_switch_lines(code)
    if len(sw) != 1:
        errs.append(f"expected exactly one `sw_stat_mismatch` assignment, found {len(sw)}")
    inc = [i for i, ln in enumerate(code) if _DESIGN_INCLUDE_RE.match(_strip_inline_comment(ln))]
    if sw and not inc:
        errs.append("no design.ngspice include to order the `sw_stat_mismatch` assignment after")
    elif sw and min(sw) < max(inc):
        errs.append("`sw_stat_mismatch` precedes the design.ngspice include (the PDK default 0 would win)")
    if any(re.search(r"sw_stat_global", ln, re.I) for ln in code):
        errs.append("testbench must not touch sw_stat_global (global spread is the corners' job)")
    return errs


def _circuit_lines(text: str) -> list[str]:
    """The bench's logical lines without its `.param` line(s): the circuit a
    Monte Carlo bench must share, line for line, with its systematic bench."""
    return [ln for ln in logical_lines(text) if not ln.lower().startswith(".param")]


def guard_mc_bench(text: str, systematic_tb: Path, expected_keys: list[str], *, param_keys) -> list[str]:
    """The guard tail the cmrr-mc and psrr-mc drivers share (issue #462; empty
    = ok): the circuit is `systematic_tb`'s line for line, the `.param` line
    carries exactly `expected_keys`, and the invariants of
    `guard_mc_mismatch_switch` hold. The systematic guards themselves (servo,
    load, stimulus wiring) stay with the calling driver.

    `param_keys(text) -> list[str]` is the systematic driver's reader of a
    bench's `.param` keys; its `RuntimeError` (no `.param` line) becomes a
    reason. Reasons come in that order.
    """
    errs: list[str] = []
    if _circuit_lines(text) != _circuit_lines(systematic_tb.read_text()):
        errs.append(f"circuit differs from {systematic_tb.relative_to(REPO_ROOT)} (only the .param line may differ)")
    code = logical_lines(text)
    try:
        keys = param_keys(text)
        if sorted(keys) != sorted(expected_keys):
            errs.append(f".param keys {keys} != {expected_keys}")
    except RuntimeError as exc:
        errs.append(str(exc))
    errs += guard_mc_mismatch_switch(code)
    return errs


def guard_dut_core(dut_text: str, *, allow: tuple[str, ...] = ()) -> list[str]:
    """The materialised DUT must be the committed export, wrapper-normalised.

    Every non-wrapper line of the export must appear, unchanged and in order,
    in the DUT (a negative control may alter or drop devices named in
    `allow`); no device may appear twice; exactly one `.subckt
    opamp_two_stage`.
    """
    errs: list[str] = []
    export = [ln.rstrip() for ln in DUT_EXPORT.read_text().splitlines()]
    body = [
        ln for ln in export
        if not re.match(r"^\*\*\.(subckt|ends)\b", ln.strip(), re.I)
        and not re.match(r"^\.end\s*$", ln.strip(), re.I)
    ]
    got = [ln.rstrip() for ln in dut_text.splitlines()]
    pos = 0
    for ln in body:
        first = ln.split(None, 1)[0].lower() if ln.strip() else ""
        try:
            pos = got.index(ln, pos) + 1
        except ValueError:
            if first in allow:
                continue
            errs.append(f"export line missing or altered in the DUT: {ln[:70]}")
    names = [ln.split(None, 1)[0].lower() for ln in got if ln and ln[0] in "xX"]
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        errs.append(f"duplicate DUT devices: {', '.join(dups)}")
    n_sub = len(re.findall(r"^\.subckt\s+opamp_two_stage\b", dut_text, re.I | re.M))
    if n_sub != 1:
        errs.append(f"expected exactly one `.subckt opamp_two_stage`, found {n_sub}")
    return errs


def stage_workdir(
    work: Path,
    pdk: Pdk,
    tb_text: str,
    *,
    guard_tb,
    guard_dut,
    dut_text: str | None = None,
    tb_label: str = "testbench",
) -> str:
    """Stage one per-run work directory; return the include-rewritten bench text.

    The skeleton every runner's `materialise()` shares (issue #94): guard the
    committed bench text with `guard_tb`, create `work`, copy the PDK's
    `design.ngspice` into it, guard the DUT (the committed export via
    `load_dut_text`, or `dut_text` for a control) with `guard_dut`, write it
    as `DUT_INCLUDE_NAME`, and rewrite the bench's two `.include` targets to
    the absolute paths in `work`. Guards are per-bench callables returning a
    list of error strings; either guard failing raises RuntimeError before
    anything further is written. The bench-specific `.param` / `Ibias`
    substitution and the `tb.spice` write stay with the caller.
    """
    errs = guard_tb(tb_text)
    if errs:
        raise RuntimeError(f"{tb_label} guard failed:\n  " + "\n  ".join(errs))
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdk.design_include, work / "design.ngspice")
    dut = load_dut_text() if dut_text is None else dut_text
    derrs = guard_dut(dut)
    if derrs:
        raise RuntimeError("DUT guard failed:\n  " + "\n  ".join(derrs))
    (work / DUT_INCLUDE_NAME).write_text(dut)
    tb = tb_text.replace("'design.ngspice'", f"'{work / 'design.ngspice'}'")
    return tb.replace(f"'{DUT_INCLUDE_NAME}'", f"'{work / DUT_INCLUDE_NAME}'")


_IBIAS_RE = re.compile(r"^Ibias\s+vdd\s+ibias\s+dc\s+\S+\s*$", re.M)
_CL_RE = re.compile(r"^CL\s+vout\s+0\s+\S+\s*$", re.M)


def set_ibias(tb: str, ibias_a: float) -> str:
    """Return `tb` with its `Ibias` source set to `ibias_a`; the line must match exactly once."""
    out, n = _IBIAS_RE.subn(f"Ibias vdd ibias dc {ibias_a:g}", tb)
    if n != 1:
        raise RuntimeError(f"testbench Ibias line matched {n} times, expected exactly once")
    return out


def set_cl(tb: str, cl_f: float) -> str:
    """Return `tb` with its `CL` load set to `cl_f`; the line must match exactly once."""
    out, n = _CL_RE.subn(f"CL vout 0 {cl_f:g}", tb)
    if n != 1:
        raise RuntimeError(f"testbench CL line matched {n} times, expected exactly once")
    return out


# --------------------------------------------------------------------------
# `klt sim` wrapper
# --------------------------------------------------------------------------


class KltError(RuntimeError):
    pass


def run_klt(request: dict, outdir: Path, backend: str | None, workdir: Path, env: dict | None = None) -> dict:
    """Run `klt sim` on a request dict and return its JSON report.

    `outdir` MUST be absolute: klt launches ngspice with the corner's artifact
    directory as cwd, so a relative `-o` makes every corner fail before it
    runs (reported as a bare measurement error). `env` (default: inherit)
    replaces the subprocess environment, e.g. a scratch HOME for local units.
    """
    outdir = outdir.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    req_path = workdir / f"{outdir.name}.request.json"
    req_path.write_text(json.dumps(request, indent=2))
    cmd = ["klt", "sim", str(req_path), "-o", str(outdir), "--format", "json"]
    if backend:
        cmd += ["--backend", backend]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise KltError(
            f"klt sim produced no JSON report (exit {proc.returncode}):\n"
            f"{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
        ) from exc
    if "error" in report and "corners" not in report:
        raise KltError(f"klt sim error: {report['error']}")
    report["_exit_code"] = proc.returncode
    return report


def stage_client_models(req: dict) -> dict:
    """Ship the client's `f6eeac7` model files with the job: otherwise the
    runner simulates its own library (stamp `c6d73a3`, `models_staged: false`).
    `run_klt_retrying`, the batch submit path every driver uses, applies this."""
    req.setdefault("options", {})["stage_model_inputs"] = True
    return req


_TRANSIENT_SUBMIT = ("BATCH_MAX_CONCURRENT_INSTANCES", "batch_no_capacity", "no capacity")


def run_klt_retrying(request, outdir, backend, workdir, *, retries: int, wait_s: float) -> dict:
    """`run_klt`, re-submitting when the BATCH submit was refused for fleet
    capacity or the shared concurrency cap (nothing ran, so nothing is lost).

    This only retries the same off-host submit; it never changes backend. Any
    other error, or exhausting the retries, propagates as `KltError`.
    """
    stage_client_models(request)
    for attempt in range(retries + 1):
        try:
            return run_klt(request, outdir, backend, workdir)
        except KltError as exc:
            msg = str(exc)
            if attempt < retries and any(t in msg for t in _TRANSIENT_SUBMIT):
                print(f"  batch submit refused ({attempt + 1}/{retries + 1}); retrying in {wait_s:g}s: {msg[-160:]}", flush=True)
                time.sleep(wait_s)
                continue
            raise
    raise AssertionError("unreachable")


def remote_of(report: dict) -> dict:
    """The `environment.remote` block of a klt report (empty when local)."""
    return (report.get("environment") or {}).get("remote") or {}


def submit_request(tag: str, req: dict, args, work: Path, *, units: int, note: str = "") -> tuple[dict, dict, float]:
    """Submit one already-built `klt sim` request: attach `batch.*`, print
    progress, run with the capacity retry. Returns `(report, request, wall_s)`."""
    req["batch"] = batch_block(args)
    stage_client_models(req)
    print(f"  submitting `{tag}` ({units} units{note})...", flush=True)
    t0 = time.time()
    rep = run_klt_retrying(req, work / tag / "out", args.backend, work / tag,
                           retries=args.batch_submit_retries, wait_s=args.batch_retry_wait_s)
    wall = time.time() - t0
    print(f"  `{tag}` done in {wall:.0f} s (job {remote_of(rep).get('job_id', 'local')})", flush=True)
    return rep, req, wall


def process_axis(corners: list[str], passive_sections: tuple[str, ...]) -> list[dict]:
    """The `corners.process` axis of a `klt sim` request: every process corner
    with the bench's passive sections appended. The one home of the body the
    offset-mc and gain-gbw-pm drivers hand-copied (issue #459); each keeps a
    module-level `process_axis(corners)` that delegates here with its own
    `PASSIVE_SECTIONS`."""
    return [{"name": c, "sections": [c, *passive_sections]} for c in corners]


_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def parse_prefixed_scalars(log: str, prefix: str) -> dict[str, float]:
    """`<prefix>* = value` lines of an ngspice log (last occurrence wins, so the
    explicit `print` after a `meas` line is the value read)."""
    out: dict[str, float] = {}
    for name, val in re.findall(rf"^\s*({re.escape(prefix)}\w+)\s*=\s*({_NUM})\s*$", log, re.M | re.I):
        out[name.lower()] = float(val)
    return out


def describe_backend(report: dict) -> str:
    """One-line markdown description of the `klt sim` backend that produced `report`."""
    remote = remote_of(report)
    return (
        f"`klt sim` backend `{remote.get('provider', 'local')}`"
        + (f", job id `{remote.get('job_id')}`, {('Spot ' if remote.get('spot') else 'on-demand ')}{remote.get('instance_type')}, "
           f"runner klt `{remote.get('runner_klt_version')}` vs client `{remote.get('client_klt_version')}` "
           f"(compatibility `{remote.get('runner_compatibility')}`)" if remote else "")
    )


def fmt_finite(v: float, spec: str = ".2f") -> str:
    """`format(v, spec)`, or "n/a" for a non-float or non-finite value."""
    return "n/a" if not (isinstance(v, float) and math.isfinite(v)) else format(v, spec)


def klt_version() -> str:
    try:
        return subprocess.run(["klt", "--version"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def batch_block(args) -> dict:
    """`batch.*` request fields from CLI flags (read only by the batch backend)."""
    block: dict = {}
    if args.batch_runner_version_check:
        block["runner_version_check"] = args.batch_runner_version_check
    if args.batch_capacity_wait_s is not None:
        block["capacity_wait_s"] = args.batch_capacity_wait_s
    return block


def sanitise_report(report: dict) -> dict:
    """Drop absolute host paths from a klt report before committing it.

    Only path-valued `artifacts` entries are reduced to their file name; the
    batch runner's non-path metadata beside them (its integer `raw_bytes`)
    passes through untouched."""
    rep = json.loads(json.dumps({k: v for k, v in report.items() if not k.startswith("_")}))
    for c in rep.get("corners", []):
        arts = c.get("artifacts") or {}
        for name, value in list(arts.items()):
            if isinstance(value, str):
                arts[name] = Path(value).name
    return rep


# --------------------------------------------------------------------------
# Append-only record bookkeeping
# --------------------------------------------------------------------------


def claim_record_paths(base: Path, record: str, *, plots: bool = True) -> dict[str, Path]:
    """Output paths for one record under `base` (an experiment's directory).

    Raises FileExistsError if ANY of them already exists: records, snapshots
    and corner data are append-only evidence and a re-run mints a new id.
    `plots=False` omits the `records/<record>-plots` directory for an
    experiment that writes no plots.
    """
    paths = {"record": base / "records" / f"{record}.md"}
    if plots:
        paths["plots"] = base / "records" / f"{record}-plots"
    paths["snapshot"] = base / "netlist-snapshots" / f"{record}.spice"
    paths["corners"] = base / "corners" / record
    for p in paths.values():
        if p.exists():
            raise FileExistsError(f"{p} already exists; evidence is append-only")
    return paths


def _evidence_store():
    """The sibling `evidence_store` module, importable however harness was loaded."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import evidence_store

    return evidence_store


def _bench_of(base: Path) -> str:
    """Manifest bench name for an experiment directory (`fixed-vcm` nested
    under `gain-gbw-pm` -> `gain-gbw-pm-fixed-vcm`)."""
    try:
        return "-".join(base.resolve().relative_to(REPO_ROOT / "sim").parts) or base.name
    except ValueError:
        return base.name


def claim_run_paths(base: Path, record: str, *, plots: bool = True) -> dict[str, Path]:
    """`claim_record_paths` for a NEW run whose corner bytes go to the artifact store.

    Fails closed first (no broker / no `klt artifact put` / broker refusing)
    so no simulation time is spent on a run that could not be stored. The
    returned `corners` path is git-ignored scratch under `sim/build/`, not
    `<base>/corners/<record>`; the driver writes its record as before and then
    calls `finalize_run_evidence`. A committed `corners/<record>` tree or an
    existing manifest for the id is refused (append-only).
    """
    ES = _evidence_store()
    paths = claim_record_paths(base, record, plots=plots)
    bench = _bench_of(base)
    if ES.manifest_path(REPO_ROOT, bench, record).exists():
        raise FileExistsError(f"manifest for {bench} {record} already exists; evidence is append-only")
    ES.preflight(REPO_ROOT)
    scratch = REPO_ROOT / "sim" / "build" / f"{bench}-{record}"
    if scratch.exists():
        raise FileExistsError(f"{scratch} already exists; evidence is append-only")
    paths["corners"] = scratch
    return paths


def finalize_run_evidence(paths: dict[str, Path]) -> Path:
    """Store the run's scratch corner tree and append the manifest section to its record.

    Call after the record is written. On any failure the record, snapshot and
    plots this run wrote are removed (nothing committable is left), the
    scratch bytes are kept, and the error is re-raised: a nonzero exit.
    """
    ES = _evidence_store()
    record = paths["record"].stem
    base = paths["record"].parent.parent  # <base>/records/<record>.md
    bench = _bench_of(base)
    try:
        prefix = f"sim/{base.resolve().relative_to(REPO_ROOT / 'sim').as_posix()}/corners/{record}"
        return ES.store_run(paths["corners"], prefix, repo_root=REPO_ROOT, bench=bench,
                            rid=record, record_path=paths["record"])
    except BaseException:
        for key in ("record", "snapshot"):
            paths[key].unlink(missing_ok=True)
        if "plots" in paths:
            shutil.rmtree(paths["plots"], ignore_errors=True)
        raise


# --------------------------------------------------------------------------
# Monte Carlo statistics / extraction shared by the *-mc drivers (issue #153)
# --------------------------------------------------------------------------


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile (numpy's default 'linear' method)."""
    xs = sorted(values)
    if not xs:
        raise ValueError("no values")
    pos = (len(xs) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def skew(xs: list[float]) -> float:
    """Population skewness (0.0 for a degenerate, zero-variance sample)."""
    n = len(xs)
    m = statistics.fmean(xs)
    m2 = sum((x - m) ** 2 for x in xs) / n
    return 0.0 if m2 <= 0 else sum((x - m) ** 3 for x in xs) / n / m2**1.5


def extract_mc_samples(
    report: dict,
    want: list[tuple],
    n_expected: int,
    *,
    point_key,
    fmt_key,
    sample_cls,
    parse_scalars,
    validate_sample,
    clamp_floor,
    read_log=None,
) -> tuple[dict[tuple, list], list[str]]:
    """Samples per grid point from a klt Monte Carlo report.

    Blocking: every expected point contributes exactly `n_expected` samples
    with distinct sample indices 0..n-1, each with a retained log, every
    scalar present and every per-sample check passing. Nothing is dropped
    silently: an invalid sample is a problem string.

    The per-driver pieces are parameters: `point_key(corner) -> tuple`,
    `fmt_key(key) -> str`, `sample_cls(key, idx, seeds, vals, problems[, lb])`
    (with a `.valid` property), `parse_scalars(log) -> dict`,
    `validate_sample(vals, vcm) -> (problems, lower_bound)` and
    `clamp_floor(sample)`.
    """
    read_log = read_log or (lambda p: Path(p).read_text())
    problems: list[str] = []
    out: dict[tuple, list] = {k: [] for k in want}
    seen: dict[tuple, set] = {k: set() for k in want}
    for c in report.get("corners", []):
        try:
            k = point_key(c)
        except (KeyError, TypeError, ValueError):
            problems.append(f"{c.get('corner_id', '?')}: unparseable corner")
            continue
        cid = str(c.get("corner_id", fmt_key(k)))
        if k not in out:
            problems.append(f"{cid}: unexpected grid point")
            continue
        mcd = c.get("monte_carlo") or {}
        idx = mcd.get("sample_index")
        if idx is None or idx in seen[k]:
            problems.append(f"{cid}: missing or duplicate sample index {idx!r}")
            continue
        seen[k].add(idx)
        logp = (c.get("artifacts") or {}).get("log")
        try:
            log = read_log(logp) if logp else None
        except OSError:
            log = None
        seeds = {s: mcd.get(s) for s in ("seed", "mismatch_seed", "process_seed")}
        if not log:
            diag = "; ".join(d.get("message", "")[:160] for d in c.get("diagnostics", []) if d.get("severity") == "error")
            s = sample_cls(k, idx, seeds, {}, [f"no ngspice log retained ({diag or c.get('status')})"])
        else:
            vals = parse_scalars(log)
            vcm = float((c.get("supply_v") or {}).get("vcm", k[2] / 2))
            probs, lb = validate_sample(vals, vcm)
            s = sample_cls(k, idx, seeds, vals, probs, lb)
            if s.valid:
                clamp_floor(s)
        if not s.valid:
            problems.append(f"{cid}: " + "; ".join(s.problems))
        out[k].append(s)
    for k in want:
        got = sorted(seen[k])
        if got != list(range(n_expected)):
            problems.append(f"{fmt_key(k)}: sample indices {got[:5]}{'...' if len(got) > 5 else ''} "
                            f"({len(got)}), expected 0..{n_expected - 1}")
    return out, problems


# --------------------------------------------------------------------------
# Single-unit bench helpers shared by the transient benches (step-response,
# overdrive-recovery): the runner binds its own bench, guards and report
# analyser with `functools.partial`; the bodies were byte-identical copies.
# --------------------------------------------------------------------------


def materialise_bench(work: Path, pdk: Pdk, *, testbench: Path, guard_tb, guard_dut,
                      ibias_a: float | None = None, cl_f: float | None = None,
                      dut_text: str | None = None) -> Path:
    """Write the per-run work directory; return the testbench path.

    The committed testbench is used verbatim except for the two `.include`
    targets (rewritten to absolute paths in `work`) and, for a control only,
    an explicit `Ibias` or `CL` override. `dut_text` replaces the committed DUT
    only to prove the stale-DUT guard (it must then be rejected).
    """
    tb = stage_workdir(work, pdk, testbench.read_text(), guard_tb=guard_tb,
                       guard_dut=guard_dut, dut_text=dut_text, tb_label=testbench.name)
    if ibias_a is not None:
        tb = set_ibias(tb, ibias_a)
    if cl_f is not None:
        tb = set_cl(tb, cl_f)
    path = work / "tb.spice"
    path.write_text(tb)
    return path


def tran_request(netlist: Path, pdk: Pdk, corners, temps, supplies, *, ac_request, mc) -> dict:
    """One 45-point (or single-point) `corners` request; `mc` supplies the analysis and `.meas` cards."""
    req = ac_request(netlist, pdk, corners, temps, supplies)
    req["analysis"] = mc.analysis()
    req["measurements"] = mc.measurements()
    req["options"] = {"timeout_s": 600, "keep_artifacts": True, "waveforms": True}
    return req


def _open_text(path: Path, mode: str):
    """Text-mode opener for a per-point trace: a gzip member when the name ends
    in `.gz` (as `np.savetxt`/`np.loadtxt` already treat it), plain text otherwise.
    `mode` is "r" or "w"."""
    path = Path(path)
    if path.name.endswith(".gz"):
        return gzip.open(path, mode + "t")
    return path.open(mode)


def save_point_data(m, path: Path, header: str) -> None:
    """Every rawfile sample of the point: `header` columns (enough for the
    runner's `rederive()` to reproduce the extraction from the committed file alone)."""
    import numpy as np  # deferred: the rest of this module is numpy-free at import time

    if m.x.size == 0:
        with _open_text(path, "w") as fh:
            fh.write(f"# INVALID: {m.reason}\n")
        return
    head = ([] if m.valid else [f"INVALID: {m.reason}"]) + [header]
    np.savetxt(path, np.column_stack([m.x, m.y, m.vin]), header="\n".join(head), fmt=("%.9e", "%.10e", "%.10e"))


#: One grid point's identity: (process, temperature_c, supply_v). The gain
#: driver keeps its own identical alias; this one belongs to the shared
#: corner-index helpers below (issue #420).
Key = tuple[str, float, float]


def point_key(corner: dict) -> Key:
    """(process, temperature_c, supply_v) of a klt corner dict."""
    return (
        corner["process"],
        float(corner["temperature_c"]),
        float(corner["supply_v"]["vdd"]),
    )


def fmt_key(k: Key) -> str:
    """Human label of a point key, as used in problem strings."""
    return f"{k[0]} / {k[1]:g} C / {k[2]:.2f} V"


def point_stem(k: Key) -> str:
    """Filename stem of a point key (per-point logs, decks and traces)."""
    return f"{k[0]}_{k[1]:g}c_{k[2]:.2f}v"


def index_corners(report: dict, want: list, problems: list[str]) -> dict:
    """klt corners keyed by point; appends duplicate / unexpected-extra-point problems."""
    seen: dict = {}
    for c in report.get("corners", []):
        k = point_key(c)
        if k in seen:
            problems.append(f"duplicate result for {fmt_key(k)}")
        seen[k] = c
    extra = set(seen) - set(want)
    if extra:
        problems.append(f"unexpected extra points: {sorted(extra)}")
    return seen


def parse_ascii_real_raw(text: str) -> dict:
    """Parse an ngspice ASCII real rawfile (`.tran`, `.dc`) into {name: array}.

    Variable names are returned lower-cased, e.g. `time`, `v(vout)`,
    `i(vdd)`. Raises ValueError on anything malformed (wrong value count,
    non-finite numbers): bad data fails loudly, it is never repaired.
    """
    import numpy as np

    if "Flags: real" not in text:
        raise ValueError("rawfile is not a real (tran/dc) rawfile")
    m = re.search(r"No\. Variables:\s*(\d+)", text)
    p = re.search(r"No\. Points:\s*(\d+)", text)
    if not m or not p or "Variables:" not in text or "Values:" not in text:
        raise ValueError("rawfile header incomplete")
    nvar, npts = int(m.group(1)), int(p.group(1))
    head, _, body = text.partition("Values:")
    names = re.findall(r"^\t\d+\t(\S+)\t", head.split("Variables:", 1)[1], re.M)
    if len(names) != nvar:
        raise ValueError(f"rawfile declares {nvar} variables, found {len(names)}")
    toks = body.split()
    if len(toks) != npts * (nvar + 1):
        raise ValueError(
            f"rawfile has {len(toks)} tokens, expected {npts} x ({nvar} + 1) = {npts * (nvar + 1)}"
        )
    try:
        arr = np.array([float(t) for t in toks]).reshape(npts, nvar + 1)[:, 1:]
    except ValueError as exc:
        raise ValueError(f"rawfile value not a number: {exc}") from exc
    if not np.all(np.isfinite(arr)):
        raise ValueError("rawfile contains non-finite values")
    return {n.lower(): arr[:, i] for i, n in enumerate(names)}


def parse_ascii_complex_raw(text: str) -> dict:
    """Parse an ngspice ASCII `.ac` rawfile into {vector name: complex array}.

    Raises ValueError on anything malformed (no header, wrong value count,
    non-finite numbers): bad data must fail loudly, never extrapolate.
    """
    import numpy as np

    if "Flags: complex" not in text:
        raise ValueError("rawfile is not a complex (ac) rawfile")
    m = re.search(r"No\. Variables:\s*(\d+)", text)
    p = re.search(r"No\. Points:\s*(\d+)", text)
    if not m or not p or "Variables:" not in text or "Values:" not in text:
        raise ValueError("rawfile header incomplete")
    nvar, npts = int(m.group(1)), int(p.group(1))
    head, _, body = text.partition("Values:")
    names = re.findall(r"^\t\d+\t(\S+)\t", head.split("Variables:", 1)[1], re.M)
    if len(names) != nvar:
        raise ValueError(f"rawfile declares {nvar} variables, found {len(names)}")
    pairs = re.findall(r"([-+0-9.eE]+|nan|inf|-inf),([-+0-9.eE]+|nan|inf|-inf)", body)
    if len(pairs) != nvar * npts:
        raise ValueError(
            f"rawfile has {len(pairs)} values, expected {nvar} x {npts} = {nvar * npts}"
        )
    arr = np.array([complex(float(a), float(b)) for a, b in pairs]).reshape(npts, nvar)
    if not np.all(np.isfinite(arr)):
        raise ValueError("rawfile contains non-finite values")
    return {n.lower(): arr[:, i] for i, n in enumerate(names)}


def read_raw(c: dict, k, problems: list[str]):
    """Parsed rawfile vectors of corner `c`, or None (with a problem appended)
    when the simulation failed or the rawfile is malformed."""
    diag = "; ".join(d.get("message", "")[:200] for d in c.get("diagnostics", []) if d.get("severity") == "error")
    raw = (c.get("artifacts") or {}).get("raw")
    if not raw or not Path(raw).is_file():
        problems.append(f"simulation failed for {fmt_key(k)}: {diag or 'no rawfile retained'}")
        return None
    try:
        return parse_ascii_real_raw(Path(raw).read_text())
    except ValueError as exc:
        problems.append(f"malformed data for {fmt_key(k)}: {exc}")
        return None


def persist_points(sub: Path, results: dict, arts: dict, report: dict, *, save, suffix: str) -> None:
    """One case's committed evidence: per-point logs, decks and `<stem><suffix>`
    traces (written by `save(metrics, path)`), plus the sanitised klt report."""
    for k, a in arts.items():
        stem = point_stem(k)
        if a["log"]:
            shutil.copyfile(a["log"], sub / f"{stem}.log")
        if a["deck"]:
            shutil.copyfile(a["deck"], sub / f"{stem}.cir")
        save(results[k], sub / f"{stem}{suffix}")
    (sub / "klt-report.json").write_text(json.dumps(sanitise_report(report), indent=1))


def check_rederive(sub: Path, results: dict, *, rederive, same, suffix: str, label: str,
                   rbad: list[str]) -> tuple[int, int]:
    """Re-extract every persisted point of `sub` from its committed trace
    (`rederive(path, key)`) and compare with the in-memory metrics via
    `same(a, b)`; mismatch / unreadable points are appended to `rbad`
    (prefixed `label` when non-empty). Returns (n_ok, n_all)."""
    pre = f"{label} " if label else ""
    n_ok = n_all = 0
    for k, m in results.items():
        n_all += 1
        try:
            m2 = rederive(sub / f"{point_stem(k)}{suffix}", k)
        except (ValueError, OSError) as exc:
            rbad.append(f"{pre}{fmt_key(k)}: {exc}")
            continue
        if same(m, m2):
            n_ok += 1
        else:
            rbad.append(f"{pre}{fmt_key(k)}")
    return n_ok, n_all


def meas(c: dict) -> dict:
    """klt's own `.meas` values of corner `c`, keyed by measurement name."""
    return {x["name"]: x.get("value") for x in c.get("measurements", [])}


def analyse_points(report: dict, want: list, *, extract, crosscheck) -> tuple[dict, dict, list[str]]:
    """Per-point metrics + artifacts from a klt report (`extract(vec)` ->
    metrics, `crosscheck(key, vals, metrics)` -> problems); list of failure strings."""
    problems: list[str] = []
    results: dict = {}
    arts: dict = {}
    seen = index_corners(report, want, problems)
    for k in want:
        c = seen.get(k)
        if c is None:
            problems.append(f"missing result for {fmt_key(k)}")
            continue
        vec = read_raw(c, k, problems)
        if vec is None:
            continue
        vals = meas(c)
        m = extract(vec)
        if m.valid:
            problems += crosscheck(k, vals, m)
        results[k] = m
        arts[k] = {
            "log": (c.get("artifacts") or {}).get("log"),
            "deck": (c.get("artifacts") or {}).get("deck"),
            "klt_meas": vals,
        }
    return results, arts, problems


def rederive_dat(path: Path, header: str, extract):
    """Re-run `extract` on a committed per-point `.dat` file (3 columns:
    time, vout, vinp) whose comment block carries the `header` line."""
    import numpy as np  # deferred: see save_point_data

    names = None
    with _open_text(path, "r") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line.startswith("#"):
                break
            if line[1:].strip() == header:
                names = header.split()
    if names is None:
        raise ValueError(f"{path}: no `{header}` column header")
    d = np.loadtxt(path, ndmin=2)
    if d.shape[1] != 3:
        raise ValueError(f"{path}: {d.shape[1]} columns, expected 3")
    return extract({"time": d[:, 0], "v(vout)": d[:, 1], "v(vinp)": d[:, 2]})


# --------------------------------------------------------------------------
# Frequency-domain extraction helpers (issue #337; hoisted from the CMRR driver)
# --------------------------------------------------------------------------


class ExtractionError(ValueError):
    pass


def check_axis(freq: "np.ndarray", n_expect: int | None = None) -> None:
    import numpy as np  # deferred: numpy-free at import time (see save_point_data)

    if freq.ndim != 1 or (n_expect is not None and freq.size != n_expect):
        raise ExtractionError(f"{freq.size} frequency points, expected {n_expect}")
    if not np.all(np.isfinite(freq)) or np.any(freq <= 0) or np.any(np.diff(freq) <= 0):
        raise ExtractionError("frequency axis not finite, positive and strictly increasing")


def same_axis(f1: "np.ndarray", f2: "np.ndarray") -> None:
    import numpy as np  # deferred: numpy-free at import time (see save_point_data)

    if f1.shape != f2.shape or np.any(np.abs(f1 / f2 - 1) > 1e-9):
        raise ExtractionError("excitations were run on different frequency axes")


def finite(*arrs: "np.ndarray") -> None:
    import numpy as np  # deferred: numpy-free at import time (see save_point_data)

    for a in arrs:
        if not np.all(np.isfinite(a)):
            raise ExtractionError("non-finite phasor data")


def db(x) -> "np.ndarray":
    import numpy as np  # deferred: numpy-free at import time (see save_point_data)

    return 20.0 * np.log10(np.abs(x))


def interp_db(freq: "np.ndarray", ydb: "np.ndarray", f: float) -> float:
    """Linear interpolation in (log10 f, dB); ValueError outside the sweep."""
    import numpy as np  # deferred: numpy-free at import time (see save_point_data)

    if f < freq[0] * (1 - 1e-9) or f > freq[-1] * (1 + 1e-9):
        raise ExtractionError(f"{f:g} Hz is outside the swept range")
    return float(np.interp(math.log10(f), np.log10(freq), ydb))


# --------------------------------------------------------------------------
# Grid-run plumbing (issue #337; hoisted from the CMRR driver)
# --------------------------------------------------------------------------


def run_grid_modes(pdk, work, args, modes: dict[str, dict], *, corners, temps, supplies,
                   materialise, with_servo, ac_request, testbench=None, guard=None):
    """One `klt sim` corner request per excitation. Raises KltError on a submit
    failure (no local fallback).

    The corner axes and the bench's `materialise` / `with_servo` /
    `ac_request` collaborators are explicit parameters: the shared copy reads
    no bench module global, so any rejection bench supplies its own axes
    alongside its own testbench and guard."""
    reports, reqs, walls = {}, {}, {}
    for mode, mp in modes.items():
        tb = materialise(work / mode, pdk, with_servo(mp), testbench=testbench, guard=guard)
        req = ac_request(tb, pdk, corners, temps, supplies)
        req["batch"] = batch_block(args)
        print(f"  submitting `{mode}` grid ({len(corners) * len(temps) * len(supplies)} points)...", flush=True)
        t0 = time.time()
        reports[mode] = run_klt_retrying(req, work / mode / "out", args.backend, work / mode,
                                         retries=args.batch_submit_retries, wait_s=args.batch_retry_wait_s)
        walls[mode] = time.time() - t0
        reqs[mode] = req
        r = remote_of(reports[mode])
        print(f"  `{mode}` done in {walls[mode]:.0f} s (job {r.get('job_id', 'local')})", flush=True)
    return reports, reqs, walls


def require_plotting() -> str | None:
    """Fail fast, BEFORE any grid is submitted, if matplotlib cannot import
    (e.g. a user-site numpy 2 shadowing a distro matplotlib built for numpy 1;
    `python3 -s` skips the user site). Returns an error message or None."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot  # noqa: F401
    except Exception as exc:  # noqa: BLE001 -- any import failure blocks the record
        return (f"matplotlib is not importable ({type(exc).__name__}: {str(exc)[:200]}); the record's plots "
                "cannot be written. Fix the Python environment (try `python3 -s ...`) before running the grid.")
    return None


def work_dir(args, prefix: str):
    """A temporary work directory, or the kept `--keep-work` one."""
    import contextlib

    if args.keep_work is None:
        return tempfile.TemporaryDirectory(prefix=prefix)
    args.keep_work.mkdir(parents=True, exist_ok=False)
    return contextlib.nullcontext(str(args.keep_work.resolve()))


def add_batch_args(ap, *, backend_help: str) -> None:
    """The `--backend` / `batch.*` CLI shared by every grid runner.

    Flag names and dests are the contract `batch_block()` and
    `run_klt_retrying` read; the parsed defaults must not change."""
    ap.add_argument("--backend", help=backend_help)
    ap.add_argument("--batch-runner-version-check", choices=["enforce", "warn"], default=None,
                    help="forward batch.runner_version_check (only meaningful on the batch backend)")
    ap.add_argument("--batch-capacity-wait-s", type=float, default=None,
                    help="forward batch.capacity_wait_s: wait this long for fleet capacity "
                    "instead of failing the submit immediately")
    ap.add_argument("--batch-submit-retries", type=int, default=0,
                    help="re-submit up to N times when the batch submit is refused for fleet "
                    "capacity / the shared concurrency cap (never changes backend)")
    ap.add_argument("--batch-retry-wait-s", type=float, default=120.0,
                    help="seconds between re-submits when --batch-submit-retries retries a "
                    "refused submit")


def add_grid_args(ap, *, grid_help: str) -> None:
    """The CLI shared by the single-grid transient runners."""
    ap.add_argument("--smoke", action="store_true", help="one nominal point, local, no record")
    add_batch_args(ap, backend_help=grid_help)


def add_common_args(ap) -> None:
    """The cmrr/psrr bench CLI: `add_batch_args` plus the two bench-specific flags.

    Hoisted out of run_cmrr.py so psrr stops loading a sibling driver to reach
    a CLI helper."""
    ap.add_argument("--smoke", action="store_true", help="nominal point, local, no record")
    add_batch_args(ap, backend_help="klt execution backend for the 45-point grids "
                   "(default: klt's own resolution, e.g. $KLT_SIM_BACKEND)")
    ap.add_argument("--keep-work", type=Path, default=None,
                    help="use this (new) directory as the work dir and keep it: grid reports, rawfiles and logs "
                    "survive a failed validation for diagnosis (never committed)")


def smoke_run(pdk: Pdk, nominal, run_unit, print_point, *, prefix: str) -> int:
    """`--smoke`: the nominal point only, local, no record."""
    import tempfile

    print(f"smoke test: {nominal} only, local, PDK={pdk.path}")
    with tempfile.TemporaryDirectory(prefix=prefix) as scratch:
        try:
            m, _, problems = run_unit("smoke", pdk, Path(scratch), {})
        except (KltError, RuntimeError) as exc:
            print(f"SMOKE TEST FAILED: {exc}")
            return 1
    if not m.valid or problems:
        print(f"SMOKE TEST FAILED: {m.reason or problems}")
        return 1
    print_point(m)
    print("smoke test OK (measurement valid; this experiment records evidence, it judges nothing)")
    return 0


def run_transient_grid(*, pdk: Pdk, args, here: Path, prefix: str, issue: int, tb_rel: str,
                       tb_path: Path, nominal, corners, temps, supplies, want,
                       materialise, make_request, analyse_report, meas_names: list[str],
                       run_controls, control_failures,
                       save_point_data, rederive, same_result,
                       build_plots, build_record, summarise, print_summary) -> int:
    """The full-grid run flow shared by the transient benches (issue #358).

    The `main()` orchestration hoisted out of `run_step_response.py` and
    `run_overdrive_recovery.py`, finishing the #299 hoist: allocate a record id,
    claim paths, build and run the ONE 45-point klt grid request, analyse, run
    the single-unit controls, persist the committed per-point data and
    re-derive it, snapshot, plots, record, finalize evidence, exit code. The
    runner passes its bench-specific pieces (scratch prefix, issue number,
    testbench, expected corner keys, extraction / controls / re-derivation
    callbacks, `build_record`, summary printer) and keeps its own `--smoke`
    handling. Append-only evidence: what is written is byte-identical to the
    pre-hoist runners.
    """
    record, stamp = allocate_record_id(REPO_ROOT)
    paths = claim_run_paths(here, record)  # fail early if this id was already used
    ngspice = ngspice_version()
    kver = klt_version()
    print(f"record {record}: {len(want)} points, PDK={pdk.path} (open_pdks {pdk.version}), klt {kver}")

    with tempfile.TemporaryDirectory(prefix=prefix) as scratch:
        work = Path(scratch)
        tb = materialise(work / "grid", pdk)
        req = make_request(tb, pdk, corners, temps, supplies)
        req["batch"] = batch_block(args)
        try:
            report = run_klt_retrying(req, work / "grid" / "out", args.backend, work / "grid",
                                      retries=args.batch_submit_retries, wait_s=args.batch_retry_wait_s)
        except KltError as exc:
            # Never fall back to a local grid.
            print(f"ERROR: the 45-point klt request could not be run: {str(exc)[-600:]}", file=sys.stderr)
            print("NO RECORD WRITTEN.", file=sys.stderr)
            return 2
        results, arts, problems = analyse_report(report, want)
        if problems:
            print("ERROR: the 45-point grid did not complete cleanly: " + "; ".join(problems[:8]), file=sys.stderr)
            print("NO RECORD WRITTEN.", file=sys.stderr)
            return 2
        backend_desc = describe_backend(report)
        print(f"  45 points ok ({backend_desc})")
        xchk_count = (sum(all(a["klt_meas"].get(n) is not None for n in meas_names) for a in arts.values()), len(arts))

        ctrls = run_controls(pdk, work)
        ctrl_bad = control_failures(ctrls)

        cdir = paths["corners"]
        cdir.mkdir(parents=True, exist_ok=False)
        persist_points(cdir, results, arts, report, save=save_point_data, suffix=".dat")
        rbad: list[str] = []
        n_ok, _n_all = check_rederive(cdir, results, rederive=lambda p, _k: rederive(p), same=same_result,
                                      suffix=".dat", label="", rbad=rbad)
        ccdir = cdir / "controls"
        ccdir.mkdir()
        copy_controls(ccdir, ctrls)

        dut_text = load_dut_text()
        dut_sha = sha256_text(dut_text)
        a0 = arts.get(nominal)
        snap = snapshot_text(record=record, issue=issue, req=req, dut_text=dut_text, tb_rel=tb_rel,
                             tb_text=tb_path.read_text(), nominal_deck=a0["deck"] if a0 else None)
        paths["snapshot"].parent.mkdir(parents=True, exist_ok=True)
        paths["snapshot"].write_text(snap)

        plots = build_plots(results, paths["plots"])
        md = build_record(
            record=record, stamp=stamp, pdk=pdk, ngspice=ngspice, klt_ver=kver, backend_desc=backend_desc,
            report=report, results=results, ctrls=ctrls, ctrl_bad=ctrl_bad, plots=plots, dut_sha=dut_sha,
            xchk_count=xchk_count, rederived=(n_ok, len(results), rbad),
        )
        paths["record"].parent.mkdir(parents=True, exist_ok=True)
        paths["record"].write_text(md)
        finalize_run_evidence(paths)

    print(f"wrote {paths['record']}")
    s = summarise(results)
    print_summary(s)
    rc = 0
    if rbad:
        print("RE-DERIVATION MISMATCH: " + "; ".join(rbad[:6]))
        rc = 1
    if ctrl_bad:
        print("CONTROL PROBLEMS:")
        for x in ctrl_bad:
            print(f"  - {x}")
        rc = 1
    if s.n_invalid:
        rc = 1
    return rc


def snapshot_text(*, record: str, issue: int, req: dict, dut_text: str, tb_rel: str, tb_text: str,
                  nominal_deck: str | None) -> str:
    """The committed netlist snapshot: conditions, DUT, testbench, nominal deck."""
    lines = [
        f"* netlist snapshot for record {record} (issue #{issue})",
        "* Reproduces the measured design: DUT contents, testbench, conditions.",
        "* ---- conditions: klt sim request ----",
    ]
    lines += ["* " + ln for ln in json.dumps({k: v for k, v in req.items() if k != "netlist"}, indent=1).splitlines()]
    lines += ["", "* ---- DUT: design/netlist/opamp_two_stage.spice, wrapper-normalised (file opamp_two_stage.dut.spice) ----",
              dut_text, f"* ---- testbench: {tb_rel} (verbatim) ----", tb_text]
    if nominal_deck:
        lines += ["* ---- klt-generated deck of the nominal point ----"]
        lines += ["* | " + ln for ln in Path(nominal_deck).read_text().splitlines()] + [""]
    return "\n".join(lines)


def copy_controls(ccdir: Path, ctrls: list, *, name=lambda c: c.name) -> None:
    """Copy each control run's log / deck into `ccdir` as `<name>.log|.cir`."""
    for c in ctrls:
        for kind, src in c.files.items():
            if src and Path(src).is_file():
                shutil.copyfile(src, ccdir / f"{name(c)}.{'log' if kind == 'log' else 'cir'}")


def run_unit(name: str, pdk: Pdk, work: Path, overrides: dict, *, nominal, materialise, make_request, analyse_report):
    """The nominal point as its own single-unit `klt sim`, LOCAL (allowed by
    the host rules; the 45-point grid never takes this path)."""
    wd = work / name
    tb = materialise(wd, pdk, **overrides)
    proc, temp, vdd = nominal
    req = make_request(tb, pdk, [proc], [temp], [vdd])
    rep = run_klt(req, wd / "out", "local", wd)
    res, arts, problems = analyse_report(rep, [nominal])
    if nominal not in res:
        raise KltError("; ".join(problems))
    return res[nominal], arts[nominal], problems


def run_controls(pdk: Pdk, work: Path, *, controls, control_cls, run_unit) -> list:
    """Run every `(name, description, overrides)` control as a single unit."""
    out = []
    for name, desc, ov in controls:
        cr = control_cls(name, desc)
        try:
            m, a, _ = run_unit(name, pdk, work, ov)
            cr.metrics, cr.files = m, {"log": a["log"], "deck": a["deck"]}
        except (KltError, KeyError, RuntimeError) as exc:
            cr.error = str(exc)[:300]
        out.append(cr)
    return out


# --------------------------------------------------------------------------
# Monte Carlo runner helpers shared by the psrr-mc / cmrr-mc / offset-mc runners
# --------------------------------------------------------------------------

#: A shard whose launch the fleet refused (shared concurrency cap or Spot
#: capacity) comes back as `lost_shard` units, not a submit error, and
#: `batch.capacity_wait_s` does not wait out the concurrency cap
#: (2AMLogic/klayout-tools#2917). Such a run is re-submitted whole (still
#: through `klt sim`, never locally), up to `--batch-submit-retries` times.
#: Substrings of a lost-shard diagnostic that mark a transient capacity refusal.
LOST_SHARD_TRANSIENT = ("already running", "BATCH_MAX_CONCURRENT_INSTANCES", "batch_no_capacity", "no capacity")


def lost_shard_refusals(report: dict) -> int:
    """Units lost because a shard's fleet launch was refused for capacity or
    the shared concurrency cap (nothing ran for them; re-submittable)."""
    n = 0
    for c in report.get("corners", []):
        for d in c.get("diagnostics", []) or []:
            msg = str(d.get("message", ""))
            if (d.get("code") == "lost_shard" or "shard lost" in msg) and any(t in msg for t in LOST_SHARD_TRANSIENT):
                n += 1
                break
    return n


def run_klt_resubmitting(req: dict, grid_dir: Path, args) -> tuple[dict, int, int]:
    """Run an already-prepared sharded request, re-submitting it WHOLE while
    its report says a shard's fleet launch was refused (`lost_shard_refusals`):
    up to `args.batch_submit_retries` re-submits, `args.batch_retry_wait_s`
    apart, attempt `i` reporting into `grid_dir / f"out{i}"`.

    Every attempt is the same request through `run_klt_retrying` on
    `args.backend`; the backend never changes between attempts. A refused
    SUBMIT keeps its own retries inside each attempt, and klt derives every
    seed in the client, so a re-submit changes no sample's value. A
    `KltError` from an attempt propagates.

    Returns `(last report, re-submits made, units still refused in it)`. A
    nonzero last value means the budget ran out; what that means for the run
    is the calling driver's decision (issue #648).
    """
    retries, wait_s = args.batch_submit_retries, args.batch_retry_wait_s
    for attempt in range(retries + 1):
        report = run_klt_retrying(req, grid_dir / f"out{attempt}", args.backend, grid_dir,
                                  retries=retries, wait_s=wait_s)
        lost = lost_shard_refusals(report)
        if not lost or attempt == retries:
            break
        print(f"  {lost} units lost to a refused shard launch (attempt {attempt + 1}/{retries + 1}); "
              f"re-submitting the request in {wait_s:g}s", flush=True)
        time.sleep(wait_s)
    return report, attempt, lost


def remote_jobs(report: dict) -> list[dict]:
    """The fleet job block(s) of a report: one `environment.remote` block, or
    its `fleet[]` entries for a sharded run (`None` for a lost shard)."""
    r = remote_of(report)
    if "fleet" in r:
        return [e or {} for e in r.get("fleet") or []]
    return [r] if r else []


def state_phrase(job: dict) -> str:
    """``state `x``` plus klt's own `exit_reason` discriminator when the state
    is not success, so a verdict exit code reads differently from a runner
    crash. Renders klt's fields verbatim (exit code, report status, the
    nothing-checked reasons, the unit pass counts) and interprets none of
    them, so a future klt exit code needs no change here. A report whose state
    is not success and that carries no `exit_reason` says so explicitly."""
    state = job.get("state")
    if state == "done":
        return "state `done`"
    er = job.get("exit_reason")
    if er == {}:
        return f"state `{state}` (`exit_reason` present but empty)"
    if not er:
        return f"state `{state}` (no `exit_reason` in the report)"
    parts: list[str] = []
    units_seg = None
    if er.get("exit_code") is not None:
        parts.append(f"exit {er['exit_code']}")
    if er.get("report_status"):
        parts.append(f"report_status `{er['report_status']}`")
    reasons = er.get("nothing_checked_reasons") or []
    if reasons:
        parts.append("nothing checked: " + ", ".join(f"`{r}`" for r in reasons))
    units = er.get("units") or {}
    by = units.get("by_status") or {}
    if by:
        pass_n, total = by.get("pass"), units.get("total")
        if pass_n is not None:
            head = f"{pass_n}/{total} pass" if total is not None else f"{pass_n} pass"
            units_seg = "units " + head + "".join(f", {n} {s}" for s, n in sorted(by.items()) if s != "pass")
        else:
            units_seg = "units " + ", ".join(f"{n} {s}" for s, n in sorted(by.items()))
    if not parts and not units_seg:
        return f"state `{state}` (`exit_reason` carries no exit fields)"
    body = "; ".join(seg for seg in (", ".join(parts), units_seg) if seg)
    return f"state `{state}` ({body})"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def request_for_snapshot(req: dict) -> dict:
    """Copy of a klt request as recorded in a netlist snapshot: basename `netlist`, no host `models.pdk_root`."""
    r = json.loads(json.dumps(req))
    r["netlist"] = Path(r["netlist"]).name
    r.get("models", {}).pop("pdk_root", None)
    return r


def write_mc_snapshot(path: Path, *, title: str, tb_label: str, tb_text: str, dut_text: str, ctl_dut: str,
                      control_mirror: tuple, reqs: dict[str, dict]) -> None:
    """Write the netlist snapshot of a CMRR/PSRR Monte Carlo record: testbench, DUT, control-line, requests."""
    L = [f"* netlist snapshot for {title}",
         f"* ---- committed testbench ({tb_label}) ----"]
    L += [f"* | {ln}" for ln in tb_text.splitlines()]
    L += [f"* ---- DUT include (wrapper-normalised export), sha256 {sha256_text(dut_text)[:16]} ----"]
    L += [f"* | {ln}" for ln in dut_text.splitlines()]
    L += [(f"* ---- negative-control DUT copy ({control_mirror[0]} {control_mirror[1]} changed), sha256 "
           f"{sha256_text(ctl_dut)[:16]}: the changed line ----")]
    L += [f"* | {ln}" for ln in ctl_dut.splitlines() if ln.lower().startswith(control_mirror[0].lower() + " ")]
    for tag, req in reqs.items():
        L += [f"* ---- klt request `{tag}` ----"] + [
            f"* | {ln}" for ln in json.dumps(request_for_snapshot(req), indent=2).splitlines()]
    path.write_text("\n".join(L) + "\n")


def exec_line(tag: str, rep: dict, wall: float) -> str:
    r = remote_of(rep)
    env = rep.get("environment") or {}
    eng_s = f"{env.get('engine', 'ngspice')} {env.get('engine_version', '')}".strip()
    if not r:
        return f"  - `{tag}`: backend `local`; engine `{eng_s}`; wall {wall:.0f} s"
    return (f"  - `{tag}`: backend `{r.get('provider')}`, job `{r.get('job_id')}`, "
            f"{'Spot ' if r.get('spot') else ''}{r.get('instance_type', '')}, {state_phrase(r)}, "
            f"runner klt `{r.get('runner_klt_version')}` vs client `{r.get('client_klt_version')}` "
            f"(compatibility `{r.get('runner_compatibility')}`); engine `{eng_s}`; wall {wall:.0f} s")


def as_mc(rep: dict) -> dict:
    """A non-MC single-unit report, dressed as sample 0 (smoke test only)."""
    for c in rep.get("corners", []):
        if not c.get("monte_carlo"):
            c["monte_carlo"] = {"sample_index": 0}
    return rep


def fmt_digits(x: float, nd: int = 2) -> str:
    return "n/a" if not math.isfinite(x) else f"{x:.{nd}f}"
