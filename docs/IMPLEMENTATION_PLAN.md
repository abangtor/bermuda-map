# Fast-track full implementation plan

Implementation is now present in the development branch. This document preserves the original
acceptance scope; [STATUS.md](STATUS.md) distinguishes source implementation from live acceptance.

## Product and fixed decisions

**Bermuda Map**, domain `bermuda_map`, is one custom integration installed from
Marketplace/HACS. Backend, map panel, and optional Lovelace card ship together.
HA's authenticated HTTP/WebSocket facilities serve everything. No external service,
container, App/add-on, broker, cloud dependency, or extra frontend installation.
Bermuda itself is a prerequisite, not embedded or auto-downloaded.

Plan B is fixed: subscribe to the selected Bermuda entry's coordinator and read its
internal observations. No HA state/sensor polling; no automatic mass-enabling of entities.
Initial adapter target is Bermuda 0.8.7; forward compatibility is explicit, not assumed.
Target HA 2026.11+ rather than spending time on legacy compatibility.

### Fastest implementation choices

- Native ES modules + custom elements + SVG. Ship source directly. No React, TypeScript,
  webpack, npm runtime, CDN fonts or image-generation pipeline.
- Share renderer, transforms and editor primitives between sidebar panel and bundled card.
- Python standard-library geometry and grid posterior; no SciPy/NumPy/ML framework.
- Start with a single-floor vertical slice, but version storage/API for multiple floors immediately.
- Build ordinary CRUD + undo before clever editing aids. Use native file input and HA dialogs.
- Coarse-to-fine candidate scoring plus precomputed geometry, bounded work and newest-job-wins.
- Small synthetic checks + one short actual HA smoke session. No extended test campaign.
- Do not implement a second Bluetooth acquisition pipeline, dump-service polling fallback,
  alternative solver framework, or public Bermuda API proposal during this build.

## Committed v0.1 scope

### Installation / HA integration

- UI config flow selecting one loaded compatible Bermuda entry; one installation entry.
- UI options: targets, stale threshold, assumed beacon height, resolution, update cadence,
  history limits, privacy/view permissions and calibration settings.
- Detect supported Bermuda versions and validate the runtime contract.
- Late load/reload/reconnect handling, clean unload, safe shutdown, diagnostics and Repairs.
- One device per logical target, stable IDs, translated English strings initially.
- Bundled frontend, local assets, packaged brand, release ZIP, install documentation.
- Remove integration with explicit distinction between removing config and deleting user map data.

### Maps / editor

- Multiple floor records; useful one-floor operation first; explicit scanner/floor assignment.
- PNG/JPEG/WebP background upload, opacity, pan/zoom, real-world scale and origin.
- Rooms and walkable polygons; room/HA-area mapping, excluded regions.
- Wall polylines with material preset, effective dB loss, optional thickness metadata.
- Door/opening segments with separate attenuation and movement behaviour.
- Scanner auto-discovery, drag placement, height, correction and health/freshness overlay.
- Beacon allowlist, colors, labels and short bounded trails.
- Select/move/delete, snap-to-grid toggle, undo/redo, touch pointer interactions,
  explicit save/cancel, unsaved-change warning and accessible form alternative for coordinates.
- Versioned map export/import; validate first and require confirmation before replacement.
- Background image re-scaling must not move real-world scanner/wall coordinates.
- All files are local. Floor plans are private and not served from an unauthenticated static URL.

### Positioning

- Snapshot direct Bermuda observations; most recent valid reading per logical target/scanner.
- Raw RSSI-domain inference with scanner corrections and beacon reference power.
- Effective wall-crossing loss and optional floor loss; separate radio and movement geometry.
- Robust residual scoring, age/reliability weighting, light smoothing without repeated-sample inflation.
- Grid posterior, coarse-to-fine search, temporal prediction with realistic movement bounds.
- Door-aware motion transitions; uncertainty region, ambiguity and poor-geometry indicators.
- Distinguish no-data, stale, insufficient-geometry, ambiguous, tracking and uncalibrated states.
- Known-floor mode by default. Automatic floor selection is opt-in and must return unknown
  rather than force a result when floor evidence is inadequate.
- Never turn one RSSI reading into a confident dot. Never extrapolate indefinitely after loss.

### Calibration / diagnostics

