# `sim/signoff-item5/` — ratified spec rows graded by `klt sim`

Four `klt sim` envelopes that T1 item 5 ("full corner verification vs a
ratified spec") can cite (issue #242). Which row each one covers, and which
rows are declared gaps, is in
[`manifests/README.md`](../../manifests/README.md#item-5-row-by-row).

## Why this exists

The experiment drivers check the ratified bounds in Python and send `klt sim`
no `limits`. Their reports therefore carry measurements but no graded bound,
and `klt signoff` refuses them (`no_limits_checked`). Adding `limits` inside a
driver would change its measurement fingerprint and make its selected record
stale. This runner sends the same benches, analyses and 45 points again, with
the bound and the row id attached to each graded measurement.

It adds no bench, bound or grid of its own. Benches, source guards, grid and
bounds are imported from [`sim/gain-gbw-pm/`](../gain-gbw-pm/README.md) and
[`sim/slew-swing-power/`](../slew-swing-power/README.md).

## Limits

| Row id | Bench | Measurement | Limit | From the ratified bound |
|---|---|---|---|---|
| `dc-gain` | gain | `a_first_db` | min 60 dB | ≥ 60 dB |
| `gbw` | gain | `gbw_hz` | min 10 MHz | ≥ 10 MHz |
| `phase-margin` | gain | `ph_gbw_rad` | min −2.0943951, max 0 | PM = 180° + phase ≥ 60° |
| `slew-rate` | slew | `trise_s`, `tfall_s` | min 0, max 60 ns each | 0.6 V (VCM ± 0.3 V) in 60 ns = 10 V/µs |
| `output-swing` | swing | `swing_v` | min 2.3 V | ≥ 2.3 Vpp |
| `quiescent-power` | power | `ivdd_a` | min −350 µW / 3.63 V | ≤ 350 µW: exact at 3.63 V, stricter below |

The second bound on phase and on the slew times is a guard, not a spec bound. A
phase wrapped past −180° reads positive, and a delay taken between the wrong
crossings reads negative; neither may pass.

`test_signoff_item5.py` recomputes every limit from the number printed in
`spec/target-spec.md` §2.

## What a `pass` here means

- 5 MOS corners × −40 / 27 / 125 °C × 2.97 / 3.30 / 3.63 V, VCM = VDD/2.
- **Passives are typical at every point.** The passive-corner studies are
  separate records of the two drivers.
- 3.3 V rail only. The 5 V row in `spec/target-spec.md` §1 is not opened.
- Schematic level, no mismatch, no layout.

**Margins come from the characterization report, not from here.** `.meas` and
`expr` read the sample grid slightly differently from the drivers' rawfile
extraction. The swing `expr` uses a fixed 0.70711 slope threshold and does not
interpolate between 5 mV samples, so it reads a few mV low.

Before it writes anything, the runner puts every point's rawfile through the
drivers' own extraction. The run is refused if an extraction is invalid, if the
values disagree (slew 2 %, swing 20 mV, and the drivers' own tolerances for the
rest), or if `klt` passes a point the driver fails.

## Reproduce

```
python3 sim/signoff-item5/run_signoff_item5.py           # four 45-point requests, new record
python3 sim/signoff-item5/run_signoff_item5.py --smoke   # one local point per bench, writes nothing
python3 sim/signoff-item5/test_signoff_item5.py          # offline
```

It needs `numpy`, like the drivers. The requests go to the backend `klt`
resolves (the batch fleet on a dispatch worker) and wait up to 600 s for
capacity. The runner never falls back to a local grid.

A new run mints a new id. To cite it, change the four `file` paths in
`manifests/gf180-opamp.json`, regenerate the signoff record and update the
table in `manifests/README.md`. `content_hash` is the sha256 of the committed
testbench (`sha256sum sim/*/testbench/tb_*.spice`), so it changes only when a
bench does. The tests fail if a cited envelope no longer matches the committed
bench, the current DUT netlist, the pinned PDK or the spec table.

## Evidence layout (append-only)

```
corners/<rid>/<bench>/klt-report.json     the four cited envelopes, in git
records/<rid>.md                          verdicts, execution, all 45 points
netlist-snapshots/<rid>.spice             DUT, benches and requests
manifests/artifacts/signoff-item5-<rid>.manifest.json
                                          per-corner logs and decks, in the artifact store
```
