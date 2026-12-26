import { createClient } from '@supabase/supabase-js'
import type { SupabaseClient } from '@supabase/supabase-js'
import { env } from '@/lib/env'

/**
 * Browser Supabase client initialized strictly with the publishable key.
 * Never use legacy anon/service_role keys or secret keys in /frontend.
 */
export const isSupabaseConfigured = Boolean(env.supabaseUrl && env.supabasePublishableKey)

export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(env.supabaseUrl, env.supabasePublishableKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : null