- Wizard: mark known map point, select target, record for a bounded interval, repeat.
- Fit beacon reference level, scanner correction and a SMALL grouped material parameter set.
- Fix a reference scanner / apply priors to remove parameter degeneracy; minimum sample checks.
- Hold out a few points; report before/after error and reject unstable fits.
- RSSI matrix, observation age, contributing scanners, score/residual view, scanner offline notice.
- Privacy-safe default diagnostics; export raw calibration only as an explicit admin action.

### Outputs / frontend

- Live local map with beacon dots + uncertainty, not deceptive precision; per-target details.
- Read-only bundled Lovelace card reusing panel renderer; no second Marketplace package.
- Position sensor state (`tracking`, `ambiguous`, `stale`, etc.) with x/y/floor/age attributes;
  area sensor, quality sensor, optional uncertainty sensor. Stable per-target device association.
- Sensor writes throttled separately from map updates; no raw matrix in state attributes.
- No latitude/longitude fabrication and no automatic reassignment of Person entities.
- Viewer mode and admin editor mode; websocket authorization includes all target/image access.

## Execution order / work packages

### W1 — Reliable foundation and observation bridge

**Prepared:** manifest, HACS metadata, UI entry selection, fail-closed Bermuda minor-version
gate, observer foundation, normalization and count-only diagnostics.
**Finish:** HA runtime verification; config-entry state subscription; automatic rebind after
Bermuda reload; Repairs; options flow; lifecycle cleanup; selected-target settings.

**Done when:** selected targets produce timestamped snapshots with diagnostic distance
entities disabled, and a Bermuda reload recovers without duplicate listeners.
Do not claim missing per-packet data can be reconstructed from snapshots.

### W2 — Persisted model, secure API and minimal useful editor

Implement `storage.py`, `websocket.py`, `http.py`, panel registration, shared frontend modules.
Upload/serve protected background, scale, place scanners, choose a target, save and reload.
Use HA Store versioning, optimistic revision checks, debounced writes, bounded upload limits.

**Done when:** a real saved floor plan survives integration reload/restart and shows scanner
positions; unauthenticated reads and non-admin edits fail. A non-admin authorized viewer
can see the live view but never edit.

### W3 — Working position end-to-end

Implement pure `geometry.py` and `positioning.py`; RSSI scoring without walls first,
then wall-crossing loss; normalized posterior and temporal prior; live subscription.
Create position/area/quality entities and short trails.

**Done when:** synthetic known positions approximately reconstruct, stale data becomes unknown,
and a selected real beacon appears with honest uncertainty. No wall-clock accuracy promise.
This is the first internally usable vertical slice, NOT a release shortcut that drops W4/W5.

### W4 — Feature-rich editor and calibration

Rooms, polygons, walls/materials, openings, touch editing, undo/redo, imports/exports,
calibration wizard and held-out error comparison. Reuse existing controls rather than
introducing another rendering library. Persist scanner placements across renames.

**Done when:** user can configure a whole floor without YAML or developer tools, and calibration
reports whether it improved held-out measurements rather than always declaring success.

### W5 — Product finish

Multiple floor selection, guarded automatic-floor mode, bundled card, translated strings,
health overlays, quality states, permissions, redacted diagnostics, options and clean removal.
Optimize only observed bottlenecks; enforce grid/target/geometry caps with clear errors.

**Done when:** all committed v0.1 scope is complete or a documented blocker is accepted by owner.
Do not quietly defer committed features to call it finished.

### W6 — Lean validation and release preparation

Run local checks and current HACS/Hassfest validation; one concise HA smoke pass with owner
authorization; fix blocking failures; build reproducible integration ZIP. Tag only when release
authorized. Custom repository installation first; default-catalog submission separately.

**Done when:** a clean release ZIP contains all frontend assets and can install/configure in HA;
status documents accurately distinguish tested, unverified and known-limited behaviour.

## Explicitly deferred (not v0.1 blockers)

Particle filter (grid temporal posterior is enough), learned fingerprinting/ML, 3D CAD,
UWB/AoA, automatic material recognition, photorealistic RF simulation, arbitrary live HA door
bindings, community floor-plan cloud, a full map-design suite, multilingual translation campaign,
long-term database/tracking history, CI browser farm, legacy HA support and exhaustive RF benchmarking.

## Scope guardrails

Speed means shared code, few dependencies and small checks—not bypassing auth, shipping a blocking
solver on HA's event loop, releasing a fake-complete UI, or promising GPS-like precision.
Bermuda subscriptions do not increase radio packet cadence. More frequent frontend redraws do not
make old observations new. Default numerical settings are tunable starting points, not accuracy claims.
