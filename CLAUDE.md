# CRM — agent guide

Backend for a **multi-tenant** CRM (SaaS). Read this whole file before changing anything: the rules below protect decisions that are already made.

## Agent workflow (how to work here)
Two developers share this repo. Two standing rules:

### 1. Small PRs
- **One concern per PR** (one entity, one endpoint group, one settings topic…). If a task touches unrelated things, split it into several PRs. Rough ceiling: ~400 changed lines excluding tests and migrations.
- Never commit to `main`. Branch per task: `feat/<topic>`, `fix/<topic>`, `chore/<topic>`, `test/<topic>`, `docs/<topic>`.
- Conventional commit messages (`feat: add contacts CRUD`). Merges into `main` are squash merges.
- A PR is ready only when every quality gate passes locally (see Commands) and CI is green.
- PR description: **what** changed, **why**, **how it was tested**, and any migration or breaking API change called out explicitly.
- Migrations conflict when both devs add one to the same app: prefer working in different apps. If `main` moved, rebase and regenerate your migration instead of hand-editing numbers.

### 2. Orchestrate, and use cheaper models where they're capable enough
Split multi-part work and delegate it to subagents instead of doing everything on the most expensive model:
| Work | Model |
|---|---|
| Planning, architecture/domain decisions, splitting the task, integrating results, final review | top model (Opus) |
| Implementing a well-specified slice (a service + its tests, an endpoint, an admin, a migration) | Sonnet |
| Searching the codebase, mechanical edits/renames, running gates and summarizing failures, boilerplate | Haiku |

- Plan first: list the slices, their files, and their order/dependencies. Independent slices run in parallel.
- Each delegated prompt must be **self-contained**: goal, exact files, the rules from this file that apply (layers, tenancy, tests), and the acceptance criteria (= quality gates pass).
- Slices that touch the same files or the same app's migrations run **sequentially**, not in parallel.
- The orchestrator reviews every subagent's diff before reporting or opening a PR. Delegation doesn't lower the bar.
- Don't delegate tiny tasks: if explaining the task costs more than doing it, just do it.

## Stack
- Python 3.13, **Django 6.0** (pinned `<6.1` until django-pghistory supports 6.1), **Django Ninja + Django Ninja Extra** (controllers), **django-ninja-jwt** (auth)
- **PostgreSQL 19** (runs locally via `docker compose`, service `db`)
- **uv** for dependencies (`pyproject.toml` + `uv.lock` at repo root; the project is not a package: `package = false`)
- Config via `python-decouple`: reads env vars first, then `src/backend/.env` (template: `.env.example`)
- Real-time: **Django Channels** (daphne in dev, channels-redis in production)
- Production: Gunicorn (WSGI, gthread) + WhiteNoise for the API; a separate `realtime` service (same image, Uvicorn, ASGI) for WebSockets. Multi-stage Alpine Docker image (`src/backend/Dockerfile`)
- Quality: pytest + pytest-django + pytest-cov, ruff, mypy (django-stubs + pydantic plugin)

## Commands (always from the repo root)
```bash
docker compose up -d db redis                        # local Postgres + Redis (cache)
uv sync                                              # install deps (incl. dev)
uv run python src/backend/manage.py migrate
uv run python src/backend/manage.py runserver        # API at /api, docs at /api/docs, admin at /admin
uv run python src/backend/manage.py createsuperuser

# Quality gates — identical to CI (.github/workflows/ci.yml). Run ALL of them before saying "done".
uv run ruff check src/backend
uv run ruff format --check src/backend               # drop --check to format
uv run mypy src/backend
uv run python src/backend/manage.py makemigrations --check --dry-run
uv run pytest --cov                                  # fails below 95%; currently at 100%

docker compose up -d --build                         # db + backend on :8000
```
- pytest runs with `--reuse-db`. After creating/changing migrations, run once with `--create-db`.
- New dependency: `uv add <pkg>` (or `uv add --dev <pkg>`), never `pip install`.

