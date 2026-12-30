# Curren Public Platform Status

Last reviewed: 2026-12-30 (public replica and verified HTTPS and technical entitlement deployment)

Current release line: **v0.4.0 (alpha)**.

This file is the concise source of truth for what this public repository does and does not currently provide.

## Canonical repository role

`sangtrx/curren` is the canonical **public developer/platform surface** for Curren. It owns the
read-only public API contract, Python client, CLI, MCP server, sanitized publication read model,
proof/track-record projections, and public integrations/plugins.

It is **not** the Curren public landing page. The canonical landing/marketing frontend for
`https://curren.tech/` is `sangtrx/curren-landing-page`.

It is also not the private signal generator (`private signal runtime`), quantitative research authority
(`private research system`), or private access/payment authority (`private access system`).

## Implemented

### Public platform

- FastAPI read-only API.
- SQLite/WAL read model isolated from the private trading runtime.
- Public, Premium, and Agent read entitlements.
- Strict private-to-public `PublicationBatch` schema (`extra=forbid`).
- Server-enforced delayed public visibility for active signals.
- Per-signal source ownership and monotonic `generated_at` replay watermark.
- Maximum future publisher clock-skew guard.
- Immutable initial signal-plan record/hash.
- Append-only lifecycle events with conflict detection.
- Immutable terminal outcome plus frozen terminal result projection.
- Proof-backed `/v1/results` and track record.
- Bounded process-local rate limits for public, authenticated, and ingestion traffic.
- Trusted reverse-proxy chain handling for client-IP rate-limit identity.
- Minimal health endpoint with no hidden signal-count side channel.

### Landing read replica

- Supabase project `curren-public` is provisioned as a landing-only sanitized replica, not a private-runtime datastore.
- Production migrations `20260905111608 create_curren_public_read_model` and `20260907202242 harden_curren_public_read_model_v2` define the bounded read model and hardened anonymous boundary.
- `public_live_signals` exposes delayed, freshness-bounded active status/R context without active entry, stop, targets, lifecycle, or private source identifiers.
- `public_recent_results` exposes terminal closed outcomes independently of active-feed freshness.
- `public_feed_status` distinguishes `idle`, `fresh`, and `stale` replica state.
- Anonymous writes are revoked; base tables use RLS; the public views use `security_invoker`.
- `supabase/functions/curren-api/index.ts` is the source authority for the Supabase publication bridge. The 2026-09-30 read-only operator checkpoint records deployed v3 with blob `b5f02d7489c72a097462649c8f81fa9ab5833443`: publisher Bearer authorization, minimum public delay, source ownership, strict batch validation, and monotonic replay watermark.
- The four production migration versions are now represented by their matching source filenames. The two historical baseline statements were recovered from the deployed migration history; the parity SQL retains the public-safe comment already in source, and the withdrawal SQL is unchanged. The parity migration preserves atomic ingest and immutable outcomes; the withdrawal migration restricts anonymous reads of three withdrawn alerts without deleting stored outcomes. No production schema or history changes are part of this reconciliation. Verify the migration list and a fresh-environment replay before any further authorized deployment; never reapply these four versions to the existing replica.
- The 2026-12-29 read-only production check confirmed the Edge Function is ACTIVE at v3, the restrictive and permissive anonymous SELECT policies coexist, and the public feed status is `fresh` with 15 visible active rows at 16:14 UTC. This is a dated observation, not a guarantee of future freshness.
- Offline public rebaseline tooling is documented in [`PUBLIC_REBASELINE.md`](PUBLIC_REBASELINE.md). It requires the exact reviewed private apply manifest and receipt at runtime. No production correction or publication is implied by this source tooling; real affected IDs remain unavailable until private apply.
- See `docs/SUPABASE_READ_MODEL.md` for the exact landing-replica contract and activation procedure.

### Clients/integrations

- Async Python API client.
- Terminal CLI.
- Read-only MCP v2 server with six tools.
- Omarchy Quattro bar widget/panel using anonymous delayed/public proof only.
- Private publication client (`curren-publish`).
- Dockerfile and Docker Compose deployment shape.

### Security boundaries

