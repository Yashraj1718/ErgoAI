# Feature 4 — Setups and calibration versions

## 1. Why

People sit at different desks (office, home, a laptop on the sofa), and a
"good" posture baseline differs for each. Each workstation setup gets its own
calibration. Recalibrating must not overwrite the old baseline: past alerts
were judged against it, and you may want to go back to it.

## 2. Flow

```
POST /setups {"name": "Home office"}                    → setup (no calibration yet)
browser calibrates 5 s with CalibrationCollector (feature 1)
POST /setups/7/calibrations {3 baselines, sample_count} → version 1
...weeks later, recalibrate                             → version 2 (version 1 untouched)
POST /setups/7/calibrations/41/restore                  → version 3 = copy of version 1
```

The current calibration is always the highest version number.

## 3. Files

| File | Purpose |
| --- | --- |
| `app/schemas/setups.py` | Names 1–80 chars, angles within ±180°, `sample_count` ≥ 10 |
| `app/repositories/setups.py` | List, get, create, rename, archive; `lock_setup` (row lock) |
| `app/repositories/calibrations.py` | List versions, current version, `create_version`, `restore_version` (no update or delete functions) |
| `app/routers/setups.py` | `/setups` and `/setups/{id}/calibrations` routes |

## 4. Key ideas

**Authorization by query.** Every repository function takes `user_id`, and
every `WHERE` includes it. Someone else's setup id returns the same 404 as a
nonexistent one, so ids can't be probed. This is the defence against
**IDOR** (Insecure Direct Object Reference), the most common API
authorization bug.

**Append-only history.** Like an accounting ledger: you never edit an entry,
you add a correcting one. "Restore version 1" inserts version 3 with
`restored_from_id` pointing at version 1.

**Race condition and row lock.** Two tabs recalibrating at the same moment
would both read `MAX(version) = 2` and both try to insert 3. `create_version`
first runs `SELECT ... FROM workstation_setups WHERE id = ? AND user_id = ? FOR UPDATE`,
which locks that setup row until the transaction commits. The second
transaction waits, then sees version 3 and inserts 4. The
`UNIQUE (setup_id, version)` key is a backstop: even if locking were removed,
the database would refuse a duplicate. A test runs four calibrations in
parallel threads and expects versions 2–5.

**Soft delete (archive).** Setups are archived, not deleted, so analytics
history stays intact. Archiving also ends any running monitoring session.

**Dynamic `UPDATE` safely.** `update_setup` builds `SET name = %s` only from a
whitelist of column names. Values remain parameters. Column names can't be
parameterised in SQL, so whitelisting is the safe way to vary them.

## 5. API

```
GET  /api/v1/setups?include_archived=false
→ [{"id": 7, "name": "Home office", "description": null, "archived": false,
    "current_calibration": {"id": 41, "version": 1, "created_at": "2026-12-09T05:10:00Z"},
    "last_monitored_at": null, "created_at": "..."}]

POST /api/v1/setups/7/calibrations
{"shoulder_tilt": 0.53, "head_tilt": -1.97, "neck_inclination": -0.35, "sample_count": 148}
→ 201 {"id": 42, "version": 2, "is_current": true, "restored_from_version": null, ...}

POST /api/v1/setups/7/calibrations/41/restore → 201 {"version": 3, "restored_from_version": 1, ...}
POST /api/v1/setups/7/archive → 200; then POST /monitoring/sessions → 409 setup_archived
```

## 6. SQL worth reading

```sql
-- Each setup with its CURRENT calibration (correlated subquery picks the top version)
SELECT s.id, s.name, c.version
FROM workstation_setups s
LEFT JOIN calibration_profiles c
  ON c.id = (SELECT c2.id FROM calibration_profiles c2
             WHERE c2.setup_id = s.id AND c2.user_id = s.user_id
             ORDER BY c2.version DESC LIMIT 1)
WHERE s.user_id = %s AND (%s OR s.archived_at IS NULL)
ORDER BY s.archived_at IS NOT NULL, s.name;
```

`LEFT JOIN` keeps setups that have no calibration yet (c.* is NULL).

## 7. Security

- IDOR prevention: `user_id` in every query, 404 (not 403) for foreign ids.
- A static test scans every SQL string in `repositories/` and fails if a
  query on an owned table doesn't mention `user_id`.
- Composite foreign keys mean even a buggy query can't attach a calibration to
  another user's setup.
- `extra="forbid"` on request models: sending `"user_id": 5` is a 422, not
  silently ignored.

## 8. Alternatives

| Option | Why not |
| --- | --- |
| Overwrite the calibration row | Loses history; old events would point at a baseline that changed under them |
| `is_current` flag column | Two rows can end up "current" under concurrency; "highest version wins" can't disagree with itself |
| `current_calibration_id` on the setup | Circular foreign key (setup → calibration → setup); harder inserts |
| Optimistic locking (version check + retry) | Also valid; pessimistic `FOR UPDATE` is simpler when conflicts are rare and transactions are short |
| Hard delete setups | Destroys analytics history |

## 9. Interview questions

**Q: What is IDOR and how do you prevent it?** Accessing an object by
guessing its id without an ownership check. Scope every lookup by the caller's
id (or check ownership explicitly) and return 404.

**Q: 403 or 404 for someone else's resource?** 404 doesn't reveal that it
exists. 403 suits cases where the existence is not secret.

**Q: Explain a race condition you've handled.** Version numbering: two
concurrent recalibrations reading the same MAX. Fixed with a row lock (`SELECT
... FOR UPDATE`) and a unique constraint as a backstop.

**Q: Pessimistic vs optimistic locking?** Pessimistic locks first and others
wait. Optimistic proceeds and detects conflicts at write time (version column),
then retries.

**Q: Soft delete vs hard delete?** Soft delete keeps the row with a flag or
timestamp, preserving history and allowing restore, at the cost of filtering
everywhere.

**Q: Why are column names whitelisted in a dynamic UPDATE?** Placeholders bind
values only; identifiers can't be parameterised, so they must come from a
fixed list, never from input.
