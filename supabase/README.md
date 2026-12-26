# Supabase Migrations

All database schema changes for **Lost & Found Detective** live in `migrations/` as versioned SQL files.

## Rules

1. Never edit schema manually in the dashboard without committing a matching migration here.
2. Enable Row Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY;`) on every table.
3. Add explicit `GRANT` statements for the minimum required roles and operations.
4. Keep pgvector extension setup, policies, indexes, and storage policies in migrations.

## Directory Layout

- `migrations/`: timestamp-ordered SQL migrations (e.g. `20261225000001_initial_schema.sql`).
