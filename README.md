# Bermuda Map

**Wall-aware indoor Bluetooth positioning and a floor-plan editor, entirely inside Home Assistant.**

> **Status: implementation plan + working integration foundation. Not a finished positioning product.**
> This repository currently contains UI setup, direct Bermuda coordinator subscription,
> normalized observations, privacy-safe diagnostic counts, and a small contract test suite.
> The map editor, solver, calibration wizard, output entities, and live subscriptions are **planned**, not shipped.
> No usable-product release has been published. Do not install expecting a map yet.

## Target experience

One Marketplace/HACS **integration** installation bundles both backend and frontend:

- Upload a background image; set scale using two points and a real distance.
- Draw rooms, walls, openings and walkable regions; link rooms to HA areas.
- Drag discovered Bluetooth scanners onto the map and set their heights.
- Select Bermuda beacons without enabling a beacon/scanner sensor matrix.
- See live positions, uncertainty, signal quality, observation age, and short trails.
- Calibrate at known points, including both sides of important walls.
- Publish just a few useful HA entities per target; detailed data stays out of Recorder.
- Export/import versioned map configuration; mobile-friendly editing; local-only operation.

**No external server, App/add-on, MQTT broker, CDN, cloud account, or separate card download.**
Existing Home Assistant, Bermuda, and Bluetooth scanners are prerequisites.
The integration consumes Bermuda data; it does not replace the scanner firmware.

## Implementation documents

- [Fast-track implementation plan](docs/IMPLEMENTATION_PLAN.md) — scope, order, acceptance gates and deliberate cuts.
- [Architecture and contracts](docs/ARCHITECTURE.md) — lifecycle, data model, WebSocket API, estimator and permissions.
- [Lean validation and release](docs/VALIDATION_RELEASE.md) — minimal checks and Marketplace distribution.
- [Progress checklist](docs/STATUS.md).

## Development foundation

```sh
python3 scripts/check.py
```

Uses the Python standard library for local checks; Home Assistant itself is required
for actual integration execution. No local HA installation or frontend toolchain is
needed just to work on the repository. The checks do not prove HA runtime compatibility.

The development build can be added through **Settings → Devices & services → Add integration → Bermuda Map**
after its files and Bermuda are installed. It currently subscribes to Bermuda and offers diagnostic counts only.
It does **not** display positions or a map. No production deployment is part of repository preparation.

## Distribution target

This repository is structured for Marketplace/HACS custom-repository installation.
That is different from acceptance into a default catalog; catalog review is a later release task.
A custom integration runs inside HA and is not an App/add-on.

Minimum declared HA baseline: **2026.11.0**. Initial Bermuda adapter target: **v0.8.7**.
Only that Bermuda minor line is enabled in the foundation; future versions require a contract check.
Compatibility remains unverified in a running HA instance until the release smoke check.

MIT licensed. Independent companion project; not an official Bermuda or Home Assistant product.
Bermuda remains maintained by its own authors; no Bermuda implementation code is vendored here.
