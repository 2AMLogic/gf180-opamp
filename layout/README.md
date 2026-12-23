# layout/

Layout (klayout-tools driven) and DRC/LVS signoff artifacts.

- [`pilot/`](pilot/README.md): bounded device-pilot test cells (issue #77),
  with a one-command regeneration recipe and per-cell DRC/LVS evidence. Not
  block layout and not signoff; see its README for scope and results.
- [`first_stage/`](first_stage/README.md): the first-stage sub-block (XM1–XM5)
  composed and routed from the pilot's generator mappings (issue #328) at a
  widened `diff_pair` column pitch — `unrouted_nets: []`, DRC clean, LVS match
  against the schematic cut with all eight nets as pins, and a negative
  control. A routed, labelled sub-block — not block layout, not signoff; see
  its README for scope and placement/matching claims.
- [`output_stage/`](output_stage/README.md): the output-stage + compensation
  sub-block (XM6, XM7, XMB1, XCC, XRZ) composed and routed from the pilot's
  generator mappings (issue #424) — `unrouted_nets: []`, DRC clean, LVS match
  against the schematic cut, with a negative control. A routed, labelled
  sub-block — not block layout, not signoff; see its README for scope,
  placement/matching claims and the inherited MIM orientation.
- [`opamp_two_stage/`](opamp_two_stage/README.md): the full core, all ten
  devices of the schematic placed and routed in one cell (issue #241). DRC
  clean, LVS match and ERC clean, each with a control that fails, and the PDK's
  own DRC and LVS decks run beside them. The signoff record cites it for T1
  items 2, 3, 4 and 11, and `sim/post-layout/` extracts it for item 7 (#279).
  No density fill.
- `check_stage_evidence.py` / `test_check_stage_evidence.py`: the stdlib-only
  offline check that each routed layout's committed evidence describes its
  committed GDS — sha256 of `gds/<cell>.gds` against the digest recorded in
  `results.json` and in the DRC, extract, LVS and negative-control envelopes
  (issue #553). For the full core it also covers the ERC and PDK-deck reports,
  the ERC specs, and the reference netlist against the schematic. `regen.sh` asserts those bindings only while it runs, and CI
  cannot run it, so this runs in CI (`signoff.yml`) before klt is installed;
  a swapped or edited GDS left with intact reports fails here, naming the
  stage and the artifact.

## Regeneration setup

From the repository root, use `uv` to install klayout-tools and its KLayout
engine in the same environment. Put that environment first on `PATH` in
the shell where you will run the stage's `regen.sh`.

```bash
uv venv layout/.venv
uv pip install --python layout/.venv/bin/python \
  "klayout-tools @ git+https://github.com/2AMLogic/klayout-tools@1ad4a837f657" \
  "klayout==0.30.12"
export PATH="$PWD/layout/.venv/bin:$PATH"
```

Each stage starts with tool and PDK checks in the [shared runner](_regen.sh).

- `klt --version` must report `klt 0.9.3.dev3808+g1ad4a837f657`. This
  checkout supports the `diff_pair` column pitch used by the first stage.
- `klt pdk list` must report `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
  for `gf180mcuD`. The runner also requires the directory `~/.ciel/gf180mcuD`.

The runner uses the same KLayout version for the stage's Python helpers in
a separate `uv run` environment. The full core also runs the PDK's own DRC and
LVS decks, which are in the same install
(`~/.ciel/gf180mcuD/libs.tech/klayout/tech/`) and need a standalone `klayout`
0.30.12 on `PATH`. The three routed stages check the engine
reported by `klt` in a temporary directory before clearing their outputs.
The pilot clears `gds/`, `ref/`, `extracted/` and `evidence/` before it
checks the engine on the first generated cell. A different engine can change
GDS timestamps and the layout hashes recorded in the evidence.

## Troubleshooting: scratch cleanup after `cd`

The destructive-command guard (`.loom/hooks/guard-destructive-generic.sh`)
runs as a hook and resolves relative `rm` targets against the **hook's cwd**
(the directory the session started in), not against the **shell cwd** that an
earlier `cd` in the same compound command would produce. A cleanup that is
correct in the shell can therefore be classified as an outside-worktree target
and denied (`rm-scope-outside-repo`).

Minimal denial example (hook cwd is the worktree root; the second target
resolves outside it):

```bash
cd layout/pilot/evidence && rm -f _rq.json ../ref/_bad.spice
```

Equivalent cleanup with absolute paths inside the current worktree, in two
separate steps.

1. Print the worktree root on its own:

   ```bash
   git rev-parse --show-toplevel
   ```

2. Paste that output into the cleanup as **literal text**, in place of
   `<worktree-root>` below. Quote every path so a root containing spaces
   still works:

   ```bash
   rm -f "<worktree-root>/layout/pilot/evidence/_rq.json" "<worktree-root>/layout/pilot/ref/_bad.spice"
   ```

Do not store the root in a shell variable or splice it in with `$(...)`
(for example `"$WT_ROOT/..."` or `"$(git rev-parse --show-toplevel)/..."`).
The guard does not expand variables or command substitution in `rm` targets.
It treats them as unresolved and denies them, so the target must be a literal
path.

Name only the specific disposable scratch files you created. Do not use
globs or directory removal for this workaround.

### Not covered by this workaround

- Unresolved directory or target expressions (for example `cd "$UNKNOWN_DIR"`,
  or shell variables and `$(...)` inside `rm` targets); the guard cannot
  prove where the targets land and denies them.
- Symlink escapes: do not use this for scratch targets, or ancestors of
  them, that are symlinks.
- Protected paths.
- Targets outside the current worktree.

An allow result from the guard classifies the path only. It is not proof that
a target is disposable; confirm that yourself before deleting.

Do not edit the generated hook, disable guards, or look for a bypass. For
future guard investigations, the canonical source is Repo Skills:
[`hooks/repo/guard-destructive.sh`](https://github.com/rjwalters/repo/blob/main/hooks/repo/guard-destructive.sh).
