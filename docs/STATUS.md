# Implementation status — 0.1.0-dev.19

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

## Position percentage attributes in dev.19

- Four outputs per selected target: Position, Area, Quality and Uncertainty. Position
  includes numeric x_percent/y_percent beside existing metre-based x/y attributes, using
  the same position snapshot and existing unclamped conversion/null semantics.
- Upgrade removes only this platform/config entry's legacy percentage registry entries,
  including renamed, disabled and deselected targets. No Recorder purge or automation
  rewriting; operators must update references to the Position attributes.
- 43 focused checks pass, including platform checks for scoped cleanup, preserved unrelated entities, unchanged
  sensor defaults, negative/>100 percentages and absent coordinates. No live deployment.

## Selected-beacon sensor defaults in dev.18

- Selected/saved tracked beacons create all six result sensors enabled by default.
- Upgrade/first-selection migration enables only outputs disabled by the integration's
  former default, belonging to this config entry and a currently selected target.
  User-disabled and other disable reasons remain untouched, as do unselected targets.
- Removing a target stops tracking and makes its existing entities unavailable; no entity
  deletion or live deployment is performed. Sensor permissions/Recorder/exposure remain HA policy.
- 43 focused checks pass, including synthetic platform checks for defaults, scoped migration, dynamic selection,
  no duplicate entities, explicit user disables and unsubscribe cleanup. Live HA migration
  remains unverified until the operator updates/reloads.

## Browser preferences in dev.17

- All sidebar sections, nested beacon settings/help and selected-object inspectors start
  collapsed on first use. Explicit expansion/collapse is respected on redraw and reload;
  selecting objects or drawing doors no longer forces sections open.
- Browser-local preferences restore section states, 0.25 m grid snap, 45° lock and
  Show/Hide controls. Scoped to HA origin, authenticated user and config entry; the
  read-only dashboard card neither reads nor writes the editor preferences.
- Only UI preferences are persisted, never maps, images, live readings or drafts.
  Malformed/blocked/quota-limited localStorage falls back safely. Clearing site storage
  resets preferences. Backend map/solver options still require Save and remain server-side.
- 42 focused checks and the desktop/emulated-touch browser smoke pass, including an
  actual page reload, account/entry isolation, collapsed mobile defaults, preference
  restoration and blocked/corrupt storage. No deployment or physical-phone claim.

## Sidebar usability in dev.16

- Scanner rows use a bare, accessible checkbox with a large label hit area; names are
  flexible-width, ellipsized with full tooltips, and groups have separate compact badges.
- Name/group search filters placed scanners on the current floor without rebuilding the
  sidebar or losing typing focus. Counts explicitly include hidden selections; Group,
  Ungroup and Clear actions update in place and disable when not applicable. Selection
  clears on explicit floor/account changes and invalid scanner IDs are pruned.
- Sidebar sections have consistent cards, icons, aligned form fields and correctly sized
  checkboxes. Floor/background and admin live-position details start collapsed; selected
  object editing is first. Tracked-beacon settings collapse individually. Scanner help is
  expandable instead of repeated inline instructions. Selected scanner coordinates have
  metre/dB labels. Section state, independent scroll and grouping behaviour remain intact.
- Sidebar is 360px on desktop; mobile retains its bounded layout and touch-sized row
  targets. One outer scanner scrollport; no nested scanner-list scrolling.
- 42 focused checks and the single expanded desktop/emulated-touch smoke pass, including
  a 35-scanner synthetic list, long names, search/hidden selections and grouping actions.
  No deployment or actual HA/phone-rendering claim.

## Door direction in dev.15

- Selected doors have independent Flip hinge and Flip swing buttons with pressed-state
  indicators; all four combinations are drawn by the shared panel/card SVG renderer.
  Hinge mirrors along the opening; swing mirrors across the wall, in segment-local
  coordinates so diagonal/reversed walls work without editing wall geometry.
- Optional boolean orientation fields survive HA map validation/storage/import/export;
  old openings default to the original orientation. Strict validation rejects non-booleans.
  Drag/resize, undo/redo and Save preserve the settings. No schema-version bump required.
- Visual-only metadata: opening width, coordinates, attenuation and movement permission
  do not change. 42 focused checks and desktop/emulated-touch Chromium smoke pass;
  no actual HA/phone rendering or deployment claim.

## Toolbar and editor usability in dev.14

- Grouped responsive navigation, tool and history/snapping controls replace the
  horizontally scrolling action strip. Every drawing tool remains accessible; active
  desktop tools show their names, other icons have accessible names and tooltips.
  Mobile retains the named tool picker and 44px touch targets.
