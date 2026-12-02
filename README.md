# Bermuda Map

**Wall-aware indoor Bluetooth positioning and a floor-plan editor, entirely inside Home Assistant.**

> **Development build: 0.1.0-dev.19.** The backend and bundled frontend are implemented.
> Forty-two focused synthetic checks, Python/JavaScript syntax checks, one synthetic browser smoke,
> GitHub CI and Marketplace/HACS/Hassfest validation pass.
> **Prior dev.2 backend verified in actual HA:** setup, Bermuda connection, diagnostics and panel/bootstrap registration.
> The dev.9 wall-aware tracking update has focused local checks but has not been deployed automatically.
> Actual browser rendering, physical positioning and full lifecycle/permission acceptance remain unverified.
> This is not a production accuracy or compatibility guarantee. See [status](docs/STATUS.md).

Doors and windows use architectural SVG symbols: door leaves/swing arcs and framed
double-line glazing, with true wall gaps and matching placement previews. Door swing
is a drawing convention; signal-loss and movement settings stay independent.
Select a door using **Select / move**, then use **Flip hinge** and **Flip swing**
under **Selected opening** to mirror either direction. Save changes to persist it.

## Features

- Direct Bermuda coordinator access—no per-scanner/per-beacon diagnostic sensor matrix.
- Bundled sidebar editor and read-only dashboard card. No separate frontend installation.
- Local PNG/JPEG/WebP background upload, real-world scale, pan/zoom, opacity and origin.
- Scanner discovery, placement and dragging; editable x/y/height and radio correction.
- Searchable scanner list with compact grouping checkboxes/badges and live selection counts;
  collapsible sidebar cards and a selected-object inspector at the top.
- Rooms linked to HA areas, walls/material presets, doors/openings, walkable/excluded polygons.
- Responsive grouped toolbar, contextual drawing controls, live point counts, accessible icon tooltips,
  and Ctrl/Cmd S / Z / Shift Z shortcuts (native text editing preserved).
- Icon-labelled tools, double-click/double-tap or Enter to finish drawing, touch pointer editing,
  draggable polygon vertices, undo/redo, coordinate forms and explicit save.
- Viewport-bounded standalone panel (including auto-height HA wrappers), independently scrolling controls, preserved control scroll position,
  and a Show/Hide controls button on desktop and mobile.
- Phone-friendly tool picker, larger touch targets, two-finger pinch/pan in any tool,
  touch 45° wall lock and explicit finish/remove-point/cancel drawing controls.
- Memory-only navigation draft recovery and portable map/background bundle import/export.
- Wall-aware sequential probability-grid tracking, passable-door navigation, short trails,
  adaptive RSSI filtering, robust multipath scoring and explicit jump-reacquisition states.
- Radio wall-loss/residual diagnostics per scanner; uncertainty is not reduced just to hide jitter.
- Guided known-point calibration with whole-point holdouts; separate floor-loss fitting.
- Multiple floors, explicit floor assignment, guarded automatic floor selection.
- Optional bounded off-map inference, with actual negative/>100% X/Y estimates when enabled.
- Live RSSI matrix, scanner freshness overlay, residual diagnostics, source recovery/Repairs.
- Four enabled-by-default output sensors per selected target: position/status, area, quality and uncertainty. Position includes **x_percent/y_percent** alongside metre-based x/y attributes.
- Authenticated private image and location APIs; admin-only edits. Viewer sharing is opt-in.

**No external server, App/add-on, MQTT broker, cloud account, CDN, npm build or extra card download.**
Requires Home Assistant **2026.11+**, Bermuda **0.8.7–0.8.x** (initial supported contract),
and existing HA Bluetooth scanners/proxies. This does not replace scanner firmware.
Bermuda's internal API is not public/stable; unsupported source versions fail closed.

## Development installation

