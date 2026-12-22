# Aegis-AI Frontend

React + TypeScript + Vite + Tailwind CSS v4 command-center UI connected to the Aegis-AI FastAPI backend and Supabase Auth.

## Setup

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

The dev server runs on `http://localhost:5173` (matching `FRONTEND_ORIGIN` on Render staging).

## Environment Variables (`frontend/.env.local`)

Only public client variables are used here:

- `VITE_API_BASE_URL` — FastAPI backend URL (defaults to `https://aegis-ai-8f65.onrender.com`)
- `VITE_SUPABASE_URL` — Supabase project URL (optional if signing in via JWT paste tab)
- `VITE_SUPABASE_ANON_KEY` — Supabase public anon key (optional if signing in via JWT paste tab)

Never place backend secrets in `frontend/`.

## Scripts

- `npm run dev` — start Vite dev server
- `npm run typecheck` — run `tsc --noEmit`
- `npm run build` — production build to `dist/`
- `npm run preview` — preview production build