- Header separates the HA menu, floor picker, controls toggle and save/reload actions;
  unsaved changes have a highlighted save button and dot. Current-drawing actions are
  contextual rather than permanently disabled clutter. A live point count and shared
  redraw updates keep Finish/Remove/Cancel in sync, including image scaling.
- Panel-scoped Ctrl/Cmd S, Z, Shift Z (or Y) save/undo/redo; form controls keep native
  text editing, dialogs/viewers are excluded, and map/toolbar focus survives redraws.
  Editing dismisses a stale Saved notice without erasing conflict/error messages.
- 41 focused checks, synthetic desktop/emulated-touch browser regression and packaging
  pass. Actual HA/physical-phone behaviour remains unverified; no deployment.

## Architectural opening symbols in dev.13

- Shared panel/card SVG renderer now cuts genuine transparent gaps in wall geometry.
  Doors show jambs, a leaf, hinge and quarter-circle swing; windows show a frame and
  parallel glazing lines. Symbols follow each segment's angle, width and thickness;
  line weights remain readable while zooming. Selected openings retain highlighting.
- Placement previews use the same symbols (red when overlapping); touch hit corridors,
  select/drag/resize, undo and legacy imports remain supported without a data migration.
- Door swing is a visual convention only, not measured door state or a movement-rule
  change. Existing attenuation/passability settings and positioning are unchanged.
- Focused offline checks and synthetic desktop/touch Chromium regression passed;
  no deployment or actual HA/physical-phone rendering claim.

## Scanner groups and usable openings in dev.12

- Select placed scanners with checkboxes and Group selected / Ungroup selected; named
  same-floor groups persist in maps/imports/exports. Each retains its position and offset.
- Shared age-weighted influence budget per group in RF scoring, power bias, calibration
  objective and held-out errors/grid. Geometry, temporal novelty/reacquisition and automatic
  floor eligibility count independent groups, not correlated switch quantities.
- RSSI matrix shows group/effective weight, and position details distinguish receiver and
  independent-location counts. No automatic grouping across walls or invented positions.
- Door/Window tools project taps onto actual polyline segments with a placement preview,
  width in metres, overlap checks, select/drag/resize/delete/undo, effective dB loss and
  independent movement passability. Windows default to 2 dB/non-passable, doors to 0 dB/passable;
  these are starting estimates, not measured material specifications. Existing openings load.
- 41 focused checks and expanded synthetic Chromium desktop/emulated-touch smoke pass.
  No deployment, actual HA rendering, physical phone or measured RF improvement claim.

## Mobile usability in dev.11

- Compact single-row mobile header with labelled icon buttons and highlighted unsaved state;
  native drawing-tool picker instead of a long offscreen tool strip, 44px controls and 16px
  form text to avoid iOS focus zoom. Accessible button names retained for screen readers.
- Portrait map / independently scrollable controls split; landscape places controls beside
  the map. Hide controls still expands the map; no global HA/body overflow changes.
- Two-finger pinch zoom and pan in all tools (including viewers/card), with anchor-preserving
  transforms, pointer capture, cancellation cleanup and no leftover-finger drawing.
- Explicit Finish / Remove last point / Cancel actions plus touch-accessible 45° wall lock;
  larger wall/scanner/vertex touch targets and unchanged desktop Ctrl snapping.
- Existing 35 focused checks and expanded Chromium smoke pass, including browser-emulated
  real touch events for drawing, pinch/pan/cancel, portrait/landscape and page overflow.
  Physical phone / Companion App acceptance remains unverified. No deployment performed.

## Calibration fixes in dev.10

- Static same-floor RF grid validation replaces the live tracker acceptance gate, which
  could withhold all ambiguous estimates and make an otherwise useful fit impossible to validate.
- Preserve existing reference receiver offset; analytically initialize common reference RSSI,
  refine to convergence with bounded passes, and regularize receiver changes around current values.
- Repeated coordinates stay in one train/holdout split. Held-out spots require three training-seen
  receivers; static validation scores every spot and never discards hard cases.
- Require >=0.1 dB median held-out signal improvement and no median static position regression
  beyond half a grid cell. Rejected fits remain blocked; this is not an unconditional Apply override.
- Human-readable reasons and before/after metrics in the guide; Apply disabled for rejected fits.
- Five focused calibration regressions added (35 checks total); synthetic browser regression
  covers fit reasons/metrics and live Apply gating. Not deployed or verified with actual captures.