The repository uses normal Marketplace/HACS **repository-archive installation** from `main`.
It does not require a GitHub release ZIP. The repository is structured for **custom integration** distribution.
It is not yet an accepted default-catalog listing and has no published product release.

1. In Marketplace/HACS add `https://github.com/abangtor/bermuda-map` as an **Integration**
   custom repository and select the development branch when available. Alternatively copy
   `custom_components/bermuda_map` into your HA `custom_components` directory.
2. Restart HA to discover the new integration.
3. **Settings → Devices & services → Add integration → Bermuda Map**; select Bermuda.
4. Open **Bermuda Map** in the sidebar.

Installation/restart is an operator action. The corrected branch has now been installed and
its backend verified in actual HA; this is not yet full browser/positioning acceptance.
A release ZIP is prepared by CI, but no GitHub product release/tag is published yet.

### If an earlier download failed with HTTP 404

The initial metadata incorrectly enabled release-ZIP mode, which made Marketplace request
`releases/download/main/bermuda_map.zip`. That asset does not exist. The metadata now uses
normal repository downloads. Refresh this repository's information in Marketplace/HACS,
then retry downloading `main`. There is no need to remove Bermuda or change any beacon sensors.
Marketplace warning acceptance is per account; this assistant's connection may need its own
explicit acceptance even if you previously accepted the warning in your browser.


## First map

1. Set floor dimensions and optionally link the floor to a HA floor.
2. Upload a background. Use **Scale image** and click two recognizable points, then enter
   their true separation in metres. Scaling changes the image transform, not scanner coordinates.
3. Select discovered scanners and click their physical positions. Use **Select / move** to
   drag them or enter coordinates/installation height. Place at least three well-spaced scanners.
4. Draw walls with a live cursor-following segment; hold **Ctrl** to constrain it to horizontal, vertical or 45° (relative to the last point). **Double-click the endpoint**, press **Enter**, or use **Finish shape**. Select a wall to set material/effective loss and
   place doors/windows with the dedicated tools. Tap an opening with Select / move to edit
   width in metres, position, signal loss and movement passability.
5. Draw rooms/walkable/excluded polygons (double-click or Enter to finish), and optionally link rooms to HA areas.
6. Check the beacons to track and assign their known floors. **Save changes**.
7. Inspect live positions and uncertainty. One/two receivers do not produce a fake precise dot.

Material presets are starting guesses, not measured physical constants. Phone orientation,
pockets, bodies and multipath affect accuracy. Do not expect sub-metre tracking.

## Stable wall-aware tracking (dev.9)

Walls affect two independent parts of inference:

- **Radio:** each scanner's expected RSSI includes the effective loss of every crossed wall.
  Openings replace the corresponding wall loss. Material presets are initial guesses; calibrate
  them in your home. Thickness remains metadata, not an invented RF material simulation.
- **Movement:** solid walls and excluded regions block the navigation graph, including diagonal
  corner shortcuts and wall endpoints. Draw **passable door openings** where you actually walk.
  Radio can pass through a wall even when a person cannot.

The tracker now retains a probability grid over time rather than picking an independent radio
winner each cycle. It diffuses hypotheses along legal paths, combines new evidence, limits
movement by elapsed time/speed (with grid-resolution allowance), and refines only within clear
space. Short RSSI histories, receiver-jitter estimates, age weighting and heavy-tailed residuals
reduce spikes. A small regularized common-power offset tolerates some beacon/body shielding;
it is not a substitute for calibration. Old/repeated samples do not count as new jump evidence.

An unreachable new location must persist across **3 fresh multi-scanner updates** and at least
2 seconds by default. While evidence conflicts strongly, outputs show **reacquiring**, without
X/Y or area, instead of confidently jumping through a wall. Recovery can relocate a bad initial
estimate; it resets the trail instead of drawing a teleport line. A long observation gap also
resets continuity. Therefore map constraints are not a promise that a beacon can never reappear
in another room. Uncertainty retains a conservative radio-only bound; a stable dot can still be wrong.

