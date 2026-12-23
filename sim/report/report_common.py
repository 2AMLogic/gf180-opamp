"""Split out of characterization_report.py (issue #219); moved verbatim, no logic changes."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path


SCHEMA = 1
HERE = Path(__file__).resolve().parent
DEFAULT_ROOT = HERE.parent.parent
DEFAULT_MANIFEST = HERE / "selection.json"
OUT_DIR_REL = "sim/reports"
OUT_NAME = "characterization-report"
DUT_REL = "design/netlist/opamp_two_stage.spice"

EXPERIMENTS = ["gain-gbw-pm", "gain-gbw-pm-mc", "offset-mc", "noise", "cmrr", "cmrr-mc", "psrr", "psrr-mc", "slew-swing-power", "input-common-mode"]
#: Experiments whose rows may come from different records: a record may judge
#: only a subset of the rows (e.g. a single-figure re-run), so the manifest
#: entry may be an object {row: record path}, naming the record each row is
#: taken from (rows a record also judged but is not selected for are ignored).
MULTI_RECORD = {"slew-swing-power": ("power", "slew", "swing")}
#: Side-study records that live beside an experiment's grid records but never
#: judge its spec rows (matched on the record's title line), so `--latest`
#: must not select them: the gain-gbw-pm RZ x CC passive-corner study
#: (`run_gain_gbw_pm.py --passive-corners`, issue #70) and the slew/swing/power
#: one (`run_slew_swing_power.py --passive-corners`, issue #97). The offset
#: Monte Carlo PVT-grid record (`run_offset_mc.py --grid full`, issue #106) is
#: NOT a side study: the offset extractor reads its per-point layout (issue #120).
#: The PSRR RZ x CC study (`run_psrr.py --passive-corners`, issue #155) is a
#: side study too: `--latest` keeps selecting the PSRR grid record, and the
#: study is reported only when selected explicitly under its bound-free
#: SUPPLEMENTARY key (issue #173).
STUDY_TITLES = {
    "gain-gbw-pm": ("# gain/GBW/PM passive-corner study",),
    "slew-swing-power": ("# slew/swing/power passive-corner study",),  # issue #97
    "psrr": ("# PSRR passive-corner study",),  # issue #155; bound-free supplementary adapter, issue #173
}
#: Records `--latest` never selects by recency although they are the newest record of
#: their experiment (issue #240). They replace the pin-wide `PENDING_PDK_PINS` skip the
#: report used while it still selected the c6d73a3 set: each is a committed record that
#: stays unselected for a reason of its own, and a hand selection in `selection.json`
#: is judged by the report like any other record.
DEFERRED_RECORDS = {
    "sim/cmrr-mc/records/20261115-185812-3ece683.md":
        "the report has no cmrr-mc grid extractor (issue #98; see the note at the end of sim/README.md)",
    "sim/psrr-mc/records/20261108-220319-bb1a6a0.md":
        "a new campaign, not a re-pin counterpart (issue #190); the report selects the nominal record",
}
CORNER_ORDER = ["typical", "ff", "ss", "fs", "sf"]
ARTIFACTS_REL = "manifests/artifacts"
FULL_GRID = 45


class ReportError(Exception):
    """Selection / record problem: exit 2 with a clear message."""


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# retained evidence: where its bytes are and what pins them
# --------------------------------------------------------------------------
#: How a retained evidence file is pinned. Operator ruling on #240 (2026-12-06), option a:
#: CI stays offline and the #271 rule keeps run bytes out of git, so a file whose bytes are
#: only in the artifact store is verified against its manifest sha256 entry there; report
#: numbers are re-derived from bytes only where the bytes are present.
PIN_COMMITTED = "committed bytes"
PIN_TWIN = "tracked byte-identical copy"
PIN_MANIFEST = "artifact manifest"

_EVIDENCE_PATH = re.compile(r"^sim/([^/]+)/corners/([^/]+)/")
_REL_PATH = r"sim/[A-Za-z0-9_./+-]+"
_SHA64 = re.compile(r"^[0-9a-f]{64}$")
_RID = r"[0-9a-f]{8}-[0-9a-f]{6}-[0-9a-f]{7}"
_STORED_ROW = re.compile(r"^\| `(" + _REL_PATH + r")` \| ([0-9]+) \| `([0-9a-f]{64})` \|$", re.M)
#: `## Stored evidence` declarations that a run's file is NOT in the store because its bytes
#: are already tracked for another record: a table row, a prose line, and the count-only
#: summary the writer emits when the identical files are not listed.
_TWIN_ROW = re.compile(r"^[|] `(" + _REL_PATH + r")` [|] `(" + _REL_PATH + r")` [|] [0-9]+ [|] `([0-9a-f]{64})` [|]$", re.M)
_TWIN_PROSE = re.compile(r"`(corners/[A-Za-z0-9_./+-]+)` [(]sha256 `([0-9a-f]{64})`[)] is byte-identical to the "
                         r"tracked `(" + _REL_PATH + r")`")
_TWIN_SUMMARY = re.compile(r"^[0-9]+ further files of this run are byte-identical [(]same size and sha256[)] to files "
                           r"already tracked in git [(]([^)]*)[))] and are not duplicated in the store; they are not "
                           r"listed here[.]$", re.M)
_TWIN_RUN = re.compile(r"[0-9]+ in (" + _RID + r")")


class Retained:
    """One retained evidence file of a record: its cited path, its pin, and its bytes when
    this checkout holds them (`path`, else None)."""

    def __init__(self, rel: str, sha256: str, pinned_by: str, read_from: str | None = None,
                 manifest: str | None = None, path: Path | None = None):
        self.rel, self.sha256, self.pinned_by = rel, sha256, pinned_by
        self.read_from, self.manifest, self.path = read_from, manifest, path

    @property
    def present(self) -> bool:
        """The bytes are in this checkout, so a cross-check can re-derive from them."""
        return self.path is not None

    def report(self) -> dict:
        d = {"pinned_by": self.pinned_by}
        if self.read_from:
            d["read_from"] = self.read_from
        if self.manifest:
            d["manifest"] = self.manifest
        return d

    def identity(self, samples: int, points: int) -> dict:
        """The `retained` block every per-sample cross-check reports."""
        return {"path": self.rel, "sha256": self.sha256, "samples": samples, "points": points, **self.report()}

    def fetch_command(self) -> str:
        """Fetch this manifest entry into its cited path from the repository root."""
        selector = shlex.quote(f"{self.manifest}#{self.rel}")
        parent = shlex.quote(str(Path(self.rel).parent))
        return f"mkdir -p {parent} && klt artifact get {selector} -o {shlex.quote(self.rel)}"


def retained_set(pins: list) -> dict:
    """The pin a set of retained files share, and the one tracked directory they were read
    from when every file is a declared byte-identical copy there (else no `read_from`)."""
    kinds = sorted({p.pinned_by for p in pins})
    d = {"pinned_by": kinds[0] if len(kinds) == 1 else "mixed"}
    dirs = {p.read_from.rsplit("/", 1)[0] for p in pins if p.read_from}
    if d["pinned_by"] == PIN_TWIN and len(dirs) == 1:
        d["read_from"] = dirs.pop()
    manifests = {p.manifest for p in pins if p.manifest}
    if d["pinned_by"] == PIN_MANIFEST and len(manifests) == 1:
        d["manifest"] = manifests.pop()
    return d


def retained_figure(what: str, rv: dict, info: str = "", noun: str = "points") -> dict:
    """The cross-check figure of a record's retained per-sample evidence (never a verdict).

    Committed or tracked-identical bytes were re-derived and agree with the record; a file
    that is only in the artifact store is reported as pinned by its manifest entry. Which of
    the two applies follows the pin, so the report does not depend on whether the host that
    builds it holds the stored bytes (a host that does asks for the full re-derivation with
    `--require-retained`)."""
    base = f"{rv['samples']} samples at {rv['points']} {noun}"
    if rv["pinned_by"] == PIN_MANIFEST:
        return {"label": f"{what} pinned by the artifact manifest (re-derived only where the stored bytes are "
                         f"present){info}",
                "value": f"{base} as the record states them ({rv['path']}, sha256 {rv['sha256'][:16]}, pinned by "
                         f"{rv['manifest']})", "corner": None}
    return {"label": f"{what} re-derived from the retained samples{info}",
            "value": f"{base} agree with the record ({rv['path']}, sha256 {rv['sha256'][:16]}"
                     + (f"; read from {rv['read_from']}" if rv.get("read_from") else "") + ")", "corner": None}


def stored_twins(text: str, exp: str) -> dict:
    """Parse the record's stored-file pins and tracked copies (issue #271).

    `stored` maps stored paths to (sha256, size), `exact` maps explicit twins to
    (tracked path, sha256), and `runs` lists the runs named in a count-only twin summary.
    """
    sec = section(text, "Stored evidence")
    stored = {m.group(1): (m.group(3), int(m.group(2))) for m in _STORED_ROW.finditer(sec)}
    exact = {m.group(1): (m.group(2), m.group(3)) for m in _TWIN_ROW.finditer(sec)}
    for m in _TWIN_PROSE.finditer(sec):
        exact[f"sim/{exp}/{m.group(1)}"] = (m.group(3), m.group(2))
    runs = []
    for m in _TWIN_SUMMARY.finditer(sec):
        runs += [r for r in _TWIN_RUN.findall(m.group(1)) if r not in runs]
    return {"stored": stored, "exact": exact, "runs": runs}


def _manifest_entries(root: Path, mp: Path) -> dict | None:
    if not mp.is_file():
        return None
    try:
        doc = json.loads(mp.read_text())
    except ValueError as e:
        raise ReportError(f"{posix_rel(mp, root)} is not valid JSON: {e}") from e
    entries = doc.get("entries") if isinstance(doc, dict) else None
    if not isinstance(entries, list) or doc.get("schema_version") != 1:
        raise ReportError(f"{posix_rel(mp, root)} is not {{schema_version: 1, entries: [...]}}")
    by_name = {}
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            by_name.setdefault(entry["name"], entry)
    return by_name


def manifest_entry(root: Path, rel: str, cache: dict | None = None) -> tuple:
    """Return the manifest path and its entry for a run file, if present.

    A caller resolving a set of files can share an index for that operation.
    """
    m = _EVIDENCE_PATH.match(rel)
    if not m:
        return None, None
    mp = root / ARTIFACTS_REL / f"{m.group(1)}-{m.group(2)}.manifest.json"
    if cache is None:
        entries = _manifest_entries(root, mp)
    else:
        if mp not in cache:
            cache[mp] = _manifest_entries(root, mp)
        entries = cache[mp]
    if entries is None:
        return None, None
    entry = entries.get(rel)
    if entry is not None:
        sha = entry.get("sha256")
        if (not isinstance(sha, str) or not _SHA64.fullmatch(sha)
                or type(entry.get("size")) is not int or entry["size"] <= 0
                or not isinstance(entry.get("uri"), str) or not entry["uri"].endswith(sha)):
            raise ReportError(f"{posix_rel(mp, root)}: the entry naming {rel} is not a well-formed evidence pin")
    return mp, entry


def resolve_retained(root: Path, rel: str, label: str, twins: dict | None = None, what: str = "evidence",
                     *, manifest_cache: dict | None = None) -> Retained:
    """Locate a record's retained evidence file and establish what pins it.

    A named stored file requires its manifest entry. Validate any cited bytes against
    their manifest entry or declared tracked copy, keeping the same pin whether or not
    the cited bytes are present. Otherwise use the committed bytes at the cited path.
    """
    twins = twins or {}
    stored = twins.get("stored", {}).get(rel)
    _, twin_sha = twins.get("exact", {}).get(rel, (None, None))
    mp, entry = manifest_entry(root, rel, manifest_cache)
    if stored is not None and entry is None:
        raise ReportError(f"{label}: retained {what} is missing: {rel} (the record lists it as stored, "
                          "but its artifact manifest entry is missing)")
    if entry is not None:
        manifest = posix_rel(mp, root)
        if ((stored is not None and stored != (entry["sha256"], entry["size"]))
                or (twin_sha is not None and twin_sha != entry["sha256"])):
            raise ReportError(f"{label}: artifact manifest entry for {rel} ({manifest}) "
                              "disagrees with the selected record's evidence pin")
    p = root / rel
    sha = sha256_file(p) if p.is_file() else None
    if entry is not None:
        if sha is not None and entry["sha256"] != sha:
            raise ReportError(f"{label}: {rel} hashes to {sha[:16]} but its artifact manifest entry "
                              f"({posix_rel(mp, root)}) pins {entry['sha256'][:16]}: these are not the stored bytes")
        return Retained(rel, entry["sha256"], PIN_MANIFEST, manifest=manifest, path=p if sha is not None else None)
    if sha is not None and twin_sha is not None and twin_sha != sha:
        raise ReportError(f"{label}: {rel} hashes to {sha[:16]} but the record's byte-identical copy "
                          f"declaration pins {twin_sha[:16]}")
    twin = _declared_twin(root, rel, twins, label, what)
    if twin is not None:
        tp, declared = twin
        tracked_sha = sha256_file(tp)
        if declared is not None and declared != tracked_sha:
            raise ReportError(f"{label}: {posix_rel(tp, root)} is declared byte-identical to {rel} "
                              f"(sha256 {declared[:16]}) but hashes to {tracked_sha[:16]}")
        if sha is not None and sha != tracked_sha:
            raise ReportError(f"{label}: {rel} hashes to {sha[:16]} but its declared byte-identical copy "
                              f"{posix_rel(tp, root)} hashes to {tracked_sha[:16]}")
        return Retained(rel, tracked_sha, PIN_TWIN, read_from=posix_rel(tp, root), path=tp)
    if sha is not None:
        return Retained(rel, sha, PIN_COMMITTED, path=p)
    raise ReportError(f"{label}: retained {what} is missing: {rel} (not in the checkout, no tracked "
                      "byte-identical copy declared, and no entry in manifests/artifacts/)")


def _declared_twin(root: Path, rel: str, twins: dict, label: str, what: str) -> tuple | None:
    if rel in twins.get("exact", {}):
        tracked, sha = twins["exact"][rel]
        if not (root / tracked).is_file():
            raise ReportError(f"{label}: retained {what} is missing: {rel} (declared byte-identical to the "
                              f"tracked {tracked}, which is not in the checkout)")
        return root / tracked, sha
    m = _EVIDENCE_PATH.match(rel)
    runs = twins.get("runs", []) if m else []
    for rid in runs:
        cand = root / (f"sim/{m.group(1)}/corners/{rid}/" + rel[m.end():])
        if cand.is_file():
            return cand, None
    if runs:
        raise ReportError(f"{label}: retained {what} is missing: {rel} (declared byte-identical to the tracked "
                          f"same-named files of {', '.join(runs)}, which are not in the checkout)")
    return None


def retained_rows(root: Path, rel: str, need, label: str, kind: str = "sample",
                  derives: str = "statistics", twins: dict | None = None,
                  require: bool = False) -> tuple:
    """Load a record's retained per-sample CSV for a report crosscheck: (pin, fieldnames, rows).

    `rows` is None when the bytes are not in this checkout but an artifact manifest entry
    pins them: the caller then reports the manifest's sha256 instead of re-deriving, and
    says so in the report. `require` refuses that case (a host that holds the bytes asks for
    the full check). Raises ReportError when the file is absent with no pin, or lacks a
    column in `need`; the caller parses the rows and keeps its own semantic checks.
    `kind` / `derives` only word the missing-file message."""
    pin = resolve_retained(root, rel, label, twins, f"per-{kind} evidence")
    if not pin.present:
        if require:
            raise ReportError(f"{label}: {rel} is pinned by {pin.manifest} but its bytes are not in this "
                              "checkout and --require-retained was given (fetch them with "
                              f"`{pin.fetch_command()}`)")
        return pin, None, None
    p = pin.path
    with p.open(newline="") as fh:
        rd = csv.DictReader(fh)
        fields = rd.fieldnames
        if not fields or any(f not in fields for f in need):
            raise ReportError(f"{label}: {rel} lacks the columns it needs: {list(need)}")
        rows = list(rd)
    return pin, fields, rows


def reject_stray_sample(label: str, rel: str, k: tuple, idx: int, known, seen: set) -> None:
    """Shared per-sample identity checks of the Monte Carlo crosschecks: the sample's grid point
    must be one the record states (`known`), and its (point, index) must not repeat."""
    if k not in known:
        raise ReportError(f"{label}: {rel}: sample at unexpected grid point {fmt_point(*k)}")
    if (k, idx) in seen:
        raise ReportError(f"{label}: {rel}: duplicate sample index {idx} at {fmt_point(*k)}")


def posix_rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def section(text: str, heading_prefix: str) -> str:
    """Body of the first '## <heading_prefix>...' section ('' if absent)."""
    m = re.search(r"^## " + re.escape(heading_prefix) + r".*$", text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    n = re.search(r"^## ", rest, re.M)
    return rest[: n.start()] if n else rest


def header_of(text: str) -> str:
    m = re.search(r"^## ", text, re.M)
    return text[: m.start()] if m else text


def record_pdk_pin(text: str):
    """The open_pdks sha a record states on its PDK header line, or None."""
    line = re.search(r"^- \*\*PDK[^*]*\*\*:.*$", header_of(text), re.M)
    m = re.search(r"open_pdks `([0-9a-f]{40})`", line.group(0)) if line else None
    return m.group(1) if m else None


def corner_sort_key(c: str):
    return (CORNER_ORDER.index(c) if c in CORNER_ORDER else len(CORNER_ORDER), c)


def fmt_point(proc: str, t: str, v: str) -> str:
    return f"{proc} / {t} C / {v} V"


# --------------------------------------------------------------------------
# header provenance
# --------------------------------------------------------------------------
def parse_provenance(text: str, label: str) -> dict:
    head = header_of(text)
    dut = re.search(r"^- \*\*DUT\*\*:.*$", head, re.M)
    if not dut:
        raise ReportError(f"{label}: no '- **DUT**' header line (cannot establish DUT identity)")
    hexes = re.findall(r"`([0-9a-f]{64}|[0-9a-f]{16})`", dut.group(0))
    if not hexes:
        raise ReportError(f"{label}: DUT line carries no sha256 / 16-hex prefix")
    dut_hash = hexes[0]
    pdk_line = re.search(r"^- \*\*PDK[^*]*\*\*:.*$", head, re.M)
    pdk = None
    if pdk_line:
        m = re.search(r"open_pdks `([0-9a-f]{40})`", pdk_line.group(0))
        pdk = m.group(1) if m else None
    client_pdk = None
    m = re.search(r"open_pdks ([0-9a-f]{40}) \(search root", head)
    if m:
        client_pdk = m.group(1)
    ngl = re.search(r"ngspice-(\d+)", head)
    eng = re.search(r"(?:engine(?: as run by klt)?:? `|engine `)ngspice (\d+)`", head)
    if not eng:
        eng = re.search(r"`ngspice (\d+)`", head)
    klt = re.search(r"klt `klt ([^`]+)`", head)
    backend = re.search(r"backend `([^`]+)`", head)
    return {
        "dut_sha256": dut_hash,
        "dut_prefix": dut_hash[:16],
        "pdk_open_pdks": pdk,
        "pdk_client_resolved": client_pdk,
        "ngspice_local": ngl.group(1) if ngl else None,
        "ngspice_engine": eng.group(1) if eng else None,
        "klt_client": klt.group(1) if klt else None,
        "backend": backend.group(1) if backend else None,
        "fleet_runner_mismatch": bool(re.search(r"compatibility `mismatch`|runner klt `[^`]+` vs client", head)),
    }


# --------------------------------------------------------------------------
# coverage
# --------------------------------------------------------------------------
_PT_SLASH = re.compile(r"^\| (\w+) / (-?\d+) C / ([\d.]+) V \|", re.M)
_PT_GAIN = re.compile(r"^\| `(\w+)` \| (-?\d+) \| ([\d.]+) \|", re.M)


def coverage_of(points: set) -> dict:
    return {
        "points": len(points),
        "corners": sorted({p[0] for p in points}, key=corner_sort_key),
        "temps_c": sorted({int(p[1]) for p in points}),
        "vdd_v": sorted({p[2] for p in points}, key=float),
    }


def grid_points(text: str, kind: str) -> set:
    rx = _PT_GAIN if kind == "gain" else _PT_SLASH
    return {m.groups() for m in rx.finditer(text)}


def coverage_text(c: dict) -> str:
    if "mc_samples_per_corner" in c:
        return (f"{len(c['corners'])} MOS corners ({', '.join(c['corners'])}) x "
                f"N={c['mc_samples_per_corner']} mismatch samples at {c['temps_c'][0]} C, "
                f"{c['vdd_v'][0]} V only ({c['points']} corner points)")
    tail = (f", N={c['mc_samples_per_point']} mismatch samples per point" if "mc_samples_per_point" in c else "")
    return (f"{len(c['corners'])} MOS corners ({', '.join(c['corners'])}) x "
            f"{len(c['temps_c'])} T ({', '.join(str(t) for t in c['temps_c'])} C) x "
            f"{len(c['vdd_v'])} VDD ({', '.join(c['vdd_v'])} V) = {c['points']} points" + tail)


# --------------------------------------------------------------------------
# per-experiment extraction
# --------------------------------------------------------------------------
def common_limitations(text: str, prov: dict, cov: dict) -> list:
    lim = []
    if "res_typical" in text:
        lim.append("passives at typical only in this record: it does not sweep RZ/CC passive corners")
    if prov["fleet_runner_mismatch"]:
        lim.append("fleet runner klt version differs from the client's (compatibility mismatch)")
    if cov["points"] != FULL_GRID and "mc_samples_per_corner" not in cov:
        lim.append(f"partial grid: {cov['points']} of {FULL_GRID} PVT points")
    return lim


def clean_md(s: str) -> str:
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return re.sub(r"\s+", " ", s.replace("**", "").replace("`", "")).strip()


def split_cells(line: str) -> list:
    # split on pipes not inside backticks
    cells, cur, tick = [], "", False
    for ch in line.strip().strip("|"):
        if ch == "`":
            tick = not tick
        if ch == "|" and not tick:
            cells.append(cur.strip()); cur = ""
        else:
            cur += ch
    cells.append(cur.strip())
    return cells


#: In-row tag of a decision-record proposal that is not yet ratified (e.g. the
_FP_LINE = re.compile(r"^- \*\*Measurement fingerprint\*\*: version (\d+), sha256 `([0-9a-f]{64})`", re.M)
_FP_BLOCK = re.compile(r"^## Measurement fingerprint inputs\n.*?^```json\n(.*?)\n```", re.M | re.S)


def parse_fingerprint(text: str, label: str) -> dict | None:
    """The record's own fingerprint claim, verified against its retained inputs.

    None = the record predates fingerprinting (freshness unknown). A record
    that states a fingerprint must retain inputs that hash to it.
    """
    m = _FP_LINE.search(header_of(text))
    if not m:
        return None
    b = _FP_BLOCK.search(text)
    if not b:
        raise ReportError(f"{label}: states a measurement fingerprint but retains no inputs block")
    try:
        inputs = json.loads(b.group(1))
    except ValueError as e:
        raise ReportError(f"{label}: measurement fingerprint inputs are not valid JSON: {e}") from e
    h = _harness().measurement_fingerprint(inputs)
    if h != m.group(2):
        raise ReportError(f"{label}: retained measurement-fingerprint inputs hash to {h[:16]}, "
                          f"not the stated {m.group(2)[:16]} (record altered or corrupt)")
    return {"version": int(m.group(1)), "sha256": m.group(2), "inputs": inputs}


def _harness():
    sys.path.insert(0, str(HERE.parent))
    try:
        import harness
    finally:
        sys.path.pop(0)
    return harness
