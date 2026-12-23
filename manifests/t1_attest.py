#!/usr/bin/env python3
"""Artifact-anchored attestations for signoff T1 items 1, 2, 9 and 10 (issues
#160, #241), and the manifest pins of the layout evidence (items 3, 4, 7 and
11).

klt 0.8.0 accepts, for items 1, 2, 9 and 10, a `generic` envelope that declares
`t1_item`, names the audited artifact in `provenance.input.path` with its
content hash, and is pinned by the same hash in the block manifest.  This
script owns the four audited artifacts (inventories under manifests/attest/)
and the four envelopes beside them.

Items 3, 4 and 11 cite klt's own reports under layout/opamp_two_stage/, which
layout/opamp_two_stage/regen.sh writes.  This script only pins them: each
cited report must carry a passing verdict on the committed GDS.

Item 7 cites the `klt pex` envelope of sim/post-layout/ (issue #279), which
sim/post-layout/run_pex.py writes.  Again only pinned, but the pin is tighter
because a pex report is only evidence for THIS block while it compares THIS
design: it must pass on the committed core GDS, its extracted netlist and its
schematic reference must be the committed files it names, its device bodies
must be biased (a floating body makes the resimulation physically wrong, and
`klt signoff` reports but does not grade that), and the pinned grader build
must have produced it.

The envelope `status` is an assertion, so this script derives it: every check
below is evaluated mechanically against the working tree, and if any check
fails nothing is written (write mode) or the run fails (--check).  A pass here
means "the inventory is complete and consistent", not "every result passes".

    python3 manifests/t1_attest.py            # (re)write the eight files and re-pin the manifest
    python3 manifests/t1_attest.py --check    # verify, write nothing (CI)

Stdlib only; no simulator, PDK or network.  Exit: 0 ok, 1 --check drift,
2 a check failed or an input is missing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ATTEST = "manifests/attest"
MANIFEST = "manifests/gf180-opamp.json"
SELECTION = "sim/report/selection.json"

DESIGN_FILES = [
    "design/opamp_two_stage.sch",
    "design/opamp_two_stage.sym",
    "design/xschemrc",
]
NETLIST = "design/netlist/opamp_two_stage.spice"
CORE = "layout/opamp_two_stage"
CORE_SCHEMA = "gf180-opamp.layout-core.results/1"
INTEGRATOR = "manifests/integrator.json"
WORKFLOWS = [".github/workflows/selftest.yml", ".github/workflows/signoff.yml"]
PEX_DIR = "sim/post-layout/evidence"
PEX_ENVELOPE = f"{PEX_DIR}/opamp_two_stage.pex.klt.json"
PEX_NETLIST = f"{PEX_DIR}/opamp_two_stage.pex.spice"
#: the klt signoff pin: the build that must have produced the pex envelope
PEX_KLT_VERSION = "0.8.0"


class AttestError(Exception):
    pass


def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def read(root: Path, rel: str) -> bytes:
    p = root / rel
    if not p.is_file():
        raise AttestError(f"missing file: {rel}")
    return p.read_bytes()


def netlist_bytes_normalised(raw: bytes) -> bytes:
    """Drop xschem's checkout-specific `** sch_path:` comment (the netlist
    check in sim/ci_netlist_check.py ignores exactly this line too)."""
    lines = raw.decode("utf-8").splitlines(keepends=True)
    return "".join(l for l in lines if not l.startswith("** sch_path:")).encode()


def dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


# --------------------------------------------------------------- item 1 ----
def design_sources(root: Path) -> dict:
    files = []
    for rel in DESIGN_FILES:
        files.append({"path": rel, "role": "source", "content_hash": sha(read(root, rel))})
    net = netlist_bytes_normalised(read(root, NETLIST))
    text = net.decode()
    if not re.search(r"(?im)^\*\*\.subckt\s+opamp_two_stage\b|^\.subckt\s+opamp_two_stage\b", text):
        raise AttestError(f"{NETLIST}: no opamp_two_stage subcircuit")
    if len(re.findall(r"(?m)^[xX]", text)) < 5:
        raise AttestError(f"{NETLIST}: fewer than 5 device instances (empty export?)")
    files.append({
        "path": NETLIST, "role": "derived-netlist",
        "content_hash": sha(net),
        "hash_note": "sha256 of the file with the checkout-specific '** sch_path:' comment removed",
    })
    gate = "sim/ci_netlist_check.py"
    read(root, gate)
    sel = (root / ".github/workflows/selftest.yml").read_text()
    if "sim/selftest.sh" not in sel:
        raise AttestError("selftest.yml does not run sim/selftest.sh")
    if "ci_netlist_check.py" not in (root / "sim/selftest.sh").read_text():
        raise AttestError("sim/selftest.sh does not run ci_netlist_check.py")
    return {
        "schema_version": 1,
        "t1_item": 1,
        "subject": "design-source inventory",
        "files": files,
        "regenerate": "xschem -n -x -q --rcfile design/xschemrc -o design/netlist design/opamp_two_stage.sch",
        "freshness_gate": {
            "script": gate,
            "run_by": "sim/selftest.sh via .github/workflows/selftest.yml",
            "what": "re-exports the schematic with the pinned xschem and diffs against the committed netlist",
        },
        "checks": [
            "every listed source and the derived netlist exist",
            "netlist declares subcircuit opamp_two_stage and has at least 5 device instances",
            "selftest.sh runs the netlist freshness gate and selftest.yml runs selftest.sh",
        ],
    }


# --------------------------------------------------------------- item 2 ----
def core_results(root: Path) -> tuple[dict, str, str]:
    """(results.json, the core GDS's path, its content hash)."""
    res = json.loads(read(root, f"{CORE}/results.json"))
    if res.get("schema") != CORE_SCHEMA:
        raise AttestError(f"{CORE}/results.json: schema {res.get('schema')!r} is not {CORE_SCHEMA!r}")
    gds = f"{CORE}/gds/{res['routed']['cell']}.gds"
    return res, gds, sha(read(root, gds))


def layout_inventory(root: Path) -> dict:
    res, gds, gds_hash = core_results(root)
    routed = res["routed"]
    if gds_hash != "sha256:" + str(routed.get("layout_sha256")):
        raise AttestError(f"{gds} is not the GDS {CORE}/results.json records")
    if routed.get("unrouted_nets") != []:
        raise AttestError(f"{CORE}/results.json: unrouted nets {routed.get('unrouted_nets')}")
    net = netlist_bytes_normalised(read(root, NETLIST))
    text = net.decode()
    cards = re.findall(r"(?m)^(X\S+)", text)
    if sorted(res.get("instances", [])) != sorted(cards):
        raise AttestError(f"{CORE} lays out {res.get('instances')}, {NETLIST} has {cards}")
    decl = re.search(r"(?m)^(?:\*\*)?\.subckt\s+opamp_two_stage\s+(.*)$", text)
    ports = decl.group(1).split() if decl else []
    if sorted(routed.get("pins_labelled", [])) != sorted(ports):
        raise AttestError(f"{gds} labels {routed.get('pins_labelled')}, {NETLIST} declares {ports}")
    command = f"{CORE}/regen.sh"
    if "opamp_two_stage.py" not in read(root, command).decode():
        raise AttestError(f"{command} does not run the core's stage tool")
    if command not in read(root, f"{CORE}/README.md").decode():
        raise AttestError(f"{CORE}/README.md does not document {command}")
    runner = read(root, "layout/_regen.sh").decode()
    pins = {}
    for key, var in (("klt", "KLT_PIN"), ("klayout", "KLAYOUT_PIN"), ("pdk", "PDK_NAME"),
                     ("open_pdks", "PDK_PIN")):
        m = re.search(rf'^{var}="([^"]+)"', runner, re.M)
        if not m:
            raise AttestError(f"layout/_regen.sh: {var} not found")
        pins[key] = m.group(1)
    view = json.loads(read(root, INTEGRATOR))
    if view.get("gds") != gds or view.get("area") != routed.get("area_mm2"):
        raise AttestError(f"{INTEGRATOR}: gds/area {view.get('gds')!r}, {view.get('area')!r} are not "
                          f"{gds!r}, {routed.get('area_mm2')!r}")
    return {
        "schema_version": 1,
        "t1_item": 2,
        "subject": "layout inventory",
        "layout": {"path": gds, "content_hash": gds_hash, "top_cell": routed["cell"],
                   "area_mm2": routed["area_mm2"], "pins": ports},
        "schematic_netlist": {
            "path": NETLIST, "content_hash": sha(net), "instances": cards,
            "hash_note": "sha256 of the file with the checkout-specific '** sch_path:' comment removed",
        },
        "generator": {"command": command, "tool": f"{CORE}/tools/opamp_two_stage.py",
                      "runner": "layout/_regen.sh", "pinned": pins,
                      "documented_in": f"{CORE}/README.md"},
        "checks": [
            "the committed GDS is the one results.json records, with no unrouted net",
            "the layout's instances are exactly the netlist's device cards and its pin labels "
            "exactly the netlist's ports",
            "the regeneration command is documented, runs the core's stage tool, and the shared "
            "runner pins klt, KLayout and the PDK revision",
            "manifests/integrator.json names this GDS and its measured area",
        ],
    }


#: T1 item -> the core's klt reports it cites, with the field and value that
#: make each one a pass. Item 11 rests on the supply run and item 4's report.
LAYOUT_CITATIONS = {
    3: (("drc.klt", "status", "clean"),),
    4: (("lvs.klt", "status", "match"),),
    11: (("erc-supply.klt", "erc_status", "clean"), ("lvs.klt", "status", "match")),
}


def layout_pins(root: Path) -> dict[str, object]:
    """The manifest's evidence entries for items 3, 4 and 11."""
    res, _gds, gds_hash = core_results(root)
    out: dict[str, object] = {}
    for item, reports in LAYOUT_CITATIONS.items():
        entries = []
        for stem, field, want in reports:
            rel = f"{CORE}/evidence/{res['routed']['cell']}.{stem}.json"
            env = json.loads(read(root, rel))
            if env.get(field) != want:
                raise AttestError(f"{rel}: {field} is {env.get(field)!r}, not {want!r}")
            if ((env.get("provenance") or {}).get("input") or {}).get("content_hash") != gds_hash:
                raise AttestError(f"{rel} does not describe the committed GDS")
            entries.append({"file": rel, "content_hash": gds_hash})
        out[str(item)] = entries[0] if len(entries) == 1 else entries
    return out


def pex_pin(root: Path) -> dict[str, object]:
    """The manifest's evidence entry for item 7: the committed `klt pex` envelope (issue #279)."""
    res, _gds, gds_hash = core_results(root)
    env = json.loads(read(root, PEX_ENVELOPE))
    if env.get("status") != "pass":
        raise AttestError(f"{PEX_ENVELOPE}: status is {env.get('status')!r}, not 'pass'")
    prov = env.get("provenance") or {}
    if (prov.get("input") or {}).get("content_hash") != gds_hash:
        raise AttestError(f"{PEX_ENVELOPE} does not describe the committed GDS")
    if prov.get("klt_version") != PEX_KLT_VERSION:
        raise AttestError(f"{PEX_ENVELOPE}: klt {prov.get('klt_version')!r} produced it, not the pinned {PEX_KLT_VERSION}")
    body = env.get("body_bias") or {}
    if body.get("status") != "biased":
        raise AttestError(f"{PEX_ENVELOPE}: body_bias.status is {body.get('status')!r}, not 'biased'")
    if (env.get("extraction") or {}).get("netlist_sha256") != hashlib.sha256(read(root, PEX_NETLIST)).hexdigest():
        raise AttestError(f"{PEX_ENVELOPE} does not name {PEX_NETLIST} as its extracted netlist")
    if env.get("reference_netlist") != {"path": NETLIST, "scope": "repo"} or env.get("reference_netlist_sha256") != sha(read(root, NETLIST)):
        raise AttestError(f"{PEX_ENVELOPE} does not compare the committed schematic {NETLIST}")
    rows = env.get("delta") or []
    if not rows or any(r.get("status") != "pass" for r in rows):
        raise AttestError(f"{PEX_ENVELOPE}: {len(rows)} delta rows, not all passing")
    return {"file": PEX_ENVELOPE, "content_hash": gds_hash}


# --------------------------------------------------------------- item 9 ----
#: Experiments with no `testbench/` of their own: the committed bench they run
#: is another experiment's, staged by their driver (a derived copy, guarded
#: against the committed bench) and documented in their README. The inventory
#: hash-pins the reused bench, so editing it still stales the attestation.
BENCH_REUSE = {"gain-gbw-pm-mc": "gain-gbw-pm"}
#: Experiments the signoff record cites outside the characterization report
#: (post-layout: item 7) that stage other experiments' committed benches
#: verbatim, guarded against the committed text, and carry no testbench/ of
#: their own: experiment -> the experiments whose benches it runs.
BENCH_REUSE_VERBATIM = {"post-layout": ("gain-gbw-pm", "slew-swing-power")}


def testbench_inventory(root: Path) -> dict:
    sel = json.loads(read(root, SELECTION))
    exps = sorted(set(sel["experiments"]) | set(BENCH_REUSE_VERBATIM))
    harness = read(root, "sim/harness.py").decode()
    m = re.search(r'^PINNED_PDK_REV\s*=\s*"([0-9a-f]{40})"', harness, re.M)
    if not m:
        raise AttestError("sim/harness.py: PINNED_PDK_REV not found")
    pdk_rev = m.group(1)
    wf = read(root, ".github/workflows/selftest.yml").decode()
    if f'GF180_PDK_REV: "{pdk_rev}"' not in wf:
        raise AttestError("selftest.yml GF180_PDK_REV disagrees with sim/harness.py PINNED_PDK_REV")
    char = read(root, "sim/characterize.sh").decode()
    entries = []
    for e in exps:
        d = f"sim/{e}"
        drivers = sorted(p.name for p in (root / d).glob("run_*.py"))
        if len(drivers) != 1:
            raise AttestError(f"{d}: expected exactly one run_*.py driver, found {drivers}")
        driver = drivers[0]
        tbs = sorted(p.name for p in (root / d / "testbench").glob("tb_*.spice"))
        reuse = BENCH_REUSE.get(e)
        verbatim = BENCH_REUSE_VERBATIM.get(e)
        if not tbs and reuse is None and verbatim is None:
            raise AttestError(f"{d}/testbench: no committed tb_*.spice")
        readme = read(root, f"{d}/README.md").decode()
        cmd = re.search(rf"^(python3 {re.escape(d)}/{re.escape(driver)}(?: [^\n#]*)?)", readme, re.M)
        if not cmd:
            raise AttestError(f"{d}/README.md documents no 'python3 {d}/{driver}' invocation")
        smoke = re.search(rf"^(python3 {re.escape(d)}/{re.escape(driver)} --smoke)", readme, re.M)
        if reuse:
            # bench reuse must be documented, and the reused bench must exist (exactly one)
            if f"sim/{reuse}/testbench/" not in readme:
                raise AttestError(f"{d}/README.md does not document reusing sim/{reuse}/testbench/")
            rtbs = sorted(p.name for p in (root / f"sim/{reuse}/testbench").glob("tb_*.spice"))
            if len(rtbs) != 1:
                raise AttestError(f"sim/{reuse}/testbench: expected exactly one committed tb_*.spice, found {len(rtbs)}")
            tb_paths = [f"sim/{reuse}/testbench/{rtbs[0]}"]
            tb_note = (f"no testbench/ of its own: {d}/{driver} stages a derived copy of {tb_paths[0]} "
                       "(mismatch switch added) and guards it against the committed bench")
        elif verbatim:
            tb_paths = []
            for r in verbatim:
                if f"sim/{r}/testbench/" not in readme:
                    raise AttestError(f"{d}/README.md does not document reusing sim/{r}/testbench/")
                rtbs = sorted((root / f"sim/{r}/testbench").glob("tb_*.spice"))
                if not rtbs:
                    raise AttestError(f"sim/{r}/testbench: no committed tb_*.spice")
                tb_paths += [f"sim/{r}/testbench/{p.name}" for p in rtbs]
            tb_note = (f"no testbench/ of its own: {d}/{driver} stages the committed benches of "
                       f"{', '.join('sim/' + r for r in verbatim)} verbatim as the DUT of each netlist under "
                       "test and guards them against the committed text")
        else:
            tb_paths = [f"{d}/testbench/{t}" for t in tbs]
            tb_note = None
        entries.append({
            "experiment": e,
            "testbenches": [
                {"path": p, "content_hash": sha(read(root, p))} for p in tb_paths
            ],
            "driver": f"{d}/{driver}",
            "readme": f"{d}/README.md",
            "documented_invocation": cmd.group(1).strip(),
            "documented_smoke_invocation": smoke.group(1) if smoke else None,
            "run_by_characterize_sh": f"{e}/{driver}" in char,
            **({"testbench_reuse": tb_note} if tb_note else {}),
        })
    for p in ("sim/characterize.sh", "sim/selftest.sh", "sim/ci_prereqs.py", "sim/ci_pdk_rev_check.sh"):
        read(root, p)
    return {
        "schema_version": 1,
        "t1_item": 9,
        "subject": "testbench inventory",
        "scope": "every experiment whose record sim/report/selection.json selects for the "
                 "characterization report (the claimed measurements), plus the experiments that "
                 "stage a selected experiment's bench for a signoff citation outside the report",
        "pinned_pdk": {
            "open_pdks_revision": pdk_rev,
            "pinned_in": ["sim/harness.py PINNED_PDK_REV", ".github/workflows/selftest.yml GF180_PDK_REV"],
            "enforced_by": ["sim/ci_prereqs.py", "sim/ci_pdk_rev_check.sh"],
        },
        "cold_start": {
            "prerequisites": "sim/README.md (ngspice, xschem 3.4.7, klt, pinned PDK via volare)",
            "all_experiments": "sim/characterize.sh",
            "fast_smoke": "sim/selftest.sh",
        },
        "experiments": entries,
        "checks": [
            "each selected experiment has exactly one run_*.py driver and at least one committed "
            "testbench/tb_*.spice of its own, or (BENCH_REUSE) pins the committed bench of the "
            "experiment it reuses, with the reuse documented in its README",
            "an experiment cited outside the report (BENCH_REUSE_VERBATIM) pins every committed bench "
            "of the experiments it stages verbatim, with the reuse documented in its README",
            "each experiment README documents a 'python3 sim/<exp>/<driver>' invocation",
            "sim/harness.py PINNED_PDK_REV equals selftest.yml GF180_PDK_REV",
            "sim/characterize.sh, sim/selftest.sh, sim/ci_prereqs.py, sim/ci_pdk_rev_check.sh exist",
        ],
    }


# -------------------------------------------------------------- item 10 ----
def repo_hygiene(root: Path) -> dict:
    readme = read(root, "README.md").decode()
    for heading in ("## Target specification", "## Reproducing the results", "## License"):
        if not re.search(rf"(?m)^{re.escape(heading)}", readme):
            raise AttestError(f"README.md lacks a '{heading}' section")
    if not re.match(r"# gf180-opamp\n\nA two-stage", readme):
        raise AttestError("README.md does not open by stating what the block is")
    if "spec/target-spec.md" not in readme:
        raise AttestError("README.md does not link spec/target-spec.md")
    spec = read(root, "spec/target-spec.md").decode()
    if len(re.findall(r"(?m)^\| .*Parameter .*\|", spec)) < 1 or len(re.findall(r"(?m)^\|", spec)) < 10:
        raise AttestError("spec/target-spec.md carries no spec table")
    lic = read(root, "LICENSE")
    if b"Apache License" not in lic:
        raise AttestError("LICENSE is not the Apache License text")
    for needle in ("sim/characterize.sh", "sim/selftest.sh", "manifests/t1_attest.py"):
        if needle not in readme:
            raise AttestError(f"README.md reproduction section does not mention {needle}")
    wfs = []
    for w in WORKFLOWS:
        wfs.append({"path": w, "content_hash": sha(read(root, w))})
    sig = read(root, ".github/workflows/signoff.yml").decode()
    for needle in ("characterization_report.py --check", "check_integrator.py", "t1_attest.py --check",
                   "cmp -s"):
        if needle not in sig:
            raise AttestError(f"signoff.yml no longer runs '{needle}'")
    return {
        "schema_version": 1,
        "t1_item": 10,
        "subject": "repo-hygiene audit record",
        "readme": {
            "path": "README.md",
            "audited_sections": ["block description (opening paragraph)", "Target specification",
                                  "Reproducing the results", "License"],
            "hash_note": "README.md is edited often and is deliberately not hash-pinned; "
                         "t1_attest.py --check re-audits the sections in CI",
        },
        "spec_table": {"path": "spec/target-spec.md", "note": "full per-row table; README links it"},
        "license": {"path": "LICENSE", "kind": "Apache-2.0", "content_hash": sha(lic)},
        "ci": {
            "workflows": wfs,
            "keeps_valid": [
                "selftest.yml: harness/extraction unit tests, pinned tools and PDK, report and spec-citation checks",
                "signoff.yml: characterization report + evidence sidecar freshness, integrator view, "
                "T1 attestation freshness (items 1, 2, 9, 10; layout and post-layout pins), byte-reproducible klt signoff record",
            ],
        },
        "checks": [
            "README opens with a block description and has Target specification, Reproducing the results and License sections",
            "README links spec/target-spec.md and that file carries a table",
            "LICENSE is the Apache License text",
            "both workflows exist; signoff.yml still runs the report, integrator, attestation and byte-reproducibility gates",
        ],
    }


BUILDERS = {
    1: ("design-sources", design_sources, "every design source and the derived netlist are inventoried; "
        "the netlist is regenerated from the schematic and checked in CI"),
    2: ("layout-inventory", layout_inventory, "the core GDS is committed with its one-command generator, "
        "pinned tools and PDK; its instances and pins are the schematic netlist's"),
    9: ("testbench-inventory", testbench_inventory, "every claimed measurement's testbench is committed with a "
        "documented invocation; PDK revision pinned and CI-enforced"),
    10: ("repo-hygiene", repo_hygiene, "README (block, spec table link, reproduction), license and CI audited"),
}


def outputs(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for item, (name, fn, summary) in sorted(BUILDERS.items()):
        inv = dump(fn(root))
        rel = f"{ATTEST}/{name}.json"
        out[rel] = inv
        env = {
            "schema_version": 1,
            "kind": "generic",
            "status": "pass",
            "t1_item": item,
            "summary": summary,
            "source": rel,
            "provenance": {
                "klt_version": None, "klayout_version": None, "pdk": None, "deck": None,
                "input": {
                    "content_hash": sha(inv.encode()),
                    "path": {"path": rel, "scope": "repo"},
                },
            },
        }
        out[f"{ATTEST}/item-{item}.evidence.json"] = dump(env)
    return out


def manifest_pins_ok(root: Path, outs: dict[str, str]) -> list[str]:
    man = json.loads(read(root, MANIFEST))
    bad = []
    for item, (name, _fn, _s) in sorted(BUILDERS.items()):
        ent = man.get("evidence", {}).get(str(item))
        want_file = f"{ATTEST}/item-{item}.evidence.json"
        want_hash = sha(outs[f"{ATTEST}/{name}.json"].encode())
        if not ent or ent.get("file") != want_file or ent.get("content_hash") != want_hash:
            bad.append(f"{MANIFEST} evidence[{item}] must be {{file: {want_file}, content_hash: {want_hash}}}")
    for item, want in layout_pins(root).items():
        if man.get("evidence", {}).get(item) != want:
            bad.append(f"{MANIFEST} evidence[{item}] must be {json.dumps(want)}")
    want7 = pex_pin(root)
    if man.get("evidence", {}).get("7") != want7:
        bad.append(f"{MANIFEST} evidence[7] must be {json.dumps(want7)}")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify only; write nothing")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args(argv)
    root = Path(args.root)
    try:
        outs = outputs(root)
    except AttestError as exc:
        print(f"t1_attest: check failed: {exc}", file=sys.stderr)
        return 2
    if args.check:
        drift = []
        for rel, text in outs.items():
            p = root / rel
            if not p.is_file() or p.read_text() != text:
                drift.append(rel)
        try:
            drift += manifest_pins_ok(root, outs)
        except AttestError as exc:
            print(f"t1_attest: check failed: {exc}", file=sys.stderr)
            return 2
        if drift:
            print("t1_attest: stale (run `python3 manifests/t1_attest.py`, repin " + MANIFEST + "):",
                  file=sys.stderr)
            for d in drift:
                print(f"  {d}", file=sys.stderr)
            return 1
        print("t1_attest: attestations for items 1, 2, 9, 10 and pins for items 3, 4, 7, 11 are current")
        return 0
    try:
        pins = layout_pins(root)
        pins["7"] = pex_pin(root)
    except AttestError as exc:
        print(f"t1_attest: check failed: {exc}", file=sys.stderr)
        return 2
    (root / ATTEST).mkdir(parents=True, exist_ok=True)
    for rel, text in outs.items():
        (root / rel).write_text(text)
    man = json.loads(read(root, MANIFEST))
    for item, (name, _fn, _s) in sorted(BUILDERS.items()):
        man.setdefault("evidence", {})[str(item)] = {
            "file": f"{ATTEST}/item-{item}.evidence.json",
            "content_hash": sha(outs[f"{ATTEST}/{name}.json"].encode()),
        }
    man.setdefault("evidence", {}).update(pins)
    man["evidence"] = dict(sorted(man["evidence"].items(), key=lambda kv: int(kv[0])))
    (root / MANIFEST).write_text(dump(man))
    print("t1_attest: wrote attestations and re-pinned " + MANIFEST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
