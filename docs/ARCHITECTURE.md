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

Implemented module layout:

```
custom_components/bermuda_map/
  __init__.py const.py manifest.json config_flow.py diagnostics.py
  bermuda_adapter.py models.py storage.py websocket.py http.py
  geometry.py positioning.py calibration.py sensor.py panel.py
  strings.json translations/en.json
  frontend/panel.js card.js view.js renderer.js api.js styles.js drafts.js bundle.js icons.js viewport.js
  brand/icon.png
```

Backend and frontend modules are now implemented; see STATUS.md for validation evidence. Use native custom elements and SVG; preserve the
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
Result delivery rechecks ages against the solve-input clock, including queue/execution delays;
expired results clear coordinates/area/trails. Sensor reads use the same freshness helper.

`Scanner`: stable registry/source identity, floor ID, x/y/z metres, correction dB, enabled.
A scanner rename never changes its map position. Explicitly confirm identity migration if source
identifiers change. Optional named same-floor groups share one evidence budget. Geometry/temporal and calibration logic count independent groups; each receiver retains its true coordinates and offset. Missing/stale members cannot increase group weight.

`Map` schema v1:
- revision, map ID/name, floors (floor ID, label, HA floor reference, elevation)
- background asset ID/transform/opacity; no arbitrary server paths or remote URLs
- walkable/excluded polygons, room polygons and HA area mappings
- wall segments/polyline, material group, effective loss dB, optional thickness
- typed door/window/opening segments with radio loss and independent movement passability; no overlapping ranges
- named same-floor scanner groups; ungrouped receivers default to independent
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

## Implemented API

Payload model version is `schema_version: 1`. The development API consolidates writes into
one administrator-only command instead of registering one handler per button:

- `bermuda_map/bootstrap`: authorized viewer; config-entry ID, map, source metadata, live state, HA areas/floors.
- `bermuda_map/subscribe`: authorized viewer; initial/live state, revoked/unloaded events,
  maximum 32 subscribers, disconnect unsubscribe.
- `bermuda_map/command`: administrator only; `action` + `data`.
  - `save`: `map`, `expected_revision` (atomic save/conflict check).
  - `export`: configuration only (no raw readings or private image bytes).
  - `import`: `map`, `apply: false` for validation; `apply: true`, `expected_revision` to commit.
  - `calibration/start`: `target_id`; known floor required.
  - `calibration/capture`: `x`, `y`, optional `duration` (5–30 seconds).
  - `calibration/fit`, `calibration/floor_fit`, `calibration/apply`, `calibration/cancel`,
    `calibration/revert`: session workflow; failed/obsolete fits cannot apply.
- `POST /api/bermuda_map/assets`: authenticated administrator; raw image body, 10 MiB maximum.
- `GET /api/bermuda_map/assets/{id}`: authorized viewer; unshared/unreferenced asset reads denied.
- `DELETE /api/bermuda_map/assets/{id}`: administrator; rejects assets referenced by saved map.

Selected targets and solver settings are part of the validated map. The HA options flow edits
the same settings model. Incoming JSON commands are capped at 2 MiB. Subscription state is
bounded and published at estimator cadence; HA connection transport provides queue handling.
Static frontend code is public; no map/image/location payload is embedded in those assets.
Frontend modules use a versioned URL directory so relative child imports also change on upgrades.

Portable bundles are assembled/validated in the admin browser, not accepted as an oversized WS
payload: up to 20 MiB image bytes and a 30 MiB JSON file. Geometry/settings are validated first;
images are uploaded through authenticated bounded HTTP, IDs are rewritten, then the map is saved
with its expected revision. Failed imports clean up only newly uploaded, unreferenced images.
Memory-only draft recovery uses a WeakMap keyed by connection and scoped to user + config entry;
no persistent draft storage. UI-only preferences (section states, grid snap, angle lock and
controls visibility) use guarded localStorage scoped to HA origin/user/config entry,
separate from map data and the read-only card. Server revision changes require explicit recovery, not silent overwrite.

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

