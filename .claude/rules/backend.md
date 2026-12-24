---
paths:
  - "api/**"
---

# Backend

Write tests for any new backend functionality and run them with docker-compose.

## Running backend tests

Run pytest inside the already-running `web` container. `docker-compose run` starts a fresh container, which has been seen taking ~25 minutes to start while the tests themselves take seconds.

```bash
# All tests
docker-compose exec -T web sh -c "cd /code/api && python -m pytest -q -p no:warnings"

# Specific module / file / class / test (use :: separators)
docker-compose exec -T web sh -c "cd /code/api && python -m pytest app/forms -q -p no:warnings"
docker-compose exec -T web sh -c "cd /code/api && python -m pytest app/announcements/tests.py::AnnouncementApiTest::test_name -v"
```

pytest must run from the `api` subdirectory, not the repo root. If the `web` container isn't up, fall back to `docker-compose run --rm -w /code/api web pytest ...`.

The full suite (~1,340 tests) takes about 17 minutes in the container, and `pytest-xdist` isn't installed there, so `-n auto` fails. Run the modules you touched while iterating. For a full run, start it detached and poll its log, so a quiet `| tail` doesn't look like a hang:

```bash
docker-compose exec -T -d web sh -c "cd /code/api && python -m pytest -v -p no:warnings > /tmp/pt.log 2>&1; echo EXIT=\$? >> /tmp/pt.log"
docker-compose exec -T web sh -c "grep -c PASSED /tmp/pt.log; grep -E 'FAILED|ERROR|EXIT=' /tmp/pt.log"
```

Tests use in-memory SQLite (`app/utils/testing.py`), so they never touch the dev Postgres data. SQLite also differs from production Postgres for some SQL: for date grouping, use `app/utils/timeseries.daily_counts` rather than `CAST(x AS DATE)`.

## Direct DB access (dev)

```bash
docker-compose exec -T db psql -U docker -d docker
```

Both the role and database are named `docker` (not `baobab` or `postgres`). Table names are singular snake_case (`event`, `app_user`, `invited_guest`, ...), not plural — check with `\dt` if unsure. Useful for temporarily seeding/tweaking rows (e.g. shifting an event's `start_date`) to exercise conditional logic that's hard to trigger with existing fixtures; revert the change afterward since this is shared dev data.

## Database migrations

Migrations are managed through **Flask-Migrate** (`migrate = Migrate(app, db)` in `app/__init__.py`), not the raw `alembic` CLI. Running bare `alembic` commands (even with `-c migrations/alembic.ini`) fails with `No 'script_location' key found` — that config is supplied programmatically by Flask-Migrate at runtime, not present in `alembic.ini` itself. Always go through `flask db ...`:

```bash
# Find the current head revision (needed for a new migration's down_revision)
docker-compose run --rm -w /code/api web flask db heads

# Apply migrations to the dev DB
docker-compose run --rm -w /code/api web flask db upgrade
```

Migration files live in `api/migrations/versions/`, named `<revision>_<slug>.py`, with `revision`/`down_revision` as short random hex strings (not sequential numbers) — copy the format from an existing file rather than hand-inventing one, and set `down_revision` to whatever `flask db heads` reports so you don't fork history.

Note `pytest` does **not** run migrations — `app/utils/testing.py` builds the schema straight from the models via `db.create_all()`/`drop_all()`. A green test suite says nothing about whether the migration file itself is valid; verify it separately with `flask db upgrade` against the docker dev DB.

## Avoiding `DetachedInstanceError` in API tests

Any test that issues a request through the Flask test client (`self.app.get/post/put/delete(...)`) tears down `db.session` when that request completes. Every ORM object loaded through the *old* session — typically `self.user`/`self.event`/anything created in `setUp()` before the first request — becomes detached, and SQLAlchemy's default `expire_on_commit=True` means even re-reading `.id` on it after that point needs a fresh SELECT the dead session can't run, raising `DetachedInstanceError`. Every new API test file hits this unless it is designed around up front (see `api/app/documents/tests/test_api.py`, `test_authorization.py`):

- **Capture plain ids immediately after creation**, before any request is made — `self.user_id = self.user.id` in `setUp()`, not `self.user.id` used later inline in a test body. This is the existing convention in `app/forms/tests/test_authorization.py`; keep using it in new test files rather than reaching for `self.user.id` past the test's first HTTP call.
- Within a single test method, if an object is created *between* two requests (e.g. `variant = self.make_variant(...)` then `self.put_json(...)` then `self.app.delete(...)` using `variant.id` again), capture its `.id` into a local variable right after creation — the second request will have already detached it by the time you read it again.
- For shared test-factory helpers that take a model instance as an argument (rather than a bare id) and might be called with an already-detached object, read the primary key via `sqlalchemy.inspect(obj).identity[0]` instead of `obj.id` — identity is cached on the instance state independently of session attachment, so it never raises even when the object is fully detached. See `_pk()` in `app/documents/tests/base.py` for the pattern.

## Line endings

Some backend files are committed with CRLF line endings (e.g. `api/app/events/mixins.py`, `api/app/reviews/models.py`; list them with `git ls-files --eol api | grep i/crlf`). Text-mode scripted edits (Python `open().read()`/`write()`, some `sed` invocations) convert them to LF and turn a small change into a whole-file diff. Use the Edit tool or binary-mode scripts, and after scripted edits check `git diff --numstat` for files whose added/removed counts are close to their full length.