- No public trade execution endpoints/tools.
- No private production database credential in public clients.
- No raw signal-source messages or source identifiers in the publication contract.
- No strategy/research/model internals in this repository.
- No Premium/ingestion/exchange key in Omarchy QML.
- MCP Streamable HTTP is loopback-only until a separately authenticated remote MCP resource-server/gateway exists.
- GitHub Actions are intentionally not configured; verification is local/host-side.

## Verified deployment and remaining gates

On 2026-12-30 the separate canonical API at [api.curren.tech](https://api.curren.tech/healthz)
was verified from outside its host over trusted HTTPS. The independent sanitized projector
was running continuously, persistent SQLite/WAL storage and local/age-encrypted offsite
backups were established, and dedicated certificate renewal passed a real staging dry-run.
The HTTPS edge is read-only: internal ingestion is not publicly routed, write methods and
unprovisioned credentials are refused. A bounded six-connection acceptance test returned
six HTTP 200 responses; public active/pending fields remained redacted. This is dated
evidence, not continuous uptime or high-load throughput proof. The landing replica remains
separate. The private signal engine remains source authority.

The production hash-only grant projection and authenticated ingress were subsequently
verified with both synthetic Premium and Agent grants: authorized reads returned 200,
revoked keys returned 401, and both grants were revoked. The public read boundary,
local backup, encrypted offsite copy and certificate renewal were rechecked. No active
customer grants or paid API product exist as of that acceptance.

Pending:

- Commercial product approval, secure customer key delivery and actual buyer lifecycle;
  community purchases do not automatically grant API access.
- Independent-IP and sustained load acceptance beyond the current conservative ingress quotas.
- A full offsite decryption/recovery drill; remote encrypted asset integrity was verified.

## Private runtime mapping required

Current private producer lifecycle states include:

```text
pending
active
closed_win
closed_loss
closed_be
closed_partial_win
expired
manual_close
```

The public projector maps them to:

```text
pending -> pending
active -> active
closed_win -> closed
closed_loss -> closed
closed_be -> closed
closed_partial_win -> closed
manual_close -> closed
expired -> expired
```

Target state exposed publicly is intentionally only:

```text
pending | hit
```

A hit target must include its actual `hit_at` timestamp.

## Current public contract

Read endpoints:

```text
GET /healthz
GET /v1/public/summary
GET /v1/signals
GET /v1/signals/{signal_id}
GET /v1/signals/{signal_id}/lifecycle
GET /v1/results
GET /v1/track-record
GET /v1/signals/{signal_id}/verification
```

Private publication endpoint:

```text
POST /internal/v1/publications
```

MCP tools:

```text
curren_list_active_signals
curren_get_signal
curren_get_signal_lifecycle
curren_get_recent_results
curren_get_track_record
curren_verify_signal
```

## Validation

There is intentionally no GitHub Actions workflow. Before release/deployment run:

```bash
python -m pip install -e '.[dev,mcp]'
python -m compileall -q src
pytest -q
ruff check .
python -m build
docker build -t curren-api:local .
```

For Omarchy changes also run on Omarchy 4/Quattro:

```bash
omarchy plugin validate .
```

For Supabase bridge or migration changes also run the Docker-backed parity check against the FastAPI reference:

```bash
CURREN_SUPABASE_BRIDGE_PARITY=1 pytest -q tests/test_supabase_bridge_parity.py
```

For the Supabase landing replica, additionally verify the current migration list, RLS/grants, `security_invoker` views, Security Advisor, deployed Edge Function source/version, and a bounded publisher cycle before calling the feed active.

## Release readiness

The public repo is suitable for continued OSS/client development, but **do not market the canonical API as deployed without its own deployment evidence; disclose live, stale, or idle landing replica state using current runtime evidence**.


### Dated customer eligibility correction (31 December 2026 ICT)

The Core and landing replica were corrected to exclude 117 previously visible
but never-distributed historical records (6 active and 111 terminal at audit).
All raw publication/outcome rows were retained; all eligible results, including
losses, remain visible. The exact accepted Core release and Supabase restrictive
RLS returned eight active signals. This does not assert that Discord's optional
Board or split routing is activated. The private publisher owns prospective
admission; source-side deployment remains a separate verification gate.
