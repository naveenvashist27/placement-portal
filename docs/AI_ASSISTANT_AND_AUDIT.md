# AI Placement Assistant and audit (24 Dec 2026)

## 1. Audit summary

**Architecture.** FastAPI, async SQLAlchemy, Postgres (Supabase in production), Alembic. React 19, Vite and Tailwind on Vercel; the API runs on Render.
- Auth: JWT bearer tokens. TPO and PCELL sign in with a password, students and PCELL with Google. New accounts wait for approval.
- Roles are checked on the backend with `RequireStudent`, `RequirePcell` and `RequireTpo`.
- A campus geofence middleware guards every `/api/*` route.
- Data model: Company → CompanyYear (visit) → CompanyRole (+skills). Also RegistrationForm (structured eligibility JSON) → Registration (status, interview), Event, PlacementRecord (package), InterviewExperience/Question, Notification, AuditLog.

Notifications, eligibility checks, an application tracker, analytics and audit logs **already exist**. The new work builds on them.

**P0: fix before real use**
| # | Issue | Status |
|---|---|---|
| 1 | Students can edit their own CGPA, 10th/12th % and ATKT (`PUT /api/profile`), and eligibility is checked on those self-reported values. | **Open.** Needs a decision: PCELL verifies academic fields and they lock afterwards. |
| 2 | Company website and form links were rendered as raw `href`s. A `javascript:` link could steal a staff token from localStorage. | **Fixed:** http(s) only, on the backend and the frontend. |
| 3 | Demo seeding defaulted to on, with hardcoded `Demo@12345`. | **Fixed:** default is now off. Change the demo account passwords on the live database. |

**P1**
- Fixed: `registration_start` was never enforced.
- Fixed: "Analytics" appeared twice in the TPO menu (duplicate React key).
- Fixed: the student dashboard stayed on "Loading" forever if the feed request failed.
- Open: `GET /api/experiences/{id}` returns `student_id` and `review_note`, which breaks the anonymity the list endpoint gives.
- Open: experience rounds can be added after approval and are never reviewed.
- Open: no unique constraint on Registration(form_id, student_id), so concurrent requests can create duplicates.
- Open: the dashboard feed applies `limit(20)` before ordering.
- Open: AdminDashboard shows the oldest forms instead of upcoming ones.
- Open: several backend endpoints have no UI (edit/delete role and year, logo upload, question merge).
- Open: staff who hit a denied route land on the student dashboard.
- Open: many text fields have no `max_length`. `/api/search` does not escape `%` or `_`.
- Open: `PUT /api/stats/overview` lets PCELL override "placed" and "companies visited" counts with any number.

**Data gaps for the requested features.**
- `CompanyRole` has no package/CTC, job type, location or openings. Package exists only on placement records.
- There are no drive dates beyond the registration deadline (test, interview and result dates).
- There is no drive status (upcoming, ongoing, completed).
- Nothing sends deadline reminders, although the DEADLINE notification type exists.

## 2. What was built: AI Placement Assistant

```
Student UI (AssistantWidget, bottom-right; students only)
   │ POST /api/assistant/chat  {messages[-10]}   JWT + campus pass + rate limit 30/5 min
   ▼
app/ai/assistant.py
   ├─ ANTHROPIC_API_KEY set → Claude tool calling (loop ≤ AI_MAX_TOOL_ROUNDS);
   │                           system prompt: answer only from tool results, say "no record" otherwise
   └─ no key / API error     → rule-based intent router → same tools → templated answer
   ▼
app/ai/tools.py: read-only, scoped to the requesting user, each result returns `sources`
   search_companies · open_applications · upcoming_deadlines · my_applications · check_eligibility
   my_profile · placement_stats (aggregates only) · recent_announcements · search_knowledge (retrieval)
   ▼
PostgreSQL (existing tables, no schema change)
```

**Privacy rules in the tools.**
- Student tools filter on `user.id`.
- Statistics are counts and averages only.
- Interview experiences are searched without author fields.
- Draft forms and events are never returned.
- Tool arguments are whitelisted against each tool's schema and length-capped. The LLM cannot pass a `user_id`.

**Retrieval (RAG).** The retriever ranks passages by term overlap plus fuzzy matching (rapidfuzz, already a dependency). It searches company profiles, role eligibility and selection text, published notices, and approved experiences. No vector database was added: at one college's data volume, lexical search over live rows is accurate, always current and needs no extra infrastructure. When content grows to thousands of documents, the next step is pgvector on Supabase, behind the same `search_knowledge` interface.

**API**
- `GET /api/assistant/status` → `{mode: "llm" | "rules"}`
- `POST /api/assistant/chat` with body `{messages: [{role: "user" | "assistant", content}]}`. Limits: up to 20 messages, 2,000 characters each, and the last message must come from the user. Returns `{answer, sources: [{type, id, label, path}], tools_used, mode}`.

**Environment** (see `.env.example`)
- `ANTHROPIC_API_KEY` is optional; without it the assistant uses rules mode. Get a key at console.anthropic.com and set it on Render.
- `AI_MODEL` defaults to `claude-haiku-5-5`.
- `AI_MAX_TOOL_ROUNDS` defaults to 5.

**UI.**
- Floating 3D orb button that opens a glass panel.
- Suggested questions, typing indicator and session chat history.
- Expand/minimise; full screen on mobile.
- Clickable source chips on answers.
- Light and dark themes; reduced-motion support.
- Markdown is rendered as React nodes, never as raw HTML.

## 3. Testing
- `backend/tests/test_assistant_unit.py`: 7 tests covering intent routing, retrieval ranking, unknown-tool rejection and argument stripping. All pass.
- URL validators checked by hand: `javascript:` and `data:` links are rejected.
- The frontend builds.
- **Not yet run:** the tools against a live Postgres, and the full DB test suite. No local Postgres or Docker was available. Run `docker compose up db`, then `python -m pytest`.

## 4. Not done yet (remaining phases)
1. Verified academic fields (P0 #1).
2. Schema additions: role package/job type/location, and drive schedule dates and status (Alembic migration).
3. A deadline reminder job with deduplicated notifications, e.g. a Render cron calling an idempotent endpoint.
4. A student intelligence page with charts: trending roles, frequent visitors, recommendations.
5. Upgrades to TPO analytics and drive management.
6. The remaining P1 items above.
7. A broader UI redesign.
