# Papermerge tester environment

Baseline: `3.5.3` — `13994c3c174bf5b634080c157a6c305c60aa84cb` (latest stable
GitHub Release, published 2025-08-18; the only newer tags are the `3.6.0a1..a16`
prerelease line, and `master` is unreleased 3.6 development).

Fork: <https://github.com/sma-rl-dev/papermerge>, branch
`tester-env-baseline` = upstream 3.5.3 plus one tooling-only commit (the
files listed under "Tooling files" below; no upstream file modified). In the
corpus this fork is the submodule at `apps/papermerge`, and `app_cli` is
submodule-relative (`tester-env`, never `deployment/...` or `apps/...`).

## Quick Start

```bash
./tester-env deploy       # Build editable-source image, start db+app, wait for Ready
./tester-env seed         # Create the deterministic Harbor Lane office data
./tester-env verify       # Assert login SPA shell + JWT login + authenticated API
./tester-env verify-seed  # Assert exact seeded folders/tags/types/documents/users
./tester-env reset        # Clean slate (compose down -v; image kept)
./tester-env stop         # Stop containers, keep data
./tester-env logs         # Tail service logs
./tester-env status       # Service state + URL
```

`./tester-env --help` lists options (`--port`, `--run-id`) and commands.

## Stack

- Two Compose services, host port `8092` → app container port 80.
- `app`: built from the editable checkout `docker/standard/Dockerfile`
  (node:20.19 `frontend_build` with `yarn workspace ui build`, then
  python:3.13-alpine core with `poetry install -E pg`, supervisord running
  FastAPI core on 8000 + auth_server on 4010 + nginx on 80). No prebuilt app
  image is used.
- `db`: `postgres:16.1` (the DB from upstream's tested version matrix).
- The Dockerfile's default SQLite URL is broken at this tag: core uses an
  async SQLAlchemy engine with no async SQLite driver installed, and alembic
  revision `2518bf648ffd` fails on SQLite. Postgres is therefore the
  deployment path; no app source is patched.
- State is in the named volume `pgdata` suffixed by `RUN_ID` via the compose
  project name, so parallel runs do not collide and no bind mount dirties the
  checkout. `reset` (`compose down -v`) removes containers + volumes but never
  the image; the image tag comes from `IMAGE_TAG` (content-addressed by
  `scripts/rl-env`, default `tester-env-papermerge:dev`) and `RUN_ID` only
  scopes the compose project, containers and volumes — never the image name.

## Credentials and first run

- `admin` / `TesterEnv123!` (override with `PAPERMERGE__AUTH__USERNAME` /
  `PAPERMERGE__AUTH__PASSWORD`). The entrypoint runs migrate + perms sync +
  `createsuperuser` deterministically on `server` start (idempotent on restart).
- Fixed env (defaults in the CLI, overridable):
  `PAPERMERGE__SECURITY__SECRET_KEY=tester-env-fixed-secret-key-12345`.
- First boot runs migrations + superuser creation; `deploy` polls an
  authenticated `GET /api/users/me` until Ready (a plain `/` check is not
  enough: `/` is static nginx and answers before core is up).
- Known caveats (do not affect login/seed/scenario oracles): the `roco`
  runtime-config step fails with a TypeError (auth_server
  `papermerge-runtime-config.js` left empty; login API unaffected), and an
  early-boot `/verify` 502 race precedes core readiness.

## Reset

`./tester-env reset` = `docker compose down -v` (containers + volumes
removed, image kept). `./tester-env deploy` afterwards returns to Ready with
a fresh DB. There is no random data and no external service.

## Build cost

Cold editable-source build compiles the yarn UI bundle plus `poetry install`
with gcc on alpine (multi-minute first build); later edits reuse layers.
Image: `tester-env-papermerge:dev`.

## Seed data

`./tester-env seed` runs `tester-env-seed.py` (host `python3`, stdlib only)
against the running app via token-auth REST: folders
`Finance/{Invoices,Receipts}`, `Contracts`, `HR Onboarding` (empty edge);
tags `invoices/receipts/contracts/tax-2025`; custom fields `Vendor`+`Total`;
document types `Invoice` (+2 CFs) / `Contract` / `Receipt`; 5 documents with
generated 1-page PDFs (`ocr=false`, `page_count` 1, no OCR dependence) incl.
a long-title edge; user `marco` (non-superuser). Idempotent: reruns
create 0 / reuse all and `verify-seed` still passes. Manifest:
`tester-env-seed.json`.
`./tester-env verify-seed` re-checks exact names/counts/relationships
(folders per level, 2/1/2/0 docs, 4 tags, 2 CFs, 3 types, `admin`+`marco`,
City Power tag+type, Northwind `Vendor`/`Total` custom-field values).

Known cosmetic caveat: monetary `Total` values render with an `undefined`
suffix in the UI (e.g. `184.20 undefined`) because no currency is set on the
seed data. Note it in scenario assertions; do not assert on the suffix.

## Tooling files

- `tester-env` — CLI (deploy/verify/seed/verify-seed/reset/stop/status/logs/url)
- `tester-env-seed.py` — deterministic seed script (host python3, stdlib only)
- `tester-env-seed.json` — static seed manifest
- `docker-compose.tester-env.yml` — app + postgres:16.1 overlay
- `DEPLOY-SMA.md` — this file