## Layout
```
src/backend/                      # Django root (pythonpath for tests and mypy)
  core/                           # settings, urls, wsgi/asgi
  api/
    api.py                        # NinjaExtraAPI: registers controllers + the single ServiceError handler
    pagination.py                 # paginated() — standard pagination
    endpoints/                    # HTTP controllers (one file per resource)
      base.py                     # BaseController (typed current_user)
    tests/                        # HTTP/endpoint tests
  app/
    common/exceptions.py          # domain errors (ServiceError and subclasses)
    accounts/                     # User (global identity)
    companies/                    # Company (tenant), Membership (role), tenancy.py (TenantModel)
    <app>/{models,schemas,services,admin}.py + tests/
  conftest.py                     # shared fixtures
  cmd/django_entrypoint.sh        # migrate + collectstatic + gunicorn WSGI (backend container)
  cmd/realtime_entrypoint.sh      # uvicorn, WebSockets only, no access log (realtime container)
```

## Layered architecture (mandatory)
| Layer | Where | Responsibility |
|---|---|---|
| Models | `app/<app>/models.py` | data, constraints, simple helpers (e.g. `Membership.can_manage`) |
| Services | `app/<app>/services.py` | **all business rules and permission checks**, queries, transactions |
| Schemas | `app/<app>/schemas.py` | API input/output (Ninja `Schema`) |
| Endpoints | `api/endpoints/<resource>.py` | **HTTP only**: take input → call a service → return the object |

Rules:
- **Controllers contain no business `if`s and no ORM queries.** If you need one, add/extend a service.
- **Services never raise HTTP errors.** They raise from `app.common.exceptions`: `InvalidData` (422), `NotAllowed` (403), `NotFound` (404), `Conflict` (409). The handler in `api/api.py` turns them into `{"detail": ...}`; `detail` is a string or a list of strings.
- Services take keyword-only args (`def add_member(*, actor, email, role)`), are typed, and use `@transaction.atomic` when writing to more than one table.
- Controllers extend `BaseController` and use `self.current_user` (never `self.context.request.user`).
- Default API auth is JWT (`NinjaExtraAPI(auth=JWTAuth())`). Public routes need an explicit `auth=None`; authenticated routes use `permissions=[IsAuthenticated]`.
- Status responses: `return Status(201, obj)` / `Status(204, None)` (`from ninja import Status`). Do **not** return a `(201, obj)` tuple — it's deprecated.
- Output schemas may use resolvers (`@staticmethod def resolve_<field>(obj)`) so endpoints can return the model/queryset directly.
- The admin also goes through services (actions, validation). Never duplicate a rule in the admin.

## Multi-tenancy (critical — cross-tenant data leaks are the worst possible bug)
- **`Company` is the tenant.** Shared schema, isolation by a `company` FK. UUID primary key. Deletion is soft (`is_active=False`).
- **Every company has a funnel.** `create_company` (and the admin add page) seed a default pipeline through `pipelines.services.create_default_pipeline`. Code may assume a company has at least one pipeline, and a pipeline always has at least one stage.
- **`User` is a global identity** with no role. The role lives on **`Membership`** (user + company + role), unique per pair.
- Tenant resolution on every request: `companies.services.get_membership(user, company_id)` → the user's `Membership` (the "actor"). **Non-members get 404, never 403** (don't reveal the company exists).
- **Every new CRM model inherits `TenantModel`** (`app/companies/tenancy.py`). It provides `company`, `created_at`, `updated_at`, `owner` and `deleted_at`, and:
  - **always** read via `Model.objects.for_tenant(actor)` or `get_for_tenant(Model, actor, pk)`. Never `Model.objects.get(pk=...)` on tenant data;
  - `save()` / `full_clean()` reject FKs that point to another company's records. Don't bypass this with unvalidated `QuerySet.update()` / `bulk_create`;
  - `owner` (nullable, `SET_NULL`) must be a member of the record's company; services default it to `actor.user` on create;
  - soft delete: `objects` hides deleted rows, `all_objects` includes them; use `soft_delete()` / `restore()` (also on querysets: `alive()`, `deleted()`, `soft_delete()`). API DELETE endpoints of CRM entities soft delete.
- Inactive users and inactive companies drop out of `Membership.objects.active()`. `ninja_jwt` rejects tokens of inactive users.

