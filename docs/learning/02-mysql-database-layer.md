# Feature 2 — MySQL schema and the database layer

## 1. Why

The app moves from one anonymous user on PostgreSQL to many users on MySQL.
Every table now needs an owner, calibrations need history, and analytics need
to know how long someone was monitored. This feature creates the schema, a
way to apply schema changes safely, and the plumbing every other feature uses:
configuration, database connections, error format and request middleware.

## 2. Architecture and data flow

```
HTTP request
  └─ RequestContext   (request id, security headers, access log)
      └─ OriginCheck  (CSRF defence for POST/PATCH/DELETE)
          └─ BodySizeLimit (16 KB max - the API never receives media)
              └─ router function
                  └─ repository function(cur, user_id, ...)  ── SQL ──► MySQL
                                                                   (UTC, InnoDB)
errors anywhere ──► one JSON shape: {"error": {"code", "message", "fields", "request_id"}}
```

## 3. Files

| File | Purpose |
| --- | --- |
| `backend/app/config.py` | Reads `.env` once into a frozen `Settings` object; missing values stop startup with a clear message |
| `backend/app/db.py` | `get_connection()` and `get_cursor(commit=...)`, the same contract as the old `database.py`, now on PyMySQL |
| `backend/migrations/001_initial.sql` | The nine domain tables |
| `backend/app/migrations.py`, `scripts/migrate.py` | Applies new `.sql` files in order and records them in `schema_migrations` |
| `backend/app/errors.py` | `ApiError` plus handlers that turn every failure into the standard JSON error |
| `backend/app/middleware.py` | The three ASGI middlewares above |
| `backend/app/main.py` | `create_app()`: wires settings, handlers, routers and middleware |
| `backend/tests/test_static.py` | Checks that need no database: migration parsing, ownership SQL scan |

The old `app.py`, `database.py`, `init_db.py`, `ai_recommendations.py` and
`posture_agent.py` were replaced. Their logic lives on in the new modules
(the AI files moved to `app/ai/`).

## 4. Key ideas

**Unit of work.** `with get_cursor(commit=True) as cur:` opens a connection,
commits if the block finishes, rolls back on any exception and always closes.
A request that fails halfway leaves no partial writes.

**Everything in UTC.** Each connection runs `SET time_zone = '+00:00'`, and
queries use `UTC_TIMESTAMP(3)`. Stored times are never ambiguous, and
conversion to the user's zone happens once, in analytics. Responses add the
`Z` suffix (`UTCDateTime` in `schemas/common.py`) so browsers don't read the
times as local time.

**Composite foreign keys for ownership.** `calibration_profiles` references
`workstation_setups(id, user_id)`, not just `(id)`. A calibration row
claiming user 2 but pointing at user 1's setup cannot exist; MySQL rejects the
insert. The same chain continues: setup → calibration → session → event. Each
referenced pair needs a UNIQUE index on the parent, hence `uq_setups_id_user`.

**DECIMAL, not FLOAT.** Baselines are `DECIMAL(7,4)`: exact decimal storage,
so the value you save is the value you read back. FLOAT is approximate binary
storage.

**Migrations.** The schema is code: numbered files, applied once, never
edited after being applied. MySQL commits DDL implicitly (it can't be rolled
back), so keep migrations small and fix forward with a new file.

**Fail fast.** Missing `DB_PASSWORD` stops startup with "Missing required
environment variable DB_PASSWORD", not with a crash on the first request.

## 5. Requests and responses

```
GET /api/v1/health        → 200 {"status": "ok"}          (process alive; no DB)
GET /api/v1/health/ready  → 200 {"status": "ready"}       or 503 database_unavailable

Any validation failure → 422
{"error": {"code": "validation_failed", "message": "Some fields need attention.",
           "fields": {"timezone": "Choose a time zone from the list, ..."}, "request_id": "9f2c..."}}
```

## 6. Database relationships

```
users 1─* user_sessions
users 1─* workstation_setups 1─* calibration_profiles 1─* monitoring_sessions 1─* posture_events
users 1─* recommendations *─0..1 workstation_setups
users 1─* assistant_conversations 1─* assistant_messages
```

`ON DELETE CASCADE` from `users` means deleting an account removes all of the
user's data in one statement.

## 7. Security

- Secrets only in `backend/.env` (gitignored) or the host environment.
- Body limit: 16 KB. Enforced from `Content-Length` and again while reading,
  for clients that stream without a length.
- Errors never include stack traces or SQL; the request id links a user's
  report to the server log.
- The access log records method, path, status, duration and user id, never
  bodies, cookies or query strings.

## 8. Alternatives

| Option | Why not (here) |
| --- | --- |
| SQLAlchemy ORM + Alembic | Industry standard and worth learning, but it would rewrite working SQL. Raw SQL also keeps every query visible for learning |
| `mysql-connector-python` | Fine too. PyMySQL is pure Python (no compiler issues on Windows) and uses the same `%s` style as psycopg2 |
| Connection pool | Not needed at this scale; a pool (e.g. DBUtils) can be added inside `get_connection()` without touching callers |
| Storing local time | Breaks with travel and daylight saving; UTC + convert at the edge is the standard |

## 9. Interview questions

**Q: What is a foreign key, and what does `ON DELETE CASCADE` do?**
A constraint that a column's value must exist in another table's key. CASCADE
deletes child rows automatically when the parent is deleted.

**Q: Why might you include `user_id` in a foreign key?**
To enforce at the database level that a child belongs to the same owner as its
parent. Application bugs can't create cross-tenant references.

**Q: What is a transaction? What does ACID stand for?**
A group of operations that succeed or fail together. Atomicity, Consistency,
Isolation, Durability.

**Q: Why store timestamps in UTC?**
One unambiguous timeline. Local time has gaps and repeats around daylight
saving changes, and users move between zones.

**Q: What are database migrations?**
Versioned, ordered schema changes kept in source control, so every
environment can be brought to the same schema reproducibly.

**Q: Liveness vs readiness check?**
Liveness: is the process up (restart it if not). Readiness: can it serve
traffic, e.g. is the DB reachable (stop routing to it if not).

**Q: What is middleware?**
Code wrapped around every request/response, used for cross-cutting concerns:
logging, headers, size limits, auth checks.