In **Solver & privacy** or integration options:

- **Tracking stability (s)** / `tracking_memory`: default 3, range 0.5–10. Higher smooths more
  but responds later to real motion; start with the default.
- **Jump confirmation updates** / `reacquire_updates`: default 3, integer range 2–8.
- **Max speed** remains the motion limit in m/s; resolution controls the navigation grid.

Live diagnostics show movement state, wall count, maximum crossed-wall loss, and per-scanner
wall loss/model residual. If wall count is zero, check that walls were saved on the beacon's
assigned floor; if room transitions keep reacquiring, check missing doors and scanner positions.
No extra sensors, servers or dependencies. Synthetic movement checks pass; real-world improvement
and tuning in your installation remain unverified. Bluetooth RSSI still is not GPS.

## Calibration

Save first. Choose a beacon on a known floor and press **Start**. In **Calibration point**
mode, mark a known spot, move there with the beacon, then press **Start recording (12s)**.
The marked spot displays a shrinking countdown ring. Hold still until **Point recorded / You can
move now** appears; reaching zero alone is not confirmation. Repeat at least five different
positions. If insufficient readings arrive, retry the spot instead of moving on. Each point needs at least two new readings from three independent scanner locations/groups.
Press **Fit**: the constrained fit fixes one receiver as reference and holds out entire points.
**Apply** is permitted only when held-out RSSI error improves without worsening held-out
median static position error by more than half a grid cell (the displayed quantization tolerance).
The static check uses every held-out point on the known floor, without live tracking's ambiguity
withholding or movement priors. Existing reference-scanner corrections are preserved. The panel
shows before/after errors and the reason if rejected; Apply is disabled until validation passes.
Five points is the minimum; 8–12 well-separated spots across rooms and both sides of walls are
more useful. Keep beacon orientation/height consistent. Calibration never silently applies itself.

After ordinary calibration, start a fresh session with cross-floor receiver coverage and
use **Fit floor loss**. Automatic floors only become available with a calibrated floor model;
they return unknown unless multiple floors have enough comparative receiver coverage.

**Revert calibration** restores the previous map during the current integration session.
The calibration buffer/undo snapshot is not persisted across integration reloads. Export the
configuration before larger changes. Fitting reports errors, not a promise of real-world accuracy.

## Sidebar and editor visibility

In **Settings → Devices & services → Bermuda Map → Configure**, use:

- **Show Bermuda Map in the Home Assistant sidebar (including admins)**: hide/show the HA
  navigation entry for administrators and other authorized users alike. The `/bermuda-map`
  route and bundled dashboard card remain available; this is visibility, not access control.
- With **Allow viewers** off, only administrators see the HA sidebar entry. Enable it to
  show the entry to regular signed-in users too. Changing either option updates registration.
- **Show map controls sidebar by default**: choose whether the map's controls start expanded.

All sidebar sections start **collapsed** on first use. Opening or closing them is
remembered in this browser, including nested beacon settings and selected-object inspectors.
The browser also remembers **Snap .25 m**, **Lock 45°**, and **Hide controls / Show controls**.
These preferences are separate for each HA user and integration and override the default
controls visibility locally. Clearing this site's browser data resets them. No map,
location readings or unsaved drafts are persisted in browser storage. If storage is
unavailable, editing still works but preferences cannot survive reloads.
Hidden controls do not disable admin editing permissions. Sidebar scrolling is contained: the
map, header and tools remain in place. Open sections and scroll position survive form edits.
The standalone editor measures its available viewport height instead of relying on a parent's
`height: 100%`. This avoids page growth in HA's auto-height/padded wrapper and adapts to header,
window and mobile visual-viewport changes. Only the editor is bounded; dashboard cards keep
normal sizing and the integration does not globally lock HA/body scrolling.
Changes saved through the integration options apply immediately on the running backend.

## X/Y percentage position attributes