## Roles and hierarchy (`app/companies/models.py`)
Strict hierarchy: **owner (3) > admin (2) > member (1)**.
- **Exactly one owner per company** (partial unique constraint in the DB + admin validation). Ownership changes only via `transfer_ownership` (the old owner becomes admin; demote first, then promote, in one transaction).
- You can only manage members **strictly below** you (`actor.outranks(target)`) and only grant roles **below your own** (`actor.can_assign(role)`; owner is never granted directly).
- The owner cannot be removed, demoted, or leave. Nobody changes their own role. Any non-owner may leave (remove themselves).
- Update company: owner/admin (`can_manage`). Delete company (soft): owner only.
- Deactivating a user who owns an active company → `Conflict` (transfer or delete it first).

## API conventions
- **List endpoints use `@listing(...)`** (`api/listing.py`): search + ordering + pagination in one decorator, under `response=PaginatedResponseSchema[XOut]`. The service returns a **QuerySet**. Reference: `list_members` in `api/endpoints/companies.py`.
  - `search_fields=[...]`: ORM paths, never exposed. `?search=` ANDs the terms; each term is matched with `icontains` across the fields (prefixes `^` startswith, `=` exact).
  - `ordering_fields={"public": "orm_path" | Expression}` + `default_ordering="name"`: `?ordering=-created_at,name`. Unknown names are ignored, a `pk` tiebreaker keeps pages stable, NULLs sort last. **Text columns use `Lower("field")`**: the Alpine Postgres (musl) collates like `C`, so plain text ordering is case-sensitive.
  - Pagination: 20 per page, max 100, `?page=` / `?page_size=`, response `{count, next, previous, results}`; a page past the end → 404. `@paginated()` alone (`api/pagination.py`) is for lists without search/ordering.
