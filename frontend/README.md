# Lost & Found Detective Web

React + Vite + TypeScript + Tailwind CSS v4 + React Router + TanStack Query frontend (deploy target: Vercel).

## Environment Variables

Copy `.env.example` to `.env` and fill in values:

- `VITE_API_BASE_URL`: URL of the FastAPI backend (e.g. `http://localhost:8000`)
- `VITE_SUPABASE_URL`: your Supabase project URL
- `VITE_SUPABASE_PUBLISHABLE_KEY`: Supabase **publishable** key (`sb_publishable_...`). Never use legacy `anon` or `service_role` keys, and never place `SUPABASE_SECRET_KEY` or `GEMINI_API_KEY` in `/frontend`.
- `VITE_GOOGLE_MAPS_API_KEY`: browser-restricted Google Maps API key (used when campus maps are enabled)

## Scripts

- `npm run dev` — start local Vite dev server (`http://localhost:5173`)
- `npm run typecheck` — run strict TypeScript type-checking
- `npm run build` — build production bundle into `dist/`
- `npm run preview` — preview production build locally
