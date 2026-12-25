# Placement Intelligence Portal

[![CI](https://github.com/naveenvashist27/placement-portal/actions/workflows/ci.yml/badge.svg)](https://github.com/naveenvashist27/placement-portal/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688)
![React](https://img.shields.io/badge/React-19-61dafb)

**Live:** https://iips-placement-portal.vercel.app (campus-only: the API only answers requests from inside the IIPS DAVV campus)

A full-stack placement management system for IIPS DAVV, Indore. Students get one place for company history,
verified interview questions, peer interview experiences, drive registrations and their resume. The Placement
Cell (PCELL) gets an admin console to run drives, approve students and moderate content, and the Training &
Placement Officer (TPO) supervises staff through an audit trail. The backend is an async FastAPI service on
PostgreSQL with role-based access control, an Alembic-managed schema and 80+ integration tests running against
a real database in CI.

## Contents

- [The problem](#the-problem)
- [Screenshots](#screenshots)
- [Features](#features)
- [AI Placement Assistant](#ai-placement-assistant)
- [Architecture](#architecture)
- [Technical highlights](#technical-highlights)
- [Quick start](#quick-start)
- [Testing](#testing)
- [Deployment](#deployment)
- [Limitations](#limitations)
- [Future improvements](#future-improvements)

## The problem

A placement season involves three groups who need different things from the same records. Students need
one trustworthy place to see which companies visited before, what they asked, which drives are open and
whether they are eligible. The Placement Cell needs to run drives, approve students and moderate what
students submit. The TPO needs to see what staff did. This portal keeps all of that in one database, with
each role seeing only what it should.

## Screenshots

<!-- TODO: add PNGs to docs/screenshots/ and uncomment the lines below. -->
<!--
| Student dashboard | Company detail | PCELL analytics |
|---|---|---|
| ![Student dashboard](docs/screenshots/student-dashboard.png) | ![Company detail](docs/screenshots/company-detail.png) | ![Analytics](docs/screenshots/analytics.png) |
-->

_Screenshots are coming soon. They will live in [`docs/screenshots/`](docs/screenshots/)._

## Features

### Students
- **Google sign-in with approval:** the first sign-in asks for roll number, course and batch and creates a join
  request. Once PCELL approves it, Google sign-in goes straight into the portal.
- **Company history by year:** visits, roles, required skills and outcomes.
- **Interview question bank:** canonical, PCELL-verified questions per company, role and round. Students can
  submit questions; contributors are never shown to other students.
- **Interview experiences:** round-by-round write-ups, published after moderation.
- **Drive registrations:** forms with deadlines and eligibility rules (CGPA, 10th/12th %, ATKT, course, batch,
  passing year), checked against the student's profile when they apply. Application status runs from applied
  through shortlisted and interview scheduled to selected or rejected.
- **Resume upload:** PDF validation (type, size, page count), text extraction and skill tagging.
- **Dashboard and global search:** nearest deadlines first, plus search across companies, questions, topics,
  skills and events.

### Placement Cell (PCELL)
- Approve or reject student join requests and browse the student directory. Staff can open student resumes; other
  students cannot.
- Manage companies, visit years, roles, events and registration forms, and move applicants through the pipeline.
- Review submitted questions: verify, merge duplicates or request corrections. Moderate experiences.
- Record placements and view analytics (dashboard, by company and by year) computed from stored records only.

### TPO
- Everything PCELL can do, plus create and manage PCELL member accounts.
- **Audit log** of staff actions (who did what, to which record, when).

## AI Placement Assistant

Students can ask questions in plain language ("Which drives close this week?", "Am I eligible for this
role?") from a chat widget. Answers come only from the portal's own data, with clickable sources.

```
Student chat widget ──POST /api/assistant/chat──▶ assistant (JWT + campus pass + 30 req / 5 min)
                                                     │
                       LLM tool calling (when an API key is set) or a rule-based intent router
                                                     │
              read-only tools scoped to the student ─┴─▶ PostgreSQL (existing tables)
   search_companies · open_applications · upcoming_deadlines · my_applications · check_eligibility
   my_profile · placement_stats · recent_announcements · search_knowledge (retrieval)
```

- **Grounded answers (RAG).** `search_knowledge` retrieves passages from company profiles, role eligibility,
  published notices and approved interview experiences, ranked by term overlap plus fuzzy matching. The model
  is told to answer only from tool results and to say there is no record otherwise. Every answer returns its
  `sources`.
- **Works without an LLM.** With no API key, or if the LLM call fails, a rule-based intent router calls the
  same tools and returns a templated answer.
- **Privacy by construction.** Tools filter on the signed-in student, statistics are aggregates only,
  interview experiences are searched without author fields, and tool arguments are whitelisted and
  length-capped, so the model cannot request another user's data.
- **Tested:** 7 unit tests cover intent routing, retrieval ranking, unknown-tool rejection and argument
  stripping (`backend/tests/test_assistant_unit.py`). Design notes are in
  [`docs/AI_ASSISTANT_AND_AUDIT.md`](docs/AI_ASSISTANT_AND_AUDIT.md).

Code: [`backend/app/ai/`](backend/app/ai/) and
[`frontend/src/components/AssistantWidget.jsx`](frontend/src/components/AssistantWidget.jsx).

## Architecture

```mermaid
flowchart LR
    subgraph Client
        SPA["React 19 SPA<br/>Vite + Tailwind<br/>(Vercel)"]
    end

    subgraph API["FastAPI (async)"]
        MW["Campus-pass middleware<br/>+ CORS"]
        AUTH["Auth: JWT, Google ID token,<br/>rate limiting"]
        RBAC["RBAC dependencies<br/>STUDENT / PCELL / TPO"]
        ROUTES["Routers: companies, questions,<br/>experiences, events, resumes,<br/>placements, analytics, audit"]
        SVC["Services: duplicate detection,<br/>eligibility, resume extraction,<br/>audit writer"]
    end

    DB[("PostgreSQL<br/>SQLAlchemy 2 async + asyncpg<br/>Alembic migrations")]
    STORE[("File storage<br/>Supabase Storage or local disk")]
    GOOGLE["Google Identity"]

    SPA -- "HTTPS + Bearer JWT<br/>+ X-Campus-Pass" --> MW --> AUTH --> RBAC --> ROUTES --> SVC
    SVC --> DB
    ROUTES --> STORE
    AUTH -. "verify ID token" .-> GOOGLE
```

| Layer | Technology |
|-------|------------|
| Frontend | React 19, Vite, Tailwind CSS 4, React Router 7, Axios, Recharts, Lucide |
| Backend | FastAPI, SQLAlchemy 2 (async), asyncpg, Pydantic v2, Alembic, python-jose (JWT), bcrypt |
| Database | PostgreSQL 16 (Supabase in production) |
| Storage | Supabase Storage, or local `./uploads` in development |
| Tooling | pytest, ruff, oxlint, GitHub Actions, Docker Compose |

```
placement-portal/
├── backend/
│   ├── app/
│   │   ├── core/          # config, DB engine, security, geofence, rate limiter, Google auth
│   │   ├── dependencies/  # auth + role guards
│   │   ├── models/        # SQLAlchemy models
│   │   ├── routes/        # API routers
│   │   ├── schemas/       # Pydantic schemas
│   │   ├── services/      # duplicate detection, eligibility, audit
│   │   └── utils/         # resume extraction, skill dictionary, storage
│   ├── migrations/        # Alembic
│   ├── scripts/           # init_db, seed, create_tpo
│   ├── tests/             # pytest against a real Postgres
│   └── Dockerfile
├── frontend/              # React SPA (+ Dockerfile, nginx.conf)
├── .github/workflows/     # CI
└── docker-compose.yml     # db + api + web
```

## Technical highlights

- **Campus geofence pass.** The browser sends its location once to `/api/campus/check`. The API computes the
  haversine distance to the campus centre, allowing for the reported GPS accuracy up to a 100 m cap. If the
  device is inside the radius, the API issues a short-lived signed **campus pass** (a JWT, 15 minutes by
  default). An HTTP middleware rejects every other `/api/*` request without a valid pass. The server checks the
  pass on each request, so the restriction cannot be bypassed by editing frontend code. It can be turned off
  with `GEOFENCE_ENABLED=false`.
- **Fuzzy duplicate question detection.** Submitted questions are normalised (case, punctuation, whitespace,
  and leading verbs such as "explain", "describe" and "define" folded into "what is"). They are then compared
  with RapidFuzz `token_sort_ratio` against the verified questions for the same company, year and role. Scores
  of 88 or above are flagged `DUPLICATE` and linked to the canonical question, so reviewers merge rather than
  re-type. Because tokens are sorted before comparison, rephrasings like "Explain joins in SQL" and "What is
  SQL joins?" still match.
- **Resume skill extraction.** PyMuPDF extracts the text. Heuristics reject PDFs that are not resumes
  (certificates, mark sheets, invoices) or have no text. Skills are matched against a controlled dictionary with
  an alias table (`reactjs` → `react`, `cpp` → `c++`, `postgres` → `sql`) and stored as normalised `Skill` rows
  for search and analytics.
- **Rate limiting.** A sliding-window limiter, used as a FastAPI dependency, protects login (10 per 5 min),
  Google sign-in, forgot/reset password (5 and 10 per 15 min) and the campus check. Behind a proxy it reads the
  client IP from `X-Forwarded-For` only when `TRUST_PROXY_HEADERS=true`, so clients cannot spoof the header.
- **Audit log.** Staff actions write an `AuditLog` row. That covers PCELL account changes, question
  moderation, company, drive and placement edits, application status changes and registration exports. Each row
  records the actor, role, action, entity and details, and is written in the same transaction as the change. The TPO
  can page through it in the UI.
- **Secure file handling.** Uploads are never served as public static files. Resumes are streamed through an
  authenticated endpoint (owner or staff only) that refuses any path outside the upload root. Client filenames
  are reduced to a safe basename and prefixed with a UUID.
- **Safe production config.** With `ENVIRONMENT=production`, the API refuses to start while `SECRET_KEY` or
  `TPO_PASSWORD` still has the development default.

## Quick start

### Option A: Docker Compose (whole stack)

```bash
cp .env.example .env        # optional; compose supplies working local defaults
docker compose up --build
```

| Service | URL |
|---------|-----|
| Web app | http://localhost:5173 |
| API + Swagger docs | http://localhost:8000/docs |
| PostgreSQL | `localhost:5432` (postgres / postgres) |

The API container runs the migrations on startup. The geofence is off by default in compose (`GEOFENCE_ENABLED=false`)
so you can use the app from anywhere. Create the first TPO account and optional demo data:

```bash
docker compose exec api python -m scripts.create_tpo
docker compose exec api python -m scripts.seed
```

For Google sign-in, set `GOOGLE_CLIENT_ID` and `VITE_GOOGLE_CLIENT_ID` in `.env` before building (see
[Google setup](#google-setup-one-time)).

### Option B: Manual setup

**1. Database**

```bash
docker compose up -d db
```

**2. Backend** (Python 3.12, the version used in CI and Docker)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example ../.env           # Windows: copy ..\.env.example ..\.env
python -m scripts.init_db            # applies Alembic migrations
python -m scripts.seed               # optional demo data
uvicorn app.main:app --reload --port 8000
```

Run commands from `backend/`. `python -m scripts.*` puts `backend/` on the import path. Set
`GEOFENCE_ENABLED=false` in `.env` when you develop off campus.

**3. Frontend** (Node 20.19+ or 22+)

```bash
cd frontend
npm ci
# create frontend/.env containing:
#   VITE_API_BASE_URL=http://localhost:8000
#   VITE_GOOGLE_CLIENT_ID=<your Google client ID>
npm run dev
```

Open http://localhost:5173. On Windows, `start.bat` starts the database, API and dev server in separate windows.

### Database migrations

The schema is managed by Alembic (`backend/migrations/versions`). `python -m scripts.init_db` is the single
entry point:

- On an **empty database**, or one already under Alembic, it runs `alembic upgrade head`.
- On a database created by the **older `create_all` version** of this script (tables but no `alembic_version`
  table), it applies the old catch-up `ALTER`s once, then runs `alembic stamp head`, so future migrations apply
  normally.

After changing a model:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

### How people sign in

**Students (Google):** click "Continue with Google". The first time, they enter roll number, course and batch,
which sends a request to the placement cell. A PCELL member or the TPO approves it under **Student Requests**.
After that, the same Google sign-in goes straight into the portal. There is no separate sign-up.

**TPO / PCELL (email + password):** use "TPO / PCELL staff login" on the login page.

#### TPO login (create it once)

```bash
cd backend
python -m scripts.create_tpo                     # uses TPO_EMAIL / TPO_PASSWORD from .env
python -m scripts.create_tpo me@iips.edu.in 'MyStrongPass1' "My Name"   # or pass your own
```

Run the same command again any time to reset the TPO password. `.env.example` ships a **development-only**
default password for convenience. Set your own `TPO_PASSWORD` before deploying. With `ENVIRONMENT=production`,
the API will not start while the default is still in place.

#### Google setup (one time)

1. Google Cloud Console > APIs & Services > Credentials > Create OAuth client ID > **Web application**.
2. Add `http://localhost:5173` (and your deployed frontend URL) under **Authorized JavaScript origins**.
3. Put the client ID in the root `.env` as `GOOGLE_CLIENT_ID=...` and in `frontend/.env` as
   `VITE_GOOGLE_CLIENT_ID=...`.

#### Demo accounts (local only, after `python -m scripts.seed`)

| Role | Email |
|------|-------|
| Student | `student@college.demo` (password login works only for seeded accounts) |
| PCELL | `pcell@college.demo` |
| TPO | `tpo@college.demo` |

The seed script sets a shared demo password, defined in `backend/scripts/seed.py`. Never run the seed against
production.

## Testing

```bash
cd backend
pip install -r requirements-dev.txt
ruff check .
python -m pytest
```

The tests are integration tests that run through the real FastAPI app with `TestClient`. They use a separate
`placement_portal_test` database, which is created automatically, and never touch dev data. By default they
expect Postgres on `localhost:5432`, for example from `docker compose up -d db`. To use another server, set
`TEST_POSTGRES_URL`, for example `postgresql://postgres:postgres@localhost:55432`.

The tests cover RBAC, Google sign-in, PCELL account management, registrations and eligibility, resume access
control, the geofence pass, rate limiting, production config guards and upload filename sanitisation.

**CI** (`.github/workflows/ci.yml`) runs on every push and pull request:

| Job | Steps |
|-----|-------|
| Backend | ruff, `alembic upgrade head` + `alembic check` on an empty Postgres, pytest |
| Frontend | `npm ci`, oxlint, `vite build` |
| Docker | `docker compose build` (API and web images) |

## Deployment

| Part | Where | Settings |
|------|-------|----------|
| Frontend | Vercel | Root `frontend`, build `npm run build`, output `dist`. `vercel.json` handles SPA rewrites. Set `VITE_API_BASE_URL` and `VITE_GOOGLE_CLIENT_ID`. |
| Backend | Render / Railway | Start with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, or deploy `backend/Dockerfile`, which runs migrations then serves on `$PORT`. |
| DB / storage | Supabase | See the variables below. |

Production environment variables for the backend:

- `ENVIRONMENT=production`, plus a long random `SECRET_KEY` and a non-default `TPO_PASSWORD`
- `DATABASE_URL` / `DATABASE_URL_SYNC`: Supabase Postgres connection strings
- `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET`, `USE_LOCAL_STORAGE=false`
- `CORS_ORIGINS`: the deployed frontend URL
- `TRUST_PROXY_HEADERS=true` when running behind Render, Railway or nginx

For an existing production database that was created before Alembic was added, run `python -m scripts.init_db`
once. It detects the legacy schema and stamps it, so it does not try to recreate tables.

## Limitations

- **Single-instance rate limiting.** The limiter keeps its state in process memory, so it is per worker and
  resets on restart. Running several instances would need a shared store such as Redis.
- **Geofence is location-based.** Browser geolocation can be spoofed by a determined user. The pass stops casual
  off-campus access but is not strong authentication.
- **Password reset email is not wired up.** The reset link is written to the server log. Connecting an email
  provider is a TODO.
- **Rule-based skill extraction.** The dictionary and alias table find only skills they know about. There is no
  ML/NLP model, and resume-vs-role gap analysis is intentionally out of scope.
- **Analytics reflect stored records only.** Numbers are as complete as the placements PCELL records.
- **No frontend tests yet.** The frontend is checked only by lint and build in CI.
- **Large JS bundle.** The SPA ships as one chunk of about 800 kB. Route-level code splitting is a planned
  improvement.

## Future improvements

- **Vector retrieval** with pgvector behind the same `search_knowledge` interface, once the content grows
  past what lexical search handles well.
- **Shared rate-limit store** (Redis) so limits hold across several instances.
- **Email delivery** for password reset links.
- **Deadline reminders** from a scheduled job, with deduplicated notifications.
- **Richer drive data:** package, job type, location and schedule fields (an Alembic migration).
- **Student insights page** with charts for trending roles and frequent recruiters.
- **Frontend tests** and route-level code splitting to shrink the 800 kB bundle.

## API docs

With the backend running, open http://localhost:8000/docs (Swagger UI) or http://localhost:8000/redoc.