- **Exact/range filters** are a Ninja `FilterSchema` in `app/<app>/schemas.py`, subclassing `app.common.filters.TenantFilter` for tenant models (`created_after`, `created_before`). Use typed lookups: `Annotated[T | None, FilterLookup("field__lookup")]`. The controller takes `filters: Query[XFilter]` and passes `filters.get_filter_expression()` (a `Q`) to the service: `def list_x(actor, *, filters: Q | None = None)`. Services never receive Ninja types.
- **Deal conditions**: `GET .../deals` and `.../deals/summary` take `conditions` (JSON string `{"all": [...], "any": [...]}`, each condition `{entity, field, operator, value}`). The language (field registry, operators, validation → `InvalidData`) lives in `app/deals/conditions.py`; services receive it as a plain dict.
- **Deal bulk actions**: `POST .../deals/bulk-update` and `.../bulk-delete` (soft) take a `selection` (either `ids`, or `all: true` with optional `pipeline_id`, `conditions`, `search` and `exclude_ids`; both modes together or neither is 422) and answer `{count}`. `bulk-update` also takes `changes` (the `DealPatch` fields except `name`; `tags: {mode: add|remove|replace, ids}` instead of `tag_ids`; at least one). Max 1000 deals (`MAX_BULK`), all-or-nothing in one transaction, each deal goes through `update_deal` / `delete_deal` (same rules, history, realtime). Foreign or missing `ids` are 404. `search` is applied in the controller with `api.listing.apply_search`, same as `?search=`.
- **People bulk actions**: same shape as the deal ones at `POST .../people/bulk-update` and `.../bulk-delete`; the `selection` is `ids`, or `all: true` with optional `search` and `exclude_ids`. `changes` takes `owner_id`, `corporation_id` (null clears) and `tags` (same `{mode, ids}`); at least one. Each person goes through `update_person` / `delete_person`; max 1000, all-or-nothing.
- **Corporation bulk actions**: same shape at `POST .../corporations/bulk-update` and `.../bulk-delete`. `changes` takes `website`, `segment`, the address fields (`zip_code`, `street`, `number`, `complement`, `neighborhood`, `city`, `state`; `""` clears), `owner_id` (null clears) and `tags`; not `name`, `cnpj`, phones or e-mails. Each corporation goes through `update_corporation` / `delete_corporation`; max 1000, all-or-nothing.
- **Custom field values**: deals, people and corporations have a JSONB `custom_fields` column (`{field key: value}`), exposed in `*Out` and accepted by `*In`, `*Patch` and the bulk `changes` (each record goes through `update_*`). Rules live in `customfields.services.clean_values`: PATCH-style merge into the stored dict, keys must be alive fields of that entity (else 422), an empty value (`null`, blank string, `[]`) removes the key, keys of deleted fields stay stored. Storage per type: `text`/`long_text` stripped string; `number` JSON number; `money` string with 2 decimals (`"1500.00"`); `date` `"YYYY-MM-DD"`; `boolean`; `single_option` option id; `multiple_options` sorted list of option ids; `user` id of an active member.
- **Important / required / stages** (deal fields only: the 5 standard ones and custom fields of entity `deal`; owner/admin change them, 422 for person/corporation fields): `is_important` (top of the deal page), `is_required`, `all_stages` (default true, a flag so stages created later are included) and `stage_ids` (used when `all_stages` is false, at least one; the stored set is cleared when true; deleted stages are ignored; PATCH validates the resulting state). For a custom deal field the stages say where it appears (default all); for a standard one (always shown) where it is required. Required means: a deal cannot enter a stage where the field appears while it is empty (`is_required and (all_stages or stage in stages)`). Custom fields take them in `FieldIn`/`FieldPatch`/`FieldOut`; the standard ones (`value`, `person`, `corporation`, `owner`, `tags`, settings in `StandardDealField`, created lazily) via `GET .../custom-fields/standard` (always the 5) and `PATCH .../custom-fields/standard/{key}`. Enforcement is `customfields.services.missing_required_fields`, called by `create_deal` and by `update_deal` when the stage changes (against the final state; bulk-update inherits it, all-or-nothing) -> 422 `Fill in the required fields for this stage: ...`. Moves caused by deleting a stage are not blocked.
- **Custom field groups** (`customfields.FieldGroup`, per entity, owner/admin write, any member reads): `/companies/{id}/custom-field-groups` (list with `?entity=`, POST, `PUT /order` with every alive id, PATCH rename, DELETE soft). Fields take `group_id` (`FieldIn`/`FieldPatch`, null ungroups; the group must be alive and of the same entity, else 422) and return it in `FieldOut`. Deleting a group ungroups its fields; restoring a field whose group is gone ungroups it. Field `position` stays global per entity; the UI orders by group position, then field position.
- **Saved filters** (`app/filters`): `/companies/{id}/filters` stores a `DealConditions` document (validated by `conditions_q`), `private` (creator only) or `company` visibility; creator or owner/admin (company ones) may change it. Each filter has a `scope` (`funnel` board or deal `list`), fixed at creation (not patchable); `GET .../filters?scope=` lists one scope. `/filters/favorites` (GET/PUT) keeps the member's pinned filter keys, opaque strings the frontend chooses.
- Tenant-scoped resources are nested: `/api/companies/{company_id}/<resource>`.
- Every route has a `url_name` (`"<resource>-<action>"`).
- Format validation goes in schemas (e.g. `StringConstraints(strip_whitespace=True, ...)`); business validation goes in services.
- Error messages in **English** (i18n decision pending). Code, names and docstrings in English.

## Tests (mandatory for every change)
- Every feature/fix ships with tests. Coverage is at 100% — keep it there.
- Two levels, both required for an endpoint:
  - **HTTP tests** — `api/tests/test_<resource>.py`. They go through the full stack (URL routing, JWT auth, schema validation, error handler) using Django's test `Client` with a real Bearer token (`api_client` / `make_api_client(user)` fixtures). Cover: no token → 401, each role → expected status, other tenant → 404, invalid input → 422, response shape.
  - **Unit tests** — `app/<app>/tests/test_{services,models,admin}.py`. Services are tested directly (no HTTP), including the full permission matrix via `pytest.mark.parametrize` over roles (see `test_member_services.py`) and tenant isolation.
