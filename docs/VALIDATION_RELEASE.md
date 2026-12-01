# Lean validation and release

## Minimum, not zero, testing

No coverage goal, test farm, broad compatibility matrix, or long real-world RF campaign.
Keep the following release-critical checks:

1. **Fast static/contract check:** `python3 scripts/check.py` (stdlib only). Compile Python,
   parse JSON, inspect manifest/translation consistency, and run small synthetic adapter/geometry/solver/calibration tests.
   Run `node --check` for every shipped ES module.
2. **Small deterministic solver check (W3):** open-space known point, wall penalty changes
   ranking, stale observations ignored, rotating addresses deduplicated, one/two-scanner results
   remain uncertain, grid/performance cap honored. No accuracy threshold on real RF data.
3. **One short authorized HA smoke session (W6):** fresh install/configure, upload/scale/place
   scanner, draw wall/door, receive beacon and entities with distance sensors disabled,
   capture calibration and cancel/apply, save/reload, Bermuda reload, own unload/reload,
   non-admin denial on writes and disallowed reads, mobile pointer edit, bundled card render.
   Check logs once. Do not change the owner's installed integrations without authorization.
4. **Packaging gate:** current Home Assistant Hassfest + Marketplace/HACS validation;
   inspect final ZIP contains frontend and branding. No production release if these fail.

Pure checks do not import HA and do not prove config-flow, manifest dependency ordering,
frontend, or runtime lifecycle compatibility. Mark these unverified until the smoke pass.

## Release process

- Target `0.1.0` after W1–W6 acceptance, not a misleading production release of unverified runtime code.
- Verify current distribution requirements before release; terminology/catalog policies may change.
- One domain directory only; manifest codeowner, version, docs/issues, config flow, calculated IoT class.
- `hacs.json` at repo root; development/default-branch installs use the repository archive.
  Keep `zip_release` and `filename` unset while no release assets exist. Enabling release-ZIP
  mode requires a separately authorized published release with matching downloadable assets.
- Release asset `bermuda_map.zip` contains the **contents** of custom_components/bermuda_map.
- Bundle panel and card assets, translations, local brand icon. No npm/build/server required by users.
- Git tag and manifest version must match; package script rejects mismatch when passed a version.
- Custom-repository support first. Default-catalog acceptance is external review, NOT guaranteed
  by creating this repository or passing local checks. Do not claim catalog listing before approved.
- Publish installation/upgrade/removal instructions and known accuracy/privacy limitations.
- Prepare a release candidate ZIP; create a GitHub release only when separately authorized.
- No update code/config on the owner's live HA as part of repository preparation.

## Development evidence

Thirty synthetic tests and one synthetic Chromium smoke pass. The browser check exercises
panel/card rendering, pointer-driven wall drawing, save race/undo, navigation recovery, polygon editing, portable images and mobile viewport using a
fake HA facade; it does NOT establish real HA authentication, lifecycle or browser delivery.
Marketplace/HACS and Hassfest validators passed; see STATUS.md for linked runs.

## Source references consulted during preparation

- https://github.com/agittins/bermuda/tree/v0.8.7/custom_components/bermuda
- https://developers.home-assistant.io/docs/creating_integration_manifest/
- https://www.hacs.xyz/docs/publish/integration/
- https://www.hacs.xyz/docs/publish/start/

Bermuda runtime access is private/implementation-level. The normalized contract and minor-version
gate limit coupling; they cannot guarantee future compatibility.

## Installation regression: unpublished release asset

Observed in the owner's HA Marketplace log: HTTP 404 for
`https://github.com/abangtor/bermuda-map/releases/download/main/bermuda_map.zip`.
No `bermuda_map` config entry was created and Marketplace marked the repository uninstalled.
Cause: `hacs.json` selected `zip_release: true` despite there being no published GitHub releases.
Fix: normal repository-archive mode (omit `zip_release` and `filename`), refresh metadata, retry
installation. The fast check now rejects accidental release-only routing for this development branch.
Package ZIP builds and metadata validators alone did not exercise this actual download path.

## Actual HA installation follow-up