Robust RSSI residuals (Student-t since dev.9), age/noise weights and capped contributions produce log likelihood.
Do not overcount correlated observations or punish absent scanners as proof of distance by default.
Combine with a predicted temporal prior, mask excluded cells and normalize with log-sum-exp.
Keep multiple modes; report ambiguous when separated regions have similar probability.
Movement prior uses doorway-aware connectivity; do not hard-lock a track after a gap/reacquisition.

Start with 0.5 m coarse cells and optional 0.25 m local refinement, not whole-home ultra-fine grids.
Explicit limits: initially 20k coarse cells/floor, 8 floors, 64 placed scanners, 32 selected targets,
2k wall segments and bounded calibration/trail buffers. Validate and show actionable limits.
Prefer per-tile/per-scanner lazy geometry caches over massive full tensor allocations; invalidate
on map/calibration revision. Limit retained caches (initial 64 MiB soft budget).

One shared estimator worker, immutable snapshots, newest-model-wins coalescing;
no concurrent unbounded executor jobs. Results carry source/map generation IDs and are
ignored if their source/map has been superseded. New observation arrival does not starve an already-running solve; the latest snapshot is processed next. Initial compute at most ~1 Hz/target; back off under load. Heavy scoring,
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

Four enabled-by-default outputs/selected target: position/status with x/y/x_percent/y_percent/floor attributes, area, quality and uncertainty. No source-matrix entities; raw RSSI is websocket-only. Stable unique IDs derive from
integration ID + logical target ID + output type. Register source linkage without exposing raw
MACs in default diagnostics. Coordinates are not GPS and must not be stuffed into a map tracker.
Only update on meaningful changes / configurable intervals; avoid unbounded trail attributes.
Location entity access follows HA entity permissions independently of panel viewer policy.
Selecting/saving a tracked beacon creates all four outputs enabled by default (dev.19).
Existing INTEGRATION-disabled outputs for selected targets are enabled on setup/first selection;
USER/CONFIG_ENTRY/DEVICE disables are preserved. Unselected targets are not migrated or newly
created. Deselecting makes registered outputs unavailable; it does not delete registry entries.
HA exposure and Recorder settings remain under the operator's control.

## dev.3 editor and coordinate-output contract

`show_sidebar` and `show_editor_sidebar` are validated boolean map/integration options, default
true. HA options and map settings use the same store. The frontend panel registration
sets `show_in_sidebar` explicitly (no admin exception), preserving the direct route for
authorized users. Since dev.8 it also sets `require_admin = not allow_viewers`, so private
maps are absent from non-admin navigation. Both options refresh registration on save;
backend authorization is independent and unchanged. The editor's local Show/Hide controls override is view-local.

The panel is a bounded flex/grid layout; only its toolbar and controls have scrollports.
The shared renderer's map SVG has its own class so bundled action SVG icons do not inherit
map sizing or touch behaviour. Details/open state and sidebar scroll survive full control redraws.

Double-click completion also recognizes a pointer pair because replacing SVG children can
suppress native dblclick dispatch. Consecutive duplicate endpoints are ignored; native-handler
fallback handles small pointer jitter, and concurrent finish dialogs are guarded.

`x_percent` / `y_percent` use the actual position's floor ID. `100*x/width`, `100*y/height`,
rounded to two decimal places; no 0–100 clamp, no [-100,200] rescaling, no browser-viewport dependence.
Nonfinite, absent, stale or unknown-floor values return no coordinate. Since dev.19 these are numeric Position sensor attributes alongside metre-based x/y,
not separate entities; null denotes missing/invalid coordinates. Setup removes legacy
x/y-percent registry entries only for this platform/config entry, independent of entity_id
renaming or target selection. Recorder history is retained; dashboard/template references
must be updated by the operator.
The solver's search remains floor-constrained; format support for negative/>100 coordinates
must not be advertised as actual outside-floor localization.

## dev.4 viewport sizing and off-map inference

`viewport.js` bounds standalone panel height using its viewport-relative top, visual viewport,
ancestor padding/borders and genuinely constrained container bounds. It must not infer a limit
from an auto-height ancestor's used pixel height. Resize/scroll observation is RAF-coalesced,
style writes are deduplicated, and all observation/listeners are removed on detach. Cards opt out;
no body/document overflow style is changed. Test wrappers must not force `100vh` on the panel.