- Admin form helpers: `app/common/tests/admin_helpers.py`.
- Fixtures in `src/backend/conftest.py`: `password`, `make_user`, `user`, `make_api_client(user)`, `api_client`, `company`, `make_membership(user, company, role)`, `team` (owner, admin, admin2, member, member2 in company "Acme"), `admin_user` / `admin_client` (superuser `superuser@example.com` — overridden because pytest-django's `admin@example.com` clashes with `team`).
- Autouse fixtures already set: MD5 password hasher (fast) and plain static storage (the manifest storage needs `collectstatic`).
- To test `TenantModel` (or any abstract model), build throwaway models with `isolate_apps` + `schema_editor().create_model` (see `test_tenancy.py`). Inside `isolate_apps`, pass FK targets as **classes**, not `"app.Model"` strings.

## Admin
- Everything is registered: `User` (memberships inline; deactivate/reactivate actions via services), `Company` (owner, member count, members inline where **ownership is transferred**, soft-delete actions), `Membership`.
- Hard delete of `Company` is disabled. An owner of an active company cannot be deleted or demoted from any screen; a bulk delete that includes one is refused as a whole (403).
- New tenant models get an admin with `list_display`, `search_fields`, `list_filter`, `list_select_related`, plus admin tests.

## Checklist: new CRM entity (e.g. Contact)
1. `app/<app>/models.py`: `class Contact(TenantModel)`. New app → add to `INSTALLED_APPS` (`AppConfig.name = "app.<app>"`, `label = "<app>"`).
2. `uv run python src/backend/manage.py makemigrations <app>` and review the generated file.
3. `schemas.py`: `ContactIn`, `ContactPatch`, `ContactOut`.
4. `services.py`: functions taking `actor: Membership`, reading via `for_tenant` / `get_for_tenant`, checking roles where needed.
5. `api/endpoints/contacts.py`: thin controller extending `BaseController`, under `/companies/{company_id}/contacts`, paginated list. Register it in `api/api.py`.
6. Register it in the admin.
7. Tests: models, services (tenant isolation + permissions), HTTP endpoints, admin.
8. Run every quality gate.

## Frontend (`src/frontend`)
- **Nuxt 4 SPA** (`ssr: false`) + **Nuxt UI v4** (Tailwind 4), TypeScript. **bun** only (`bun install`, `bun add`, `bun run …`), never npm/pnpm/yarn. Details in `src/frontend/README.md`.
- UI text in **Brazilian Portuguese**; code, identifiers and comments in English.
- API base: `runtimeConfig.public.apiBase` (env `NUXT_PUBLIC_API_BASE`, default `http://localhost:8000/api`). The backend must list the frontend origin in `CORS_ALLOWED_ORIGINS`.
- **Always call the API through `useApi()`** (the single client provided by `plugins/api.ts`). Never create another client: refresh tokens rotate, and the single-flight refresh only works if every request shares the same client. Error text for the UI: `apiErrorMessage(error)`.
- Auth: `useAuth()` (login, logout, user); tokens in cookies (`crm_access`, `crm_refresh`); `middleware/auth.global.ts` guards every page except `/login`. Post-login redirects go through `safeRedirect` (no open redirects).
- Real-time: `useRealtime(onEvent)` holds the company WebSocket while the component is mounted (URL derived from `apiBase`: same host, `/ws/`; token from `useApi().accessToken()`), reconnects with backoff and sends a local `resync` event after a reconnect. Pages refetch on events; the funnel (`pages/index.vue`) debounces and waits while the editor, a drag or a move is in progress.
- Gates (from `src/frontend`, same as the CI `frontend` job): `bun run lint`, `bun run typecheck`, `bun run test` (Vitest + `@nuxt/test-utils`), `bun run build`. Logic in `app/utils` is plain TS and unit-tested; pages get component tests (`mountSuspended`).
- TypeScript is pinned `~6.0` until typescript-eslint supports 7.

## Docker and CI
- Multi-stage `Dockerfile`; build context is the **repo root** (`docker build -f src/backend/Dockerfile .`). The builder stage uses a pinned uv with cache mounts and prunes the venv (only `pt_BR` / `en` locales, no `tests` dirs). Runtime runs as non-root `django`, with a healthcheck via `wget` on `/api/health`.
  - **Don't prune `django/test`** from the venv: Ninja imports `django.test` at runtime.
  - Keep the image lean: don't add system packages without a real need.
- CI (GitHub Actions): `frontend` (bun: lint, typecheck, test, build), `lint` (ruff + mypy), `test` (Postgres 19 + missing-migrations check + pytest), `docker` (build + `manage.py check --deploy` smoke test with a production-like env).

## Don't
- Don't put `role` on `User`, or create a direct User↔Company M2M without `Membership`.
- Don't query tenant data without `for_tenant` / `get_for_tenant`. Don't return 403 to non-members.
- Don't put business rules in controllers, schemas, or the admin.
- Don't use `apt-get` in the Dockerfile (it's Alpine) or `pip install`.
- Don't commit `src/backend/.env`, `.venv`, `staticfiles/`, `.coverage`, or `coverage.xml`.
- Don't rewrite existing migrations. The DB is still dev-only, but treat migrations as published.
- Don't disable lint/mypy rules to make things pass. Use a targeted `# noqa: <rule>` / `# type: ignore[<code>]` with a justification.

