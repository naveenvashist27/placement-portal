# Placement Portal: frontend

React 19 single-page app for the IIPS Placement Intelligence Portal, built with Vite, Tailwind CSS 4,
React Router, Axios and Recharts. See the [root README](../README.md) for the full project.

## Run locally

```bash
npm ci
npm run dev        # http://localhost:5173
```

Create `frontend/.env` first:

```
VITE_API_BASE_URL=http://localhost:8000
VITE_GOOGLE_CLIENT_ID=<your Google OAuth web client ID>
```

## Scripts

| Command | What it does |
|---------|--------------|
| `npm run dev` | Vite dev server with hot reload |
| `npm run lint` | oxlint (also run in CI) |
| `npm run build` | Production build into `dist/` (also run in CI) |
| `npm run preview` | Serve the production build locally |

## Layout

```
src/
├── pages/        # one component per route (student, PCELL and TPO screens)
├── components/   # shared UI: campus gate, Google button, toasts, stats cards
├── layouts/      # authenticated shell with sidebar navigation
├── context/      # AuthContext (JWT + role)
├── routes/       # ProtectedRoute (role-based route guard)
└── services/     # Axios client and campus-pass helper
```

## Deployment

- **Vercel:** project root `frontend`, build `npm run build`, output `dist`. `vercel.json` rewrites every
  path to `index.html` for client-side routing.
- **Docker:** `Dockerfile` builds the app and serves it with unprivileged nginx on port 8080. Pass
  `VITE_API_BASE_URL` and `VITE_GOOGLE_CLIENT_ID` as build args, since Vite inlines them at build time.
