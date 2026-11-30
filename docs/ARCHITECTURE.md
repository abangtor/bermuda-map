# Architecture and contracts

## Runtime and module boundaries

```
Bermuda coordinator (existing HA process)
  -> bermuda_adapter.py (read/copy only; version-aware)
  -> immutable normalized observations
  -> integration runtime / scheduler
  -> geometry + grid posterior + calibration (bounded executor job)
  -> throttled HA entities + authenticated live WebSocket stream
  -> bundled panel / bundled card
```

Planned tree:

```
custom_components/bermuda_map/
  __init__.py const.py manifest.json config_flow.py diagnostics.py
  bermuda_adapter.py models.py storage.py websocket.py http.py
  geometry.py positioning.py calibration.py sensor.py repairs.py
  strings.json translations/en.json
  frontend/panel.js card.js renderer.js editor.js api.js styles.js
  brand/icon.png
```

Only foundation files currently exist. Use native custom elements and SVG; preserve the
same world/metre-to-screen transform everywhere. Store pixel/background transform separately.
No runtime build step. Do not import undocumented HA frontend internals for core rendering.

## Bermuda contract and lifecycle

Supported initial contract (verified in upstream 0.8.7, not a stable third-party public API):

- `entry.runtime_data.coordinator`
- `coordinator.devices`: mapping of identities to device objects
- `device.unique_id`, `device.name`, `device.adverts`
- `device.get_scanner(scanner_address)` selects the most recent physical-address observation
- advert: `scanner_address`, `device_address`, `rssi`, `stamp`, distance/history fields
- scanner objects marked `is_scanner`; additional names/areas are optional metadata

Do not rely on `coordinator.data`: Bermuda keeps relevant objects on the coordinator itself.
Subscribe using `async_add_listener`; snapshot data immediately on HA's event loop and send only
plain immutable values to executor jobs. Never mutate Bermuda or call private refresh methods.
Stable logical identities, not rotating Bluetooth MACs, identify targets.

Initial source guard is Bermuda >=0.8.7,<0.9.0 plus structural validation; it is NOT a claim
that every patch release has been exercised. Broaden only after inspecting contract changes.
The production adapter must identify installed code version through HA's integration metadata,
not trust a map import's claimed version. Missing/unloaded source -> actionable retry/Repair.

At setup: select source -> validate -> subscribe -> initial snapshot -> load store -> schedule.
At source unload: detach, expire positions, emit unavailable, wait for same entry to reload.
At source reload: resolve NEW runtime coordinator, attach once, reset timestamp dedup state.
At own unload: unsubscribe source/state listeners, cancel timers/jobs/subscribers, flush pending
Store writes, unload entities and remove panel. Do not unload Bermuda itself.

Bermuda processes about once per second in the inspected release; entity publications are
separately rate-limited. This integration follows actual observation stamps, not redraw frequency.
Use Bermuda-compatible monotonic clock for age inside HA. Never serialize monotonic time as UTC;
stream observation AGE and a separately captured server UTC time if needed.

## Normalized records

`Observation`: logical target ID, scanner ID, physical source ID, RSSI dBm,
source monotonic stamp and computed age. Distances are optional diagnostics, not solver inputs.
Reject nonfinite RSSI/stamps, -127 sentinel, nonpositive stamps and stale observations.
Deduplicate `(logical target, scanner)` by newest source stamp, including rotating addresses.
Source snapshots are latest available readings, NOT a guaranteed complete advertisement stream.

`Scanner`: stable registry/source identity, floor ID, x/y/z metres, correction dB, enabled.
A scanner rename never changes its map position. Explicitly confirm identity migration if source
identifiers change. Neighbouring scanners count as separate receivers but poor geometry is flagged.

`Map` schema v1:
- revision, map ID/name, floors (floor ID, label, HA floor reference, elevation)
- background asset ID/transform/opacity; no arbitrary server paths or remote URLs
- walkable/excluded polygons, room polygons and HA area mappings
- wall segments/polyline, material group, effective loss dB, optional thickness
- openings with radio loss and movement passability
- scanner placements, target preferences, grouped calibration coefficients
- solver options/limits; no raw personal observation history in standard export

`Position`: target ID, x/y/floor or null, status, updated UTC, age, contributors,
uncertainty region, optional modes, quality diagnostics and map revision.
Qualities are descriptive until empirical confidence calibration exists. Do not label an arbitrary
heuristic score as "95% accurate". Calibration recordings are bounded and opt-in.

Use HA-managed `Store` with migration, validation and conflict detection. Asset files live under
an HA-config-owned private directory, never under the integration's upgradable directory.
Asset cleanup must respect active references; explicit purge/delete is separate from unload.
Imports cannot choose arbitrary filesystem paths or overwrite data without confirmation.

## Proposed WebSocket API (to implement)

All command names are versioned through their payload contract (`schema_version: 1`).
Commands are proposals, not currently registered endpoints.

