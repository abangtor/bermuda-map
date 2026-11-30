# Implementation instructions

Read docs/IMPLEMENTATION_PLAN.md and docs/ARCHITECTURE.md before coding.

- Build ONE self-contained Marketplace integration in custom_components/bermuda_map.
- No external runtime/server/add-on, broker, cloud, CDN or separately installed frontend.
- Reuse Bermuda entry.runtime_data.coordinator; never require the diagnostic entity matrix.
- Keep Bermuda-specific assumptions in bermuda_adapter.py. Never mutate its objects or call its private update methods.
- Keep radio inference separate from HA APIs and UI rendering. One runtime, one shared renderer.
- Fast track: ship the complete vertical slice first, then complete the explicitly committed v0.1 feature set.
- Do not spawn/delegate agents unless the user explicitly authorizes it.
- Minimal tests: run scripts/check.py, targeted synthetic estimator checks once implemented,
  and the one short HA smoke check in docs/VALIDATION_RELEASE.md. No coverage target,
  giant browser matrix, benchmark framework, or prolonged tuning campaign.
- No real beacon identifiers, family/device names, floor plans, HA URLs, tokens or captured adverts in git/fixtures.
- Use immutable observation snapshots; deduplicate per logical target/scanner and expire stale data.
- Unsupported Bermuda versions must produce an actionable error, never guessed positions.
- Authenticate all location/image endpoints; admin-check all writes. Sanitize imports and exports.
- User data belongs in HA-managed Store/media under HA config, never inside integration code directories.
- Commit and push completed requested changes. Never deploy or create production tags unless separately authorized.
- Do not call scaffold files/features complete. Keep docs/STATUS.md and README status truthful.

- Pointer-only SVG redraws must also refresh dependent toolbar controls (e.g. enable Finish shape after adding draft points); retain the synthetic browser smoke regression.
- Support HA on HTTP LAN URLs: browser-only secure-context APIs such as crypto.randomUUID need an insecure-context-compatible fallback.
- Position freshness must be rechecked at delivery time, including solver queue/execution delays; never stamp worker completion as a fresh radio observation.
- Keep server revision separate from undo history and preserve edits made while Save is pending. Draft recovery must remain memory-only and user/config-entry scoped.
- Never enable HACS release-ZIP mode for branch-only development without actual published matching release assets. Verify the real download path, not just ZIP creation/Hassfest.
- SVG child replacement can suppress native double-click events: retain pointer-pair completion and duplicate-endpoint protection, with the browser smoke regression.
- Keep map SVG styles scoped separately from action-icon SVGs. Preserve details/open state and independent sidebar scroll when controls redraw.
- X/Y percent outputs use the full floor frame without clamping; outside-map inference is opt-in and must retain grid/exclusion limits and honest uncertainty.
- Never mask standalone panel scroll regressions by forcing a `100vh` host in the browser fixture. Test auto-height/padded wrappers and header changes; do not change HA/body overflow globally.
