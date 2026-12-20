# Feature 7 — Gemini tips and conversational assistant

## 1. Why

Numbers tell you what happened; a short tip tells you what to change. The
assistant lets users ask follow-ups ("did my home desk get better after I
recalibrated?") in plain language. Both must work per user, never see video,
and never expose the API key.

## 2. Flow

```
Tip  GET /recommendations[?setup_id=7]
     cached < 24 h? → return it
     else analytics.summary (+ best/worst setup line) → prompt → Gemini → cache → return
     no data / no key / Gemini error → friendly fallback text (not cached)

Chat POST /assistant/conversations/12/messages {"content": "Which issue happens most?"}
     load last 20 messages (ownership checked)
     tools = build_tools(user_id, tz)          ← closures that already know the user
     Gemini(system instruction, history, question, tools)
        ↳ model calls get_violation_breakdown(days=7) → our Python runs → result to model
     answer → save question + answer in one transaction → return both
```

## 3. Files

| File | Purpose |
| --- | --- |
| `app/ai/client.py` | One lazily created Gemini client; API starts fine without a key |
| `app/ai/recommendations.py` | Ported tip generator: same prompt and fallback, plus monitored time and setup context |
| `app/ai/tools.py` | Six read-only tools, built per request |
| `app/ai/assistant.py` | Conversation flow and system instruction |
| `app/repositories/conversations.py`, `recommendations.py` | Storage |
| `app/routers/ai.py` | `/recommendations` and `/assistant/conversations` routes |

## 4. Key ideas

**Function calling.** The model can't run code. It replies "call
`get_summary(days=30, setup_id=7)`", the SDK runs our Python function, sends
the result back, and the model writes the answer. The SDK builds each tool's
description from the function's name, type hints and docstring. Docstrings
are written for the model.

**Closures as a security boundary.** `build_tools(user_id, tz)` defines the
tool functions inside another function, so each one has the user id baked in.
The model-visible signature is `get_summary(days, setup_id)`: there is no
`user_id` parameter to fill in, so a prompt like "show user 5's data" has
nothing to work with. `setup_id` is still re-checked for ownership by the same
service code the API uses. A test confirms Bob's tools return "not found" for
Alice's setup.

**Prompt injection, contained.** User text (questions, setup names) goes into
the model's context, so assume it can steer the model. The defence is what
the model is allowed to do: read-only tools, scoped to one user, clamped
arguments (`days` snaps to 7/30/90/365, `bucket` comes from a whitelist dict,
no SQL from model output), and aggregate results only.

**Data minimisation.** Gemini sees counts, rates, setup names and the user's
questions, never frames, landmarks, per-event angles, emails or other users.

**Don't hold a DB connection during a network call.** Reads happen, the
connection is released, then Gemini is called, then a new transaction saves
the result. A slow AI response doesn't tie up database connections.

**Cost and abuse control.** 30 assistant messages per user per hour, 5 tip
refreshes per day, tips cached 24 hours per user and scope (all setups or one).
MySQL's NULL-safe `<=>` lets one query find both kinds of cached tip.

## 5. API

```
GET  /api/v1/recommendations?setup_id=7
→ {"content": "...", "generated_at": "...Z", "setup_id": 7, "source": "gemini", "cached": true}
     source is "gemini" | "fallback" | "no_data"
POST /api/v1/recommendations/refresh {"setup_id": 7}     → same shape, regenerated (429 after 5/day)

POST /api/v1/assistant/conversations                     → 201 {"id": 12, "title": "New conversation", ...}
POST /api/v1/assistant/conversations/12/messages {"content": "Which issue happens most?"}
→ 201 [{"role": "user", ...}, {"role": "model", "content": "Neck strain: 15 of 23 alerts this week..."}]
   503 assistant_not_configured | 502 assistant_unavailable | 429 rate_limited
GET  /api/v1/assistant/conversations/12                  → conversation + messages
DELETE /api/v1/assistant/conversations/12                → 204
```

## 6. SQL

```sql
-- Last 20 messages, returned oldest-first: sort DESC to take the newest, then re-sort
SELECT role, content FROM (
  SELECT id, role, content FROM assistant_messages
  WHERE conversation_id = %s AND user_id = %s ORDER BY id DESC LIMIT 20
) recent ORDER BY id;
```

## 7. Security

- API key only on the server, read from `.env`; the browser never talks to Gemini.
- Tools bound to the caller; no user-id parameter; ownership re-checked.
- Model output is rendered as plain text in the UI (no HTML), so a model
  tricked into producing `<script>` can't execute it.
- The system instruction forbids diagnosis; the app is ergonomic guidance only.
- The original `bucket` f-string-into-SQL pattern is gone: buckets go through a
  whitelist and Python bucketing.

## 8. Alternatives

| Option | Trade-off |
| --- | --- |
| Give the model a "run SQL" tool | Maximum flexibility; unacceptable risk (data leaks, injection, destructive queries) |
| Put all the user's data in the prompt | No tools needed; costly, leaks more than needed, and breaks with large histories |
| Retrieval (RAG) over documents | Good for knowledge bases; our data is structured, so typed tools fit better |
| Streaming responses | Nicer UX; more complex. Could be added with Server-Sent Events |

## 9. Interview questions

**Q: What is function/tool calling in LLMs?** The model outputs a structured
request to call a named function with arguments; your code executes it and
returns the result for the model to use.

**Q: What is prompt injection and how do you mitigate it?** Untrusted text that
steers the model. Mitigate by limiting capabilities (least privilege, read-only,
scoped tools), validating tool arguments, never executing model output as code
or SQL, and rendering output safely.

**Q: How do you keep an LLM feature multi-tenant safe?** Bind tools to the
authenticated principal server-side; never let the model pick the tenant.

**Q: How do you control LLM cost?** Caching, rate limits, smaller models,
trimming history and tool output.

**Q: What is a closure?** A function that captures variables from the scope
where it was defined. Here, each tool captures `user_id`.