## Wall-aware tracking in dev.9

- Replaced capped point-distance/soft wall penalties with a sequential grid posterior and
  lazy doorway-aware navigation graph. Closed walls, endpoint/collinear shortcuts, thin excluded
  regions and walkable gaps block motion. Overlapping walkable polygons retain union semantics.
- Median/time-filtered RSSI, per-receiver MAD noise, age weights, Student-t residual scoring,
  bounded common-power nuisance fit and new-reading weighting. Stale receivers cannot provide
  enough geometry by themselves. Map/source changes reset worker state and caches.
- Posterior diffusion retains hypotheses; legal geodesic reach bounds movement. Contradictory
  unreachable locations require fresh sustained evidence and withhold coordinates while
  reacquiring. Recovery clears trails; doorway paths do not draw through-wall shortcuts.
- Conservative uncertainty retains radio-only ambiguity instead of turning smoothing into
  a precision claim. Live per-scanner wall-loss/residual diagnostics and stability/recovery options.
- Thirty focused checks and the synthetic browser smoke pass, including walls-vs-no-walls,
  stationary noise, genuine doorway movement, asynchronous stamps, recovery deduplication,
  stale geometry, exclusions/union masks, off-map bounds, invalidation and cancellation.
- Not deployed automatically. Real radio accuracy, performance on a maximum-size household
  map, and improvement in the owner's installation remain unverified.

## Authorized sidebar in dev.8

- Panel registration uses HA's native admin-only gate when Allow viewers is off, hiding
  Bermuda Map from normal users instead of offering an unauthorized navigation destination.
- Both sidebar visibility and viewer-access changes update panel registration on save,
  including integration options/imports. Hidden sidebar still applies to admins as before.
- Backend map/image/WebSocket authorization is unchanged. Not automatically deployed;
  live multi-user sidebar acceptance remains unverified.

## Guided calibration in dev.7

- Choose a spot, move there, explicitly start the 12-second capture. Map overlay shows beacon,
  step, point count and hold-still/move/retry instructions, even with the sidebar hidden.
- Marked spot has a shrinking countdown ring anchored to its coordinates. HA publishes capture
  duration/remaining time; a local animation never declares success before server confirmation.
- Confirmed points allow movement; insufficient data offers retry. Capture is locked against
  extra map clicks, floor-specific and cleaned up on disconnect/cancel. Timer state is not saved.
- Focused checks and synthetic browser smoke pass; not automatically deployed or live-HA verified.

## Scanner picker in dev.6

- Placement dropdown excludes scanners already placed on any floor. Placement clears the choice;
  stale choices cannot move existing scanners. Removing a placement or undo restores availability.
- Empty dropdown shows "All scanners placed" and is disabled. Existing placements remain editable.
- Not deployed automatically.

## Wall drawing in dev.5

- Live rubber-band preview from the last wall point to the cursor; movement updates only
  a non-interactive SVG overlay, not the entire map or sidebar.
- Hold Ctrl to constrain to the nearest 45-degree direction (horizontal/vertical included).
  Key press/release updates an idle cursor preview immediately. Placement uses the same endpoint
  calculation; angle constraints take precedence over grid snapping when both cannot be satisfied.
- Floor-edge clipping preserves the constrained direction. Escape, completion, tool switches,
  pointer leave/cancel and window blur clear the preview; it never enters saved geometry.
- Nineteen focused checks and the single synthetic Chromium smoke pass, now including live
  preview, stationary modifier changes, axis/diagonal snapping, grid-off, boundary and completion.
- Not deployed automatically. Actual HA-browser acceptance remains open.

## Installation repair

The first attempted Marketplace install failed before HA loaded any Python code: it requested
an unpublished `releases/download/main/bermuda_map.zip` and received HTTP 404. `hacs.json` now
uses repository-archive downloads, with a focused regression guard. The corrected branch has
now been installed and its config entry verified loaded in actual HA; passing Hassfest alone
was not sufficient evidence of installability.

## Actual HA backend checks (prior dev.2 build)

- [x] Corrected development branch installed and a config entry is loaded.
- [x] Running integration version `0.1.0-dev.2`; supported Bermuda `0.8.7` source reports healthy.
- [x] Authenticated `bermuda_map/bootstrap` returns the default map and discovered device inventory.
- [x] HA panel registry contains the sidebar panel and correct versioned JS module path.
- [x] Diagnostics report no Bermuda Map issues; inspected logs contain only the earlier installer errors,
  not a new Bermuda Map runtime exception.
