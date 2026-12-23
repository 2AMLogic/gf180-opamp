#!/usr/bin/env python3
"""Offline check that each routed stage's committed evidence describes its
committed GDS (issue #553): the two sub-blocks and the full core (#241).

layout/<stage>/regen.sh binds the layout it just routed to the layout DRC,
extract and LVS checked -- results.json's routed digest, the DRC input hash
and both LVS envelopes' layout hashes (layout/pilot/tools/stage.py) -- but
only for the duration of that run. The stage tools need klt, KLayout and the
PDK, so CI never regenerates, and once the artifacts are committed nothing
tied the reports to the file at the recorded path: replacing
layout/output_stage/gds/output_stage.gds with another stage's GDS, every
report intact, left all the offline layout commands in signoff.yml green.

This is the gate that runs between regenerations. With only the Python
standard library it takes sha256 of each stage's routed GDS and requires every
committed record of that digest to equal it:

  results.json                              routed.layout_sha256           the routed result
  results.json                              lvs.layout_sha256               the LVS summary
  results.json                              negative_control.layout_sha256  the control summary
  evidence/<cell>.drc.klt.json              provenance.input                the DRC input
  evidence/<cell>.extract.klt.json          provenance.input                the extraction
  evidence/<cell>.lvs.klt.json              environment.layout_sha256,      the positive LVS
                                            provenance.input
  evidence/<cell>.negctl-<param>.lvs.klt.json   the same two keys           the negative control

The full core has four more reports of the same GDS, checked the same way
(EXTRA_ENVELOPES): the ERC supply run, its negative control, and the PDK's own
DRC and LVS decks. Two of its inputs are bound as well: each ERC report to the
spec file beside it, and its LVS reference to the schematic -- the reference
must hold exactly the device cards of design/netlist/opamp_two_stage.spice, so
a schematic change without a new layout fails here.

provenance.input is klt's {content_hash: 'sha256:<hex>', role: 'layout'};
environment.layout_sha256 is the same digest without the prefix. Each failure
names the stage and the artifact that conflicts or is missing. A record that
carries no digest fails as well: a missing hash must not pass by comparing
nothing to nothing (issue #338). Read-only: no file is written.

    python3 layout/check_stage_evidence.py              # root from __file__
    python3 layout/check_stage_evidence.py --root DIR   # scratch copy (tests)

Exit: 0 consistent, 1 any inconsistency (all failures printed).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

LAYOUT_REL = Path("layout")

#: the routed sub-blocks and the results.json schema each one's producer
#: writes (layout/pilot/tools/stage.py). An unknown version is refused loudly.
STAGES = {
    "first_stage": "gf180-opamp.layout-first-stage.results/1",
    "output_stage": "gf180-opamp.layout-output-stage.results/1",
    "opamp_two_stage": "gf180-opamp.layout-core.results/1",
}

#: the full core, and its reports beyond the shared pipeline's:
#: evidence/<cell>.<stem>.json, and whether the report is an LVS one
CORE = "opamp_two_stage"
ERC_REPORTS = ("erc-supply", "erc-supply.negctl-nwell-net")
EXTRA_ENVELOPES = {CORE: tuple((f"{r}.klt", False) for r in ERC_REPORTS)
                   + (("drc.pdk", False), ("lvs.pdk", True))}
NETLIST_REL = Path("design/netlist/opamp_two_stage.spice")


def device_cards(text: str) -> list[str]:
    """The device cards of a netlist, sorted: each `X` line with its `+`
    continuation lines, verbatim."""
    cards: list[str] = []
    in_card = False
    for line in text.splitlines():
        if line.startswith("X"):
            cards.append(line)
            in_card = True
        elif in_card and line.startswith("+"):
            cards[-1] += "\n" + line
        else:
            in_card = False
    return sorted(cards)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm_sha(value) -> str:
    """'sha256:<hex>' or '<hex>' -> '<hex>'; the envelopes use both spellings.
    Anything else -> '' (absent), so a missing hash never compares equal."""
    if not isinstance(value, str):
        return ""
    return value[len("sha256:"):] if value.startswith("sha256:") else value


class Checker:
    def __init__(self, root: Path):
        self.root = root
        self.errors: list[str] = []

    def err(self, msg):
        self.errors.append(msg)

    def stage_path(self, stage: str, *parts) -> Path:
        return self.root.joinpath(LAYOUT_REL, stage, *parts)

    def require_object(self, stage: str, where: str, value) -> dict | None:
        if isinstance(value, dict):
            return value
        self.err(f"{stage}: {where}: expected a JSON object")
        return None

    def load_json(self, stage: str, rel: str) -> dict | None:
        p = self.stage_path(stage, rel)
        label = rel if rel == "results.json" else f"envelope {rel}"
        if not p.is_file():
            self.err(f"{stage}: missing {label}")
            return None
        try:
            record = json.loads(p.read_text())
        except (OSError, ValueError) as e:
            self.err(f"{stage}: unreadable {label} ({e})")
            return None
        return self.require_object(stage, rel, record)

    def bind(self, stage, gds_rel, gds_sha, where, got):
        """One committed record of the routed GDS's digest must be present and
        equal to sha256 of the file."""
        if norm_sha(got) != gds_sha:
            self.err(f"{stage}: sha256({gds_rel}) {gds_sha[:12]}... != {where} {got!r}")

    def check(self) -> list[str]:
        for stage, schema in STAGES.items():
            self.check_stage(stage, schema)
        return self.errors

    # ------------------------------------------------------------ per stage ---
    def check_stage(self, stage: str, schema: str):
        results = self.load_json(stage, "results.json")
        if results is None:
            return
        got_schema = results.get("schema")
        if got_schema != schema:
            self.err(f"{stage}: results.json schema {got_schema!r} != {schema!r} -- refusing to "
                     f"interpret an unknown record version rather than passing vacuously")
            return

        routed = self.require_object(stage, "results.json routed", results.get("routed"))
        if routed is None:
            return
        cell = routed.get("cell")
        if not isinstance(cell, str) or not cell:
            self.err(f"{stage}: results.json routed.cell is missing; it names the routed GDS")
            return
        gds_rel = f"gds/{cell}.gds"
        gds = self.stage_path(stage, gds_rel)
        if not gds.is_file():
            self.err(f"{stage}: missing routed GDS {gds_rel}")
            return
        gds_sha = sha256_hex(gds.read_bytes())

        # the summaries in results.json
        self.bind(stage, gds_rel, gds_sha, "results.json routed.layout_sha256",
                  routed.get("layout_sha256"))
        lvs = self.require_object(stage, "results.json lvs", results.get("lvs"))
        if lvs is not None:
            self.bind(stage, gds_rel, gds_sha, "results.json lvs.layout_sha256",
                      lvs.get("layout_sha256"))

        # the envelopes: each one's record of the layout it checked
        self.check_envelope(stage, gds_rel, gds_sha, f"evidence/{cell}.drc.klt.json", lvs=False)
        self.check_envelope(stage, gds_rel, gds_sha, f"evidence/{cell}.extract.klt.json",
                            lvs=False)
        self.check_envelope(stage, gds_rel, gds_sha, f"evidence/{cell}.lvs.klt.json", lvs=True)

        for stem, is_lvs in EXTRA_ENVELOPES.get(stage, ()):
            self.check_envelope(stage, gds_rel, gds_sha, f"evidence/{cell}.{stem}.json",
                                lvs=is_lvs)
        if stage == CORE:
            self.check_core_inputs(stage, cell)

        # the negative control's summary and envelope
        ctl = self.require_object(stage, "results.json negative_control",
                                  results.get("negative_control"))
        if ctl is None:
            return
        self.bind(stage, gds_rel, gds_sha, "results.json negative_control.layout_sha256",
                  ctl.get("layout_sha256"))
        param = ctl.get("altered_parameter")
        if not isinstance(param, str) or not param:
            self.err(f"{stage}: results.json negative_control.altered_parameter is missing; it "
                     f"names the negative-control envelope")
            return
        nc_rel = f"evidence/{cell}.negctl-{param}.lvs.klt.json"
        if ctl.get("evidence") != nc_rel:
            self.err(f"{stage}: results.json negative_control.evidence {ctl.get('evidence')!r} != "
                     f"{nc_rel!r} (the producer's naming)")
        self.check_envelope(stage, gds_rel, gds_sha, nc_rel, lvs=True)

    def recorded_sha(self, stage, rel, *keys):
        """The digest at `keys` in an envelope check_envelope has already
        reported on: None when the envelope is unreadable (one failure is
        enough), '' when it carries no digest there."""
        try:
            node = json.loads(self.stage_path(stage, rel).read_text())
        except (OSError, ValueError):
            return None
        for k in keys:
            node = node.get(k) if isinstance(node, dict) else None
        return norm_sha(node)

    def check_core_inputs(self, stage, cell):
        """The core's ERC specs and LVS reference against what was run."""
        ref_rel = f"ref/{cell}.klt.spice"
        inputs = [(f"evidence/{cell}.{name}.spec.json", f"evidence/{cell}.{name}.klt.json",
                   ("provenance", "spec", "content_hash")) for name in ERC_REPORTS]
        inputs.append((ref_rel, f"evidence/{cell}.lvs.klt.json",
                       ("environment", "reference_sha256")))
        for rel, env_rel, keys in inputs:
            p = self.stage_path(stage, rel)
            if not p.is_file():
                self.err(f"{stage}: missing {rel}")
                continue
            got = self.recorded_sha(stage, env_rel, *keys)
            if got is not None and got != sha256_hex(p.read_bytes()):
                self.err(f"{stage}: {env_rel} {'.'.join(keys)} {got!r} is not {rel}")

        netlist = self.root / NETLIST_REL
        if not netlist.is_file():
            self.err(f"{stage}: missing {NETLIST_REL}")
        elif self.stage_path(stage, ref_rel).is_file():
            cards = device_cards(netlist.read_text())
            if not cards or device_cards(self.stage_path(stage, ref_rel).read_text()) != cards:
                self.err(f"{stage}: the device cards of {ref_rel} are not those of "
                         f"{NETLIST_REL}; regenerate the layout from the current schematic")

    def check_envelope(self, stage, gds_rel, gds_sha, rel, lvs):
        env = self.load_json(stage, rel)
        if env is None:
            return
        provenance = self.require_object(stage, f"{rel} provenance", env.get("provenance"))
        if provenance is not None:
            inp = self.require_object(stage, f"{rel} provenance.input", provenance.get("input"))
            if inp is not None:
                self.bind(stage, gds_rel, gds_sha, f"{rel} provenance.input.content_hash",
                          inp.get("content_hash"))
                if inp.get("role") != "layout":
                    self.err(f"{stage}: {rel} provenance.input.role {inp.get('role')!r} != 'layout'")
        if lvs:
            environment = self.require_object(stage, f"{rel} environment", env.get("environment"))
            if environment is not None:
                self.bind(stage, gds_rel, gds_sha, f"{rel} environment.layout_sha256",
                          environment.get("layout_sha256"))


def main(argv=None) -> int:
    default_root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(
        description="Offline routed-stage evidence check (stdlib only; read-only).")
    ap.add_argument("--root", default=str(default_root),
                    help="repo root to check (default: the tree this file lives in)")
    args = ap.parse_args(argv)

    errors = Checker(Path(args.root).resolve()).check()
    for e in errors:
        print("INCONSISTENT: " + e)
    if errors:
        print(f"layout stage evidence: {len(errors)} failure(s)")
        return 1
    print(f"layout stage evidence: OK -- {', '.join(STAGES)}: the committed DRC, extract, LVS, "
          "ERC and negative-control evidence describes the committed routed GDS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
