# Lost & Found Detective

AI-powered lost-and-found platform for a single college campus.

## Architecture

```mermaid
flowchart LR
  User["Campus User (Web / PWA)"] -->|"Publishable Key + Email/Password Auth"| SupaAuth["Supabase Auth & Realtime"]
  User -->|"HTTPS + Bearer JWT"| API["FastAPI Backend (/backend on Render)"]
  User -->|"Campus Places & Map"| Maps["Google Maps JS API"]

  API -->|"Secret Key (RLS-bypass)"| PG["Supabase Postgres + pgvector (HNSW)"]
  API -->|"Private Buckets"| Storage["Supabase Storage (originals + blurred previews)"]
  API -->|"Vision, Reasoning & 768-d Embeddings"| Gemini["Gemini API (gemini-3.8-flash / gemini-embedding-2)"]
  API -->|"Safe Email Digests"| Brevo["Brevo HTTP API"]
  Cron["GitHub Actions (every 10m)"] -->|"Bearer CRON_SECRET"| API
```

## Screenshots

- `docs/screenshots/home.png` — Home page with **"I lost something"** and **"I found something"** actions
- `docs/screenshots/report-wizard.png` — 4-step reporting wizard with AI pre-fill & campus map
- `docs/screenshots/matches.png` — Match score, AI reasons, and agent timeline
- `docs/screenshots/messages-handover.png` — Private realtime chat and 6-digit handover code
- `docs/screenshots/admin-dashboard.png` — Admin review queue, recovery metrics, and loss hotspots

## Local Setup

### 1. Supabase (`/supabase`)
Run all SQL migrations in `/supabase/migrations/` in numeric order (`001` through `007`), then seed your campus domain:
```sql
insert into public.allowed_domains (domain) values ('yourcollege.edu');
```

### 2. Backend (`/backend`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Run tests:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### 3. Frontend (`/frontend`)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run typecheck
npm run build
npm run dev
```

## Evaluation Results

Offline evaluation across the 30-item campus seed dataset (`backend/scripts/seed_data.py`, 15 lost × 15 found = 225 pairs including look-alikes) via `python -m scripts.eval_matching`:

| Metric | Value |
| --- | --- |
| Match / Possible Thresholds | `>= 0.75` / `>= 0.55` |
| True Positives (TP) | `10` |
| False Positives (FP) | `1` |
| False Negatives (FN) | `0` |
| True Negatives (TN) | `214` |
| **Precision** | **0.909** |
| **Recall** | **1.000** |
| **F1 Score** | **0.952** |

## Known Limitations

- **In-memory rate limiting:** `SlidingWindowRateLimiter` stores per-user request windows in process memory; scaling `/backend` to multiple worker processes would require moving rate-limit state to Redis or Postgres.
- **Offline eval lexical proxy:** `scripts/eval_matching.py` uses token overlap as a deterministic proxy when `GEMINI_API_KEY` is not present; live production matching uses 768-dimensional `gemini-embedding-2` vectors and `gemini-3.8-flash` re-checks.
- **Single-campus config:** Campus center, Places bounds, landmarks, and safe pickup desks are configured statically in `frontend/src/config/campus.ts` and `backend/app/handover_config.py`.
- **Live RLS test:** `test_user_a_cannot_read_user_b_private_data` skips automatically unless live `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, and `SUPABASE_SECRET_KEY` are provided in the environment.

---

## Production Deployment Guide (Click-by-Click)