## Production / platform (already in place)
- **Settings** (`core/settings.py`, env-driven helpers in `core/env.py`): secure by default when `DEBUG=False`: SSL redirect (except `/api/health*`), HSTS (preload opt-in), secure cookies, `CSRF_TRUSTED_ORIGINS`, SMTP mailer (`EMAIL_BACKEND_KIND`). The proxy **must** set `X-Forwarded-Proto`. CI runs `check --deploy --fail-level WARNING`. Tests run with `DEBUG=False` in CI; the `_no_ssl_redirect` autouse fixture keeps the test client on plain HTTP.
- **JWT**: access 15 min, refresh 7 days, rotation + blacklist (`ninja_jwt.token_blacklist`), logout at `POST /api/token/blacklist`. Password change and user deactivation call `accounts.services.revoke_refresh_tokens`.
- **Throttling** (`api/throttling.py`): per client IP, login + refresh 10/min, sign-up 5/hour (env `THROTTLE_*`). `IPRateThrottle` is thread-safe (gunicorn runs `--threads`): keep per-request state out of `self`. Behind a proxy set `THROTTLE_NUM_PROXIES`. The counts live in the cache: Redis when `REDIS_URL` is set (`core/env.py: cache_settings`; docker compose sets it), else per-process memory, which is only fine with a single worker.
- **CORS** (`django-cors-headers`, first middleware): only `/api/` is exposed, Bearer auth so no credentials. Origins from `CORS_ALLOWED_ORIGINS` (default with `DEBUG=True`: the Nuxt dev server `http://localhost:3000`; production: none unless set).
- **Health**: `/api/health` is readiness (checks the DB, 503 when down; used by the Docker HEALTHCHECK), `/api/health/live` is liveness (no DB).
- **Dependencies**: `django-ninja` is pinned `<1.8` until ninja-extra supports it (1.8 breaks `/api/docs`; `api/tests/test_docs.py` guards it).

## Real-time (`app/realtime`)
- The server only **pushes short "something changed" events**; clients refetch over the REST API. One channel-layer group per company (`realtime.services.company_group`).
- After a write, services call `realtime.services.notify(company_id, kind, **ids)`: it sends on commit (`transaction.on_commit`) and never raises (a failed push only logs a warning).
- Event kinds today: `"deal"` `{deal_id}` (deal writes, and activity writes on a deal) and `"pipeline"` `{pipeline_id}` (pipeline and stage writes). A new write that changes what the funnel shows must call `notify` too (tests: `app/realtime/tests/test_events.py`).
- WebSocket: `/ws/companies/<company_id>/`, with the access JWT as a subprotocol (`new WebSocket(url, ["bearer", token])`, never in the URL: it would land in logs) (`core/asgi.py`, `app/realtime/consumers.py`). Anonymous users, non-members and inactive companies are refused; allowed origins follow `ALLOWED_HOSTS`. Client messages are ignored.
- `CHANNEL_LAYERS` (`core/env.py: channel_layer_settings`): Redis when `REDIS_URL` is set (required with several workers/instances), else in memory. Tests always use the in-memory layer (autouse fixture).
- **Two processes in production**: `backend` (WSGI, the API; it only *publishes* events to Redis) and `realtime` (ASGI, port 8001, holds the WebSockets). Don't serve the API through ASGI: Django runs sync views one at a time per ASGI process (thread-sensitive), so it would cap concurrency at the worker count. The proxy routes `/ws/` to `realtime` (forwarding WebSocket upgrades) and the rest to `backend`. In dev, `runserver` serves both through daphne.

## Known gaps (before production)
- Changing a password from the Django admin doesn't revoke refresh tokens (only the API service does).
- Structured logging and error monitoring.
- E-mail invites (today only existing users can be added), password reset, i18n of messages, audit log.
