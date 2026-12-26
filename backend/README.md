# Lost & Found Detective API

Python FastAPI backend deployed on Render.

## Environment Variables

Copy `.env.example` to `.env` and populate values:

- `APP_ENV`: `development` | `staging` | `production`
- `CORS_ORIGINS`: comma-separated allowed frontend origins
- `SUPABASE_URL`: your Supabase project URL
- `SUPABASE_SECRET_KEY`: server-only Supabase secret key (`sb_secret_...`). Never expose in `/frontend`.
- `GEMINI_API_KEY`: server-only Gemini API key. Never expose in `/frontend`.
- `GEMINI_MODEL`: defaults to `gemini-3.8-flash`
- `EMBED_MODEL`: defaults to `gemini-embedding-2`

## Endpoints

- `GET /health` — service health check and active model configuration (non-secret).

## Local Setup

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # PowerShell (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

## Tests

```bash
pytest
```