After the packaging fix, the repository was installed and its config entry verified loaded.
Authenticated bootstrap, source health, count-only diagnostics and sidebar/module registration
work in actual HA. No current Bermuda Map runtime error was found in the inspected system log.
The map remains unconfigured: no fabricated coordinates, temporary tracking targets, device
toggles or HA restart were introduced for these checks. Physical-map/browser/accuracy acceptance
remains open. This is partial live acceptance, not a blanket production-readiness claim.

## dev.3 targeted acceptance

Focused checks cover panel visibility arguments (including admins), percent origin/extents,
unclamped negative/>100 values and stale/unknown rejection. The single synthetic Chromium
smoke covers double-click and Enter finishing, duplicate endpoints, action icons, independent
sidebar scrolling, preserved scroll through form redraws and mobile controls collapse.
This is not a claim that dev.3 was deployed or that an actual HA viewer has rendered this update.

## dev.4 regressions

The prior browser smoke masked the reported scrolling bug by forcing the panel to `100vh`.
Its harness now starts with an auto-height HA-like wrapper, a header and padding. It reproduced
page overflow before the fix and passes after viewport binding. It also checks changing header
height, a smaller explicitly bounded parent, mobile viewport resizing, reattachment and normal
card sizing. This remains a synthetic frontend check, not delivery proof in the owner's browser.
Two small solver checks cover opt-in negative-coordinate reconstruction and expanded-grid caps /
excluded-region handling. The default zero-margin indoor behaviour is preserved.

## dev.11 mobile regression

The single synthetic Chromium smoke now also opens a 390px touch-enabled mobile context.
Real CDP touch events exercise wall taps/45° lock/Finish/point removal, two-finger pan and
pinch while drawing (no geometry mutations), touch cancellation and one-finger pan.
It checks accessible icon-header actions, >=44px button height, independent scrolling,
portrait/landscape layout and no document overflow. Existing desktop/card/calibration
regressions still run. This is not physical-phone, Safari or HA Companion App delivery proof.


## dev.12 group/opening regression

Six pure checks cover duplicate-invariant RF evidence/uncertainty and calibration validation,
group geometry/freshness, persisted membership/cross-floor rejection, typed windows versus
legacy doors, and overlap rejection. The single synthetic browser smoke exercises grouping
through checkboxes/dialog, door/window placement on a polyline, width/loss editing, dragging,
delete/undo/save, plus actual browser-emulated touch placement and selection. It retains the
existing mobile/scroll/calibration checks. No HA deployment or physical RF acceptance performed.

## dev.13 architectural symbol regression

The single Chromium smoke checks swing/leaf geometry, double glazing/frame, actual
wall gaps, vertical/diagonal orientation, legacy opening fallback, matching previews,
selection/drag/resize/undo, and touch placement. Shared renderer covers panel and card.
No external assets, schema migration, RF or access-control changes. Actual HA and
physical-phone rendering are not verified by the synthetic smoke.

## dev.14 toolbar regression

The existing single Chromium smoke checks toolbar containment, contextual actions and
live point state, scoped Save/Undo/Redo, focus retention, native form undo and viewer
shortcut guards, plus existing touch drawing, layout and independent-scroll checks.
No RF/data schema or access-control changes. Real HA and physical phones are unverified.

## dev.15 door direction regression

One focused backend test checks strict orientation booleans, legacy defaults and map
round-trip retention for all four orientations, with identical radio/movement crossings.
The existing Chromium smoke checks both flip controls, SVG transforms for all combinations,
undo/redo, save persistence and touch interaction. Physical-phone/live HA testing remains
unverified; no automatic deployment.

## dev.16 sidebar regression

The existing single Chromium smoke exercises a synthetic 35-scanner list with long
names, accessible bare checkboxes, search by name/group, no-result state, hidden selection
counts, action enablement, clearing and grouping. It checks search focus, the first-position
selected inspector, desktop/mobile width containment and touch-sized checkbox targets.
Existing save/undo/door/mobile/scroll regressions remain. No RF/schema/access changes;
actual HA and physical-phone behaviour remains unverified.