- [ ] Actual viewer rendering, private image flows, physical scanner placement, live location solving,
  calibration and reload/permission acceptance remain unverified.

These checks did not invent coordinates, select targets, change the map, restart HA or toggle
existing devices. The map is still empty; physical geometry must be supplied before location
accuracy can be evaluated. Live household identifiers/layouts are not copied into this repository.

## Viewport scroll repair and remaining work in dev.4

- Reproduced dev.3 overflowing an auto-height/padded HA-like wrapper: a 900px viewport
  contained a 1,396px panel. The old synthetic test forced `100vh`, masking the dependency.
- Standalone editor now binds its height to the actual available viewport, subtracting ancestor
  bottom padding/borders and respecting explicitly smaller containers. Resize/visual-viewport
  observers update the bound and are cleaned up on detach. No global HA/body overflow hacks.
- Browser regression no longer supplies a fixed parent/host height. It covers padded auto-height
  wrappers, changed header height, an explicit smaller parent, sidebar scrolling at viewport
  bounds, mobile resizing, navigation reattachment and dashboard-card sizing isolation.
- Remaining percent-coordinate work: optional outside-map search margin (0–100%, default 0).
  100% searches -100% through 200% of the floor frame; outside inference is real model scoring,
  not percent conversion of invented coordinates. Exclusions and the 20,000-cell cap still apply.
- Nineteen focused checks include synthetic negative-coordinate reconstruction and grid/exclusion
  policy checks. Actual RF/outdoor accuracy is not established by these checks.
- dev.4 is prepared for installation, not automatically applied to the owner's running HA.

## User-friendliness and coordinate outputs in dev.3

- Double-click/double-tap completes walls and polygons, with duplicate-endpoint protection;
  Enter also finishes and Escape cancels. Button completion remains available.
- Icon-labelled actions and contextual drawing hints; no external icon font or frontend package.
- Map/header/toolbar remain within the panel; controls have their own scrollport on desktop/mobile.
  Open control sections and scroll position survive edits. Controls can be collapsed.
- Integration options hide the HA sidebar entry for admins as well as other users, without
  removing the direct route/card, and choose the editor-controls sidebar default.
- Separate Position X/Y percentage sensors per tracking target, unclamped coordinate conversion,
  stale/unknown rejection, and origin/floor metadata. Disabled by default like existing outputs.
- Seventeen focused checks include coordinate-frame/extents and panel visibility contract tests.
  The existing single browser smoke now checks double-click/Enter finish, action icons, independent
  scrolling and mobile controls collapse in addition to its previous checks.
- This update is committed for installation, not automatically deployed. Prior dev.2 backend
  verification is not claimed as live acceptance of the new dev.3 features.

## Additional hardening in dev.2

- Delivery-time freshness checks include solver queue/execution time and clear expired locations.
- Source loss forces entity updates; failed listeners are isolated; unload drains admitted Store writes.
- Save-in-flight edits are retained; undo/redo keeps the latest known server revision.
- User/entry-scoped memory-only navigation drafts; explicit recovery on revision conflicts.
- Image-inclusive portable map bundles with bounded validation, authenticated uploads and ID remapping.
- Draggable vertices and selection/movement/deletion for walkable/excluded polygons.
- Strict boolean/whole-number import validation and versioned frontend module paths for upgrades.

## Verified locally

- [x] 19 focused synthetic adapter/geometry/solver/calibration/schema checks.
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
Installation has now been completed and backend checks performed. Broader changes, restarts
and production release/catalog submission remain separate from these checks.

## Deliberate development limitations

- X/Y percent conversion is not clipped. Search is floor-constrained by default; experimental
  outside margins are opt-in, bounded and subject to RSSI/calibration ambiguity.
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
- Actual HA setup, source connection, diagnostics and panel/bootstrap registration have been
  verified. Full frontend interaction, real positioning and lifecycle/permissions acceptance
  remain unverified until the remaining smoke steps.

## Ordered implementation backlog / acceptance tracking

- [W1](https://github.com/abangtor/bermuda-map/issues/1)
- [W2](https://github.com/abangtor/bermuda-map/issues/2)
- [W3](https://github.com/abangtor/bermuda-map/issues/3)
- [W4](https://github.com/abangtor/bermuda-map/issues/4)
- [W5](https://github.com/abangtor/bermuda-map/issues/5)
- [W6](https://github.com/abangtor/bermuda-map/issues/6)