- `bermuda_map/bootstrap`: authorized viewer; source/target metadata, maps, capabilities, status.
- `bermuda_map/subscribe`: authorized viewer; selected map/allowlisted target filters; initial
  snapshot then bounded delta updates; unsubscribe on disconnect; subscriber cap/backpressure.
- `bermuda_map/map/get`: authorized viewer; sanitized model.
- `bermuda_map/map/save`: admin; full validated model + expected revision; conflict error if stale.
- `bermuda_map/map/export`: admin; sanitized configuration; optional assets archive.
- `bermuda_map/map/import`: admin; validate/dry-run summary then explicit apply.
- `bermuda_map/calibration/start`, `/capture`, `/fit`, `/apply`, `/cancel`: admin;
  bounded sessions and cancellation; fitting never silently applies changes.
- `bermuda_map/options/set`: admin; same validated options model used by HA options flow.

Authenticated HA HTTP views for image upload/read/export archives. Do NOT put floor plans under
`/local` or ordinary unauthenticated static frontend paths. Validate MIME and magic bytes;
limit file size (initial 10 MiB), decoded dimensions (initial 8192 per axis) and image pixel count.
Reject SVG/HTML and external URLs for v0.1. Use opaque asset IDs; no client-chosen filesystem paths.
Privileged endpoints require `require_admin`; location reads require an explicit common policy
(default admin-only, optional signed-in viewers). Check reads as well as writes. Frontend hiding
is not authorization. Never forward arbitrary HA service calls from the frontend.

Frontend code itself can be a static asset; private maps and location data cannot.
Use textContent for labels; no imported HTML, eval, remote scripts, or untrusted SVG markup.

## Positioning model

For candidate point p and receiver i:

`mu_i(p) = A_beacon + offset_i - 10*n*log10(max(distance_3d(p,i), d_min)) - sum(wall_losses) - floor_loss`

Geometry is 2D for walls and movement, with scanner height and assumed beacon height used for
range. Wall segments model effective crossing loss. Thickness is metadata initially, not multiplied
into an unvalidated physical RF model. Handle vertex intersections without double-counting adjacent
segments; openings replace the relevant wall portion rather than adding a second penalty.

Robust RSSI residuals (e.g. Huber), age/noise weights and capped contributions produce log likelihood.
Do not overcount correlated observations or punish absent scanners as proof of distance by default.
Combine with a predicted temporal prior, mask excluded cells and normalize with log-sum-exp.
Keep multiple modes; report ambiguous when separated regions have similar probability.
Movement prior uses doorway-aware connectivity; do not hard-lock a track after a gap/reacquisition.

Start with 0.5 m coarse cells and optional 0.25 m local refinement, not whole-home ultra-fine grids.
Explicit limits: initially 20k coarse cells/floor, 8 floors, 64 placed scanners, 32 selected targets,
2k wall segments and bounded calibration/trail buffers. Validate and show actionable limits.
Prefer per-tile/per-scanner lazy geometry caches over massive full tensor allocations; invalidate
on map/calibration revision. Limit retained caches (initial 64 MiB soft budget).

One shared background compute worker, immutable snapshots, newest-job-wins coalescing;
no concurrent unbounded executor jobs. Results carry observation/map generation IDs and are
ignored if superseded. Initial compute at most ~1 Hz/target; back off under load. Heavy scoring,
calibration, image work and export compression never block HA's event loop. Python executor
work still shares the GIL: bound slices, cancel between chunks and profile only if needed.
UI animation never invents new measurements. Recorder entities write less often than UI deltas.

Insufficient data: one receiver -> broad region, two -> potentially multimodal; poor geometry ->
low certainty; no fresh receivers -> stale then unknown, not infinite motion prediction.
For room output integrate posterior mass over room polygons, add hysteresis, and allow unknown.
Known-floor mode is default; cross-floor inference requires assigned elevations and calibrated
floor losses, otherwise return unknown instead of silently selecting the strongest receiver's floor.

## Calibration

Capture at several known points (including open-space and cross-wall examples), aggregate by
receiver/time window, robustly fit a constrained small parameter set. Fix one reference scanner
and use priors so beacon power and scanner offsets cannot drift together. Initially coordinate
descent / small bounded grid search is sufficient; no generic optimizer dependency required.
Report sample sufficiency, held-out median/tail error and before/after comparison. Do not
simultaneously fit every wall and every beacon parameter from a few points. Calibration applies
only after admin confirmation and is reversible to the previous coefficient set.

## Entity and recorder policy

Four optional outputs/target: position/status with x/y/floor attributes, area, quality,
uncertainty. No source-matrix entities; raw RSSI is websocket-only. Stable unique IDs derive from
integration ID + logical target ID + output type. Register source linkage without exposing raw
MACs in default diagnostics. Coordinates are not GPS and must not be stuffed into a map tracker.
Only update on meaningful changes / configurable intervals; avoid unbounded trail attributes.
Location entity access follows HA entity permissions; default creation/enablement must not leak
restricted location data to voice assistants or dashboards unintentionally.
