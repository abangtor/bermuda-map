# Implementation status — 0.1.0-dev.2

## Implemented in source (not a live-HA acceptance claim)

- [x] W1: source bridge, selected targets, version/structure guard, reload rebind,
  stale expiry, Repairs, options, shutdown and subscriber cleanup.
- [x] W2: HA private Store, revision conflicts, authenticated API/image uploads,
  bounded import validation, local background/scale/scanner editor.
- [x] W3: wall-aware RSSI grid scoring, bounded geometry caches, temporal prior,
  refinement, uncertainty, ambiguity, area mass/hysteresis, live stream and output sensors.
- [x] W4: rooms/materials/openings, walkable/excluded shapes, touch pointer drag,
  undo/redo, numeric coordinates/geometry editor, import/export, guided held-out calibration.
- [x] W5: multiple floors, explicit and calibrated automatic-floor modes, shared-renderer
  bundled dashboard card, health/RSSI matrix, privacy-safe diagnostics, English strings.
- [x] W6 preparation: integration ZIP includes backend, translations, branding and all JS modules.

## Installation repair

The first attempted Marketplace install failed before HA loaded any Python code: it requested
an unpublished `releases/download/main/bermuda_map.zip` and received HTTP 404. `hacs.json` now
uses repository-archive downloads, with a focused regression guard. Metadata refresh and the
real install result must be verified separately; passing Hassfest does not prove installability.

## Additional hardening in dev.2

- Delivery-time freshness checks include solver queue/execution time and clear expired locations.
- Source loss forces entity updates; failed listeners are isolated; unload drains admitted Store writes.
- Save-in-flight edits are retained; undo/redo keeps the latest known server revision.
- User/entry-scoped memory-only navigation drafts; explicit recovery on revision conflicts.
- Image-inclusive portable map bundles with bounded validation, authenticated uploads and ID remapping.
- Draggable vertices and selection/movement/deletion for walkable/excluded polygons.
- Strict boolean/whole-number import validation and versioned frontend module paths for upgrades.

## Verified locally

- [x] 14 focused synthetic adapter/geometry/solver/calibration/schema checks.
- [x] All Python parses; JSON/manifest/translation consistency checks pass.
- [x] All bundled ES modules pass `node --check`.
- [x] Focused Python lint (undefined names, import ordering and unused imports) passes.
- [x] ZIP builds without an npm step or external runtime.
- [x] One Chromium smoke with a synthetic HA facade: panel/card render, pointer wall/polygon editing,
  save race/undo, navigation recovery, portable-background roundtrip and mobile layout. Found/fixed draft-toolbar state and HTTP-origin UUID issues.
- [x] [GitHub lean checks](https://github.com/abangtor/bermuda-map/actions/runs/46341818611) passed.
- [x] [Marketplace/HACS + Hassfest](https://github.com/abangtor/bermuda-map/actions/runs/46341819779)
  passed on the first implementation commit. Final browser fixes have focused checks below.

## Release gates still open

- [x] Marketplace/HACS and Hassfest validation passed (see evidence above).
- [ ] One authorized actual HA/browser smoke session: setup, map rendering, authenticated
  asset upload/read, viewer/edit denials, calibration, bundled card, source reload, own reload.
- [ ] Real-world position accuracy characterized; no numerical accuracy promise is made.
- [ ] Production tag/release (not authorized) and default-catalog acceptance (external review).

Do not close the work-package issues as fully accepted before their real HA acceptance steps.
The owner has not authorized installing/deploying this code into their HA instance.

## Deliberate development limitations

- The Bayesian grid model is approximate. UI uncertainty is model-derived, not a calibrated
  statistical accuracy guarantee. Material presets are guesses until calibration.
- Cross-floor RF uses a shared per-level slab-loss model. Automatic selection requires
  three fresh on-floor receivers on at least two candidate floors; otherwise unknown.
- Calibration fits at most six material groups. One receiver anchors offsets; path exponent
  stays fixed to limit degeneracy. Capture buffers and calibration revert are session-only.
- Lightweight configuration exports exclude image bytes; portable JSON bundles include them
  within a 20 MiB image budget. Raw location history is never exported. Background IDs cannot
  name arbitrary filesystem paths.
- Wall/room/walkable/excluded shapes support selection, movement, draggable vertices and
  deletion. This remains a lightweight floor-plan editor, not a full CAD application.
- Sidebar navigation drafts are recovered in memory for the same user/connection/entry;
  browser reload, logout and lost browser state still require a prior save or export.
- Enabled HA sensor outputs follow HA's own entity permissions, independently of panel policy.
- Full frontend interaction and Home Assistant runtime compatibility remain unverified until
  the short smoke session, even if packaging validators pass.

## Ordered implementation backlog / acceptance tracking

- [W1](https://github.com/abangtor/bermuda-map/issues/1)
- [W2](https://github.com/abangtor/bermuda-map/issues/2)
- [W3](https://github.com/abangtor/bermuda-map/issues/3)
- [W4](https://github.com/abangtor/bermuda-map/issues/4)
- [W5](https://github.com/abangtor/bermuda-map/issues/5)
- [W6](https://github.com/abangtor/bermuda-map/issues/6)
