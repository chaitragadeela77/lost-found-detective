/**
 * Public frontend environment variables.
 *
 * Only non-secret values are allowed here.
 * The Supabase publishable key (`VITE_SUPABASE_PUBLISHABLE_KEY`) is safe to
 * ship to browsers only because database access is protected by RLS.
 */
export const env = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/+$/, ''),
  supabaseUrl: import.meta.env.VITE_SUPABASE_URL ?? '',
  supabasePublishableKey: import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? '',
  googleMapsApiKey: import.meta.env.VITE_GOOGLE_MAPS_API_KEY ?? '',
  googleMapsMapId: import.meta.env.VITE_GOOGLE_MAPS_MAP_ID ?? 'DEMO_MAP_ID',
} as const
