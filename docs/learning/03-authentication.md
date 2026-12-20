# Feature 3 — Authentication

## 1. Why

Many people will use one server, so the API must know who is calling
(authentication) before it can decide what they may see (authorization,
covered in feature 4 onward). Passwords must never be stored in plain text.

## 2. Flow

```
Register / login
  browser ── POST /auth/login {email, password} ──► API
     API: rate limit → find user → Argon2id verify → new random token
          store SHA-256(token) in user_sessions
     API ── Set-Cookie: ergo_session=<token>; HttpOnly; SameSite=Lax; Path=/api ──► browser

Every later request
  browser ── Cookie: ergo_session=<token> ──► current_user dependency
     SHA-256(token) → user_sessions row (not revoked, not expired, not idle 7 days)
     → CurrentUser(id, email, timezone, session_id) → route
```

## 3. Files

| File | Purpose |
| --- | --- |
| `app/security/passwords.py` | Argon2id hash/verify, rehash when parameters change, dummy verify for unknown emails |
| `app/security/password_policy.py` + `common_passwords.txt` | 12–128 characters, not common, doesn't contain your email or name |
| `app/security/sessions.py` | Token creation, hashing, lookup, revocation, cookie settings |
| `app/security/deps.py` | `current_user` dependency used by every protected route |
| `app/security/rate_limit.py` | Sliding-window limiter for login, registration and AI calls |
| `app/schemas/auth.py` | Request models: email normalised to lowercase, password never altered |
| `app/repositories/users.py` | User SQL |
| `app/routers/auth.py` | The eight `/auth` endpoints |

## 4. Key ideas

**Hashing, not encryption.** A hash can't be reversed; to check a password
you hash the attempt and compare. Argon2id is deliberately slow and
memory-hungry, so an attacker with a stolen database can try far fewer
guesses per second than with SHA-256. Each hash has its own random salt,
stored inside the string (`$argon2id$v=19$m=65536,t=3,p=4$salt$hash`), so
identical passwords produce different hashes and precomputed tables don't work.

**Opaque session tokens.** The cookie holds 32 random bytes. The database
stores only SHA-256 of it. That is fine here (unlike for passwords) because
the token is random and long, so there is nothing to dictionary-attack.

**Cookie flags.**
- `HttpOnly`: page JavaScript can't read it, so an XSS bug can't steal it.
- `Secure`: HTTPS only (relaxed only when `APP_ENV=development`).
- `SameSite=Lax`: not sent on cross-site POSTs, which blocks classic CSRF.
- `Path=/api`: sent only to the API, not with every static file.

**Two expiries.** 14 days absolute, 7 days idle. `last_seen_at` is updated at
most every 5 minutes, so reads don't become writes on every request.

**Enumeration resistance.** Wrong password and unknown email get the same
message, and unknown emails still run a full Argon2 verification against a
dummy hash, so response time doesn't reveal which emails exist. Registration
does say "already registered": a usability trade-off, slowed by its rate limit.

**Revocation.** Logout, password change ("sign out other devices") and
account deletion are simple `UPDATE`/`DELETE`s, because sessions live on the
server.

## 5. API

```
POST /api/v1/auth/register  {"email","password","display_name","timezone"}  → 201 user + cookie
POST /api/v1/auth/login     {"email","password"}                            → 200 user + cookie | 401 invalid_credentials | 429
POST /api/v1/auth/logout                                                    → 204, cookie cleared
GET  /api/v1/auth/me                                                        → 200 {"id","email","display_name","timezone","created_at"}
PATCH /api/v1/auth/me       {"display_name"?, "timezone"?}                  → 200 user
POST /api/v1/auth/password  {"current_password","new_password"}            → 204, other sessions revoked
POST /api/v1/auth/sessions/revoke-others                                    → 200 {"revoked": 2}
DELETE /api/v1/auth/me      {"password"}                                    → 204, everything deleted
```

## 6. SQL

```sql
-- Who is this cookie?
SELECT s.id AS session_id, u.id, u.email, u.display_name, u.timezone
FROM user_sessions s JOIN users u ON u.id = s.user_id
WHERE s.token_hash = %s AND s.revoked_at IS NULL
  AND s.expires_at > UTC_TIMESTAMP(3)
  AND s.last_seen_at > UTC_TIMESTAMP(3) - INTERVAL 7 DAY
  AND u.is_active = TRUE;
```

`uq_sessions_token` makes this an index lookup, not a table scan.

## 7. Security checklist

- No plain-text passwords anywhere: not stored, logged or returned.
- Rate limits: login 5/min per IP and 10/hour per email; register 5/hour per IP.
- Password change and deletion require the current password (re-authentication).
- `Origin` check plus `SameSite` for CSRF.
- Known limit: the in-memory limiter is per process. With several servers,
  move it to Redis.

## 8. Alternatives

| Option | Trade-off |
| --- | --- |
| JWT access + refresh tokens | Stateless and scales without a DB lookup, but you can't revoke a JWT before it expires without a deny-list, and storing it in `localStorage` exposes it to XSS |
| bcrypt | Still acceptable; Argon2id adds memory-hardness and is the current OWASP first choice |
| OAuth "Sign in with Google" | Great UX; adds an external dependency. It could sit alongside this later |
| Email verification / reset | Needs an email provider; left out of scope on purpose |

## 9. Interview questions

**Q: Hashing vs encryption?** Hashing is one-way (verification); encryption is
reversible with a key (confidentiality).

**Q: What is a salt? A pepper?** A salt is random, per password, and stored with
the hash, so identical passwords give different hashes. A pepper is a secret kept
outside the DB and applied to every hash.

**Q: Why not SHA-256 for passwords?** It is fast, so GPUs can try billions of
guesses per second. Password hashes must be slow and ideally memory-hard.

**Q: Sessions vs JWT?** Sessions are server state, easy to revoke, and cost a
DB lookup per request. JWTs are self-contained and stateless, but hard to
revoke and often stored insecurely.

**Q: What is CSRF and how do you prevent it?** Another site makes the victim's
browser send an authenticated request. Defences: SameSite cookies, Origin /
`Sec-Fetch-Site` checks, CSRF tokens.

**Q: What is XSS and why does `HttpOnly` help?** Injected script running in your
page. `HttpOnly` stops it reading the session cookie (though it could still
make requests while the page is open).

**Q: Authentication vs authorization?** Who you are vs what you are allowed to do.

**Q: How do you prevent brute-force attacks?** Rate limits per IP and per
account, slow hashing, and optionally lockouts or CAPTCHAs.