`outside_margin` is a validated percentage in [0,100], default 0. Search bounds are
`(-width*m,-height*m,width*(1+m),height*(1+m))`, where `m=outside_margin/100`.
Grid validation, coarse scoring, cache keys, refinement and frontend fit view use those bounds.
The map's own width/height, background transform and sensor coordinate frame do not change.
Indoor walkable polygons apply inside the floor; the explicitly enabled outside margin is
searchable unless excluded by an exclusion polygon. All candidate cells (inside + outside)
share the existing per-floor 20,000-cell budget. `outside_map` identifies results outside the
original frame and is cleared together with stale coordinates. No RF accuracy claim follows
from synthetic reconstruction, and no-data/poor-geometry cases still do not invent a location.

## dev.5 wall cursor preview

`drawing.js` computes the same endpoint for preview and committed wall points. Ctrl projects the
cursor onto the nearest 45-degree world-space ray from the last draft vertex; ray-length clipping
preserves the direction at floor bounds. Angle constraints take priority over the .25m grid.
`view.js` updates a pointer-transparent SVG overlay on hover and Control key changes, without
rebuilding map children or sidebar controls on every mouse move. Global modifier/blur listeners
are attached/detached with the element. Preview state is transient, never persisted or added to undo.

## dev.7 calibration guidance

Calibration live status includes safe capture geometry, duration and remaining seconds, plus
last confirmed/failed point geometry; monotonic server stamps and raw buffers remain private.
The editor marks a pending spot without starting capture. Explicit Start recording sends the
existing capture command. Browser monotonic elapsed time animates only the ring; backend
capturing/last_capture remains authoritative for movement permission. The overlay remains
visible with controls hidden and is floor-scoped. Timers stop on completion/cancel/disconnect.

## dev.9 sequential wall-aware tracking

`tracking.py` separates radio propagation from motion. Passable intervals are subtracted from
movement barriers; closed endpoint/collinear tests prevent corner shortcuts. An indexed lazy
8-neighbour grid checks the entire segment against excluded and union-of-walkable geometry.
Off-map permission changes at the map frame, not at an arbitrary image edge. Each floor shares
a graph between targets, invalidated with model/source generation. Grid stays <=20k nodes;
bucket references are capped at 200k (large/remainder segments use a fallback list). Cancellation
is checked during construction/search and partial graphs are never cached.

Prediction maintains per-target histogram mass, diffuses over clear graph edges (<=8 steps,
2048 retained diffusion cells), and includes reachable-space exploration to avoid freezing a
mode. Dijkstra reach uses elapsed time and configured speed plus a cell-size allowance. Closed
walls are not merely a cost. The displayed anchor also constrains continuity so a secondary
hypothesis cannot teleport the dot across a solid wall. Refinement uses clear segments; trails
include route waypoints when needed. Full stored posterior is one float array/grid/target.

A bounded four-second/five-observation median+time filter and MAD noise estimates precede
Student-t scoring. Age weights reduce stale receiver influence, and geometry needs at least
three noncollinear sufficiently weighted receivers. With >=4 receivers a regularized +/-6 dB
common nuisance offset absorbs some shared signal-power changes, without changing calibrated
wall/receiver parameters. Measurement reinforcement is scaled by genuinely new receiver count;
an identical signature does not re-filter/reinforce or append a trail. Async stamps no longer
drop the prior when the maximum timestamp stays unchanged.

Contradictory evidence outside legal reach increments a spatially consistent recovery proposal
only on multi-receiver fresh updates. Default 3 updates and >=2s are required. During conflict,
status is reacquiring with null x/y/area. Reacquisition/gaps allow reinitialization; the map is
not a permanent lock to an initially wrong room. Trails reset on recovery. Radio-only credible
spread lower-bounds reported uncertainty; temporal stability never claims calibrated accuracy.
`model_cost` remains radio-only for comparative floor scoring, not a prior-dependent score.

New bounded map options (`tracking_memory`, `reacquire_updates`) default through schema validation
for existing stores/imports and are exposed through the existing options flow/editor. Per-scanner
wall-loss, residual, noise/weight diagnostics are live-only; no observation-matrix entities or
Recorder history are added. Only compact motion/wall summary attributes reach the position sensor.