Each tracked target's **Position** sensor includes `x_percent` and `y_percent` attributes, in percent:

- `X = x / floor_width × 100`, positive to the right.
- `Y = y / floor_height × 100`, positive downward.
- `(0%, 0%)` is the map's top-left; `(100%, 100%)` is its bottom-right.
- Conversion is deliberately **unclamped**: `(-100%, -100%)` represents one full map width/height
  above-left; `(200%, 200%)` is one full width/height beyond the bottom-right.
- The coordinate frame is the complete floor map, not the uploaded image's opacity/scale,
  the pan/zoom viewport or any individual room. Automatic-floor targets use the inferred floor.
- Missing, stale or unknown-floor positions are unavailable, not an invented `0%`.

The **Position** sensor provides numeric `x_percent` and `y_percent` attributes alongside
`x` and `y` (metres). No separate percentage sensors are created. Existing percentage
entities are removed from the entity registry on upgrade/reload, including disabled ones.
Update dashboards/automations that referenced them to read the Position attributes, e.g.
`state_attr('sensor.your_beacon_position', 'x_percent')`. Recorder history is not purged.
The four outputs are enabled by default when you select a device in **Tracked beacons** and save.
By default the positioning engine remains floor-constrained. For off-map inference, configure
**Outside-map search margin (%)** (experimental) in integration options or Solver & privacy:

- `0` (default) preserves existing indoor-only search.
- `100` expands search to `[-100%, 200%]` on both axes, without changing the map origin/scale.
- Smaller percentages create a smaller outside margin. The expanded grid is still capped at
  20,000 cells per floor; increase the resolution value (coarser cells) if validation requires it.
- Indoor walkable polygons constrain the indoor region; enabling the margin permits searching
  outside the map frame. Explicit excluded regions remain excluded, including off-map ones.
- Fit view includes the search margin and displays a dashed search boundary. Results carry
  `outside_map` metadata. Out-of-map search still needs fresh signals and adequate scanner geometry.

Off-map inference uses the same calibrated RSSI model, not GPS or a guaranteed outdoor tracker.
It is opt-in because larger search spaces can increase ambiguity, compute work and calibration bias.

## Dashboard card

The integration loads the bundled card module automatically. Add a manual card:

```yaml
type: custom:bermuda-map-card
title: Bluetooth locations
floor_id: ground
```

`floor_id` is the map's floor ID, not necessarily HA's floor ID. Omit it to use the first floor.
A browser reload may be needed after first installation or an upgrade.

## Privacy and entities

Map/location/image reads default to administrators only. **Allow viewers** explicitly shares
them with active signed-in users. All edits/uploads/imports/calibration remain administrator-only.
Raw readings are delivered through authenticated live messages, not Recorder attributes.
Result age is rechecked at delivery time, including solver/queue delays; expired results lose
their coordinates, area and trail instead of looking fresh.
Selecting a beacon in **Tracked beacons** and saving creates four **enabled-by-default**
output sensors. On upgrade/reselection, existing sensors disabled by the integration's old
opt-in default are enabled automatically; entities explicitly disabled by a user remain disabled.
Unselected devices do not get new sensors. Deselecting a beacon stops its tracking; existing
sensor entities remain registered but become unavailable. The map still works with sensors
manually disabled. HA entity permissions, Recorder and exposure settings apply independently
of the map's viewer policy; review these for location privacy.

Unsaved drafts survive sidebar navigation in memory on the same authenticated connection.
Drafts are scoped to the user and integration entry, never written to localStorage/sessionStorage,
and cleared on logout/user change, access revocation or successful save. A changed server revision
requires explicit draft recovery; ordinary browser reload still needs saving or exporting first.
Saving does not overwrite edits made while its request was pending; undo retains the current
server revision so a subsequent save does not create a false conflict.

Map files use HA-managed private Store; private images live in `<HA config>/bermuda_map_assets`,
not `/local` or the integration directory. No cloud telemetry. Default diagnostics contain counts,
not identifiers, household names, floor plans or positions.