### Step 1: Supabase
1. Create a project in [Supabase Dashboard](https://supabase.com/dashboard).
2. Open **SQL Editor** and run each file in `/supabase/migrations/` in order (`20261225000001` → `20261225000009`).
3. Go to **Project Settings → API Keys**:
   - Copy **Project URL** (`SUPABASE_URL` / `VITE_SUPABASE_URL`).
   - Copy **Publishable key** (`sb_publishable_...` → `VITE_SUPABASE_PUBLISHABLE_KEY`).
   - Copy **Secret key** (`sb_secret_...` → `SUPABASE_SECRET_KEY`, backend only).
4. Go to **Authentication → Sign In / Providers → Email**, make sure **Email** is enabled, and turn **Confirm email** **ON** for production (any valid email address is allowed; migration `009` removes the `allowed_domains` restriction).

### Step 2: Render (`/backend`)
1. Push this repository to GitHub.
2. In [Render Dashboard](https://dashboard.render.com/), click **New + → Blueprint** and select your repo (it reads [render.yaml](render.yaml) automatically with `rootDir: backend`, `startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT`, and `healthCheckPath: /health`).
3. Fill in the prompted environment variables:
   - `APP_ENV=production`
   - `LOG_LEVEL=INFO`
   - `CORS_ORIGINS=https://your-vercel-app.vercel.app` (update after Step 3)
   - `SUPABASE_URL`
   - `SUPABASE_SECRET_KEY`
   - `GEMINI_API_KEY`
   - `GEMINI_MODEL=gemini-3.8-flash`
   - `EMBED_MODEL=gemini-embedding-2`
   - `BREVO_API_KEY`
   - `BREVO_SENDER_EMAIL`
   - `BREVO_SENDER_NAME=Lost & Found Detective`
   - `CRON_SECRET` (generate a random 32+ character secret)
4. Deploy and copy your Render URL (e.g. `https://lost-and-found-detective-api.onrender.com`).

### Step 3: Vercel (`/frontend`)
1. In [Vercel Dashboard](https://vercel.com/new), click **Add New… → Project** and import your GitHub repo.
2. Set **Root Directory** to `frontend` (Framework Preset: `Vite`; [frontend/vercel.json](frontend/vercel.json) handles SPA rewrites).
3. Add Environment Variables:
   - `VITE_API_BASE_URL` = your Render URL from Step 2
   - `VITE_SUPABASE_URL` = your Supabase URL
   - `VITE_SUPABASE_PUBLISHABLE_KEY` = your `sb_publishable_...` key
   - `VITE_GOOGLE_MAPS_API_KEY` = your browser Google Maps API key
   - `VITE_GOOGLE_MAPS_MAP_ID` = your Google Maps Map ID (required for `AdvancedMarkerElement`)
4. Click **Deploy** and copy your production Vercel URL (`https://your-app.vercel.app`).
5. Return to **Render → Environment** and set `CORS_ORIGINS` strictly to `https://your-app.vercel.app` (no trailing slash).

### Step 4: Supabase Auth URLs
1. In Supabase Dashboard, go to **Authentication → URL Configuration**.
2. Set **Site URL** to `https://your-app.vercel.app`.
3. Under **Redirect URLs**, add (needed for email confirmation and `/reset-password` links):
   - `https://your-app.vercel.app/**`
   - `http://localhost:5173/**` (for local dev)

### Step 5: Google Maps API Key Restrictions
1. Open [Google Cloud Console → APIs & Services → Credentials](https://console.cloud.google.com/apis/credentials).
2. Enable **Maps JavaScript API** and **Places API (New)**.
3. Edit your browser API key:
   - **Application restrictions**: select **Websites (HTTP referrers)** and add `https://your-app.vercel.app/*` (and `http://localhost:5173/*` for dev).
   - **API restrictions**: restrict key to **Maps JavaScript API** and **Places API (New)**.

### Step 6: GitHub Actions 10-Minute Cron
1. In your GitHub repository, go to **Settings → Secrets and variables → Actions → New repository secret**.
2. Add:
   - `API_BASE_URL` = your Render URL (e.g. `https://lost-and-found-detective-api.onrender.com`)
   - `CRON_SECRET` = the exact same `CRON_SECRET` value configured in Render
3. Go to **Actions → Scheduled Maintenance Cron** and click **Run workflow** once to verify it returns HTTP 200.