Removing the integration deliberately does **not** purge saved maps/images. Export before removal;
re-adding creates a new config-entry store. **Export configuration** produces lightweight JSON with image references only.
**Export with backgrounds** creates a portable JSON bundle with up to 20 MiB of private images
(30 MiB file limit). Import validates geometry before uploading images, assigns new local asset
IDs and asks for confirmation before replacing the map. Treat bundles as private household data. Orphan images are not
removed automatically; the authenticated admin asset-delete endpoint refuses in-use assets.

## Nearby wall switches, doors and windows

**Scanner groups:** in Scanners, tick switches that occupy one physical receiver location
and choose **Group selected**, then name the group. Groups share one evidence budget in
positioning and calibration; each switch keeps its real coordinates and calibration offset.
Use **Ungroup selected** or a selected scanner's group dropdown to change membership.
Do not group different rooms or switches on opposite sides of a wall. Three independent,
well-spread receiver locations are still needed for a useful 2D estimate; more nearby switches
are not extra geometric references. Grouping is manual and does not itself calibrate RSSI offsets.

**Doors/windows:** draw walls first, choose **Door** or **Window** in the toolbar/mobile
picker (also available in Doors & windows), then tap their actual location on a wall.
A preview follows the pointer and snaps to the nearest wall segment. Width is set in metres;
placement refuses overlapping openings. With **Select / move**, tap an opening to edit its
width, centre along its segment, effective signal loss and **Allow movement through**.
Drag to reposition it along its wall polyline. Delete/undo and normal Save work as with walls.

An opening's dB loss **replaces** the wall loss for rays crossing it. Doors start at 0 dB
and allow movement; windows start at 2 dB and block movement. Adjust these effective
estimates for your materials/door state; windows and closed doors are not assumed radio-proof.
This does not automatically bind to HA door/window contact sensors. Save the map before
calibration, and capture points in several rooms/on both sides of important walls.

## Development / release

```sh
python3 scripts/check.py        # focused stdlib tests + Python/JSON + node --check
python3 scripts/package.py      # dist/bermuda_map.zip; no publication/deployment
```

Use Node 22+ for ES-module syntax checks. CI uses Python 3.14, matching the HA baseline;
the pure checks also run on Python 3.13. No Home Assistant install is needed for pure checks.
Actual HA lifecycle/auth/rendering checks still require the short authorized smoke session.
One optional synthetic browser smoke is in `scripts/browser_smoke.cjs`; it uses an externally
available development-only `playwright-core` and Chromium, neither is a runtime/user dependency.
It intercepts requests in-process and does not start a server or connect to a real HA instance.

- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture / actual API](docs/ARCHITECTURE.md)
- [Lean validation and release](docs/VALIDATION_RELEASE.md)
- [Progress and limitations](docs/STATUS.md)
- [Ordered implementation issues](https://github.com/abangtor/bermuda-map/issues)

MIT. Independent companion project; not an official Bermuda or Home Assistant product.
No Bermuda implementation code is vendored here.

## On a phone

- Choose the floor at the top; the sliders icon shows/hides map controls. Gold Save means
  unsaved changes. Controls scroll separately from the map.
- Use one finger to pan in **Pan** mode, or to move items in **Select / move**. Use two
  fingers to pan and pinch-zoom in **any** tool without placing points. **Fit** resets the view.
- Pick a drawing tool from the dropdown and tap to add points. **Finish shape** completes
  it; swipe the action strip to reach **Remove last point**, **Cancel drawing**, Undo/Redo
  and grid snap. For straight/diagonal walls enable **Lock 45°** instead of holding Ctrl.
- Rotate to landscape for side-by-side controls, or hide controls for the largest map.
- Save before leaving/reloading. Mobile gestures are browser-emulated tested; behaviour on
  your physical phone / HA Companion App still needs confirmation.
