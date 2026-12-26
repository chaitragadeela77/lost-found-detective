import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import type { Session, User } from '@supabase/supabase-js'
import { ApiError, fetchMyProfile, type UserProfile } from '@/lib/api'
import { isSupabaseConfigured, supabase } from '@/lib/supabase'

export interface AuthActionResult {
  ok: boolean
  error?: string
  needsEmailConfirmation?: boolean
}

interface AuthContextValue {
  configured: boolean
  loading: boolean
  session: Session | null
  user: User | null
  profile: UserProfile | null
  authError: string | null
  passwordRecovery: boolean
  signInWithEmail: (email: string, password: string) => Promise<AuthActionResult>
  signUpWithEmail: (email: string, password: string, fullName: string) => Promise<AuthActionResult>
  requestPasswordReset: (email: string) => Promise<AuthActionResult>
  updatePassword: (newPassword: string) => Promise<AuthActionResult>
  signOut: () => Promise<void>
  refreshProfile: () => Promise<void>
  clearAuthError: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function friendlyAuthError(message: string): string {
  const lower = message.toLowerCase()
  if (lower.includes('invalid login credentials')) {
    return 'Incorrect email or password. Please try again.'
  }
  if (lower.includes('email not confirmed')) {
    return 'Please confirm your email address using the link sent to your inbox before signing in.'
  }
  if (lower.includes('user already registered') || lower.includes('already exists')) {
    return 'An account with this email already exists. Try signing in or resetting your password.'
  }
  if (lower.includes('email rate limit') || lower.includes('over_email_send_rate_limit')) {
    return 'Email sending limit reached on Supabase. If you already registered, try signing in instead—or wait an hour / turn off "Confirm email" in Supabase during local testing.'
  }
  if (lower.includes('rate limit') || lower.includes('too many requests')) {
    return 'Too many attempts. Please wait a moment and try again.'
  }
  if (lower.includes('failed to fetch')) {
    return 'Could not reach the backend server. Make sure the backend is running on port 8000.'
  }
  return message
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState<boolean>(isSupabaseConfigured)
  const [session, setSession] = useState<Session | null>(null)
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [authError, setAuthError] = useState<string | null>(null)
  const [passwordRecovery, setPasswordRecovery] = useState(false)

  const loadProfile = useCallback(async (nextSession: Session | null): Promise<boolean> => {
    if (!nextSession?.access_token) {
      setProfile(null)
      return false
    }

    try {
      const verified = await fetchMyProfile(nextSession.access_token)
      setProfile(verified)
      setAuthError(null)
      return true
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Unable to load your profile.'
      // Only sign the user out if the server explicitly rejected the account (401/403)
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        if (supabase) await supabase.auth.signOut()
        setSession(null)
        setProfile(null)
      }
      setAuthError(friendlyAuthError(message))
      return false
    }
  }, [])

  useEffect(() => {
    if (!supabase) {
      setLoading(false)
      return
    }

    let active = true

    supabase.auth.getSession().then(async ({ data, error }) => {
      if (!active) return
      if (error) {
        setAuthError(friendlyAuthError(error.message))
        setLoading(false)
        return
      }
      setSession(data.session)
      if (data.session) {
        await loadProfile(data.session)
      }
      if (active) setLoading(false)
    })

    const {
      data: { subscription },
    } = supabase.auth.onAuthStateChange(async (event, nextSession) => {
      if (!active) return

      if (event === 'PASSWORD_RECOVERY') {
        setPasswordRecovery(true)
        setSession(nextSession)
        setLoading(false)
        return
      }

      if (event === 'SIGNED_OUT' || !nextSession) {
        setSession(null)
        setProfile(null)
        setPasswordRecovery(false)
        setLoading(false)
        return
      }

      setSession(nextSession)
      await loadProfile(nextSession)
      if (active) setLoading(false)
    })

    return () => {
      active = false
      subscription.unsubscribe()
    }
  }, [loadProfile])

  const signInWithEmail = useCallback(
    async (email: string, password: string): Promise<AuthActionResult> => {
      if (!supabase) {
        const error = 'Supabase is not configured. Check /frontend/.env.'
        setAuthError(error)
        return { ok: false, error }
      }
      setAuthError(null)
      const { data, error } = await supabase.auth.signInWithPassword({
        email: email.trim().toLowerCase(),
        password,
      })
      if (error) {
        const msg = friendlyAuthError(error.message)
        setAuthError(msg)
        return { ok: false, error: msg }
      }
      setSession(data.session)
      const ok = await loadProfile(data.session)
      if (!ok) {
        return { ok: false, error: 'Signed in, but could not load your profile from the backend.' }
      }
      return { ok: true }
    },
    [loadProfile],
  )

  const signUpWithEmail = useCallback(
    async (email: string, password: string, fullName: string): Promise<AuthActionResult> => {
      if (!supabase) {
        const error = 'Supabase is not configured. Check /frontend/.env.'
        setAuthError(error)
        return { ok: false, error }
      }
      setAuthError(null)
      const { data, error } = await supabase.auth.signUp({
        email: email.trim().toLowerCase(),
        password,
        options: {
          emailRedirectTo: `${window.location.origin}/login`,
          data: { full_name: fullName.trim() },
        },
      })
      if (error) {
        const msg = friendlyAuthError(error.message)
        setAuthError(msg)
        return { ok: false, error: msg }
      }
      if (!data.session) {
        return { ok: true, needsEmailConfirmation: true }
      }
      setSession(data.session)
      await loadProfile(data.session)
      return { ok: true, needsEmailConfirmation: false }
    },
    [loadProfile],
  )

  const requestPasswordReset = useCallback(async (email: string): Promise<AuthActionResult> => {
    if (!supabase) {
      const error = 'Supabase is not configured. Check /frontend/.env.'
      setAuthError(error)
      return { ok: false, error }
    }
    setAuthError(null)
    const { error } = await supabase.auth.resetPasswordForEmail(email.trim().toLowerCase(), {
      redirectTo: `${window.location.origin}/reset-password`,
    })
    if (error) {
      const msg = friendlyAuthError(error.message)
      setAuthError(msg)
      return { ok: false, error: msg }
    }
    return { ok: true }
  }, [])

  const updatePassword = useCallback(
    async (newPassword: string): Promise<AuthActionResult> => {
      if (!supabase) {
        const error = 'Supabase is not configured. Check /frontend/.env.'
        setAuthError(error)
        return { ok: false, error }
      }
      setAuthError(null)
      const { error } = await supabase.auth.updateUser({ password: newPassword })
      if (error) {
        const msg = friendlyAuthError(error.message)
        setAuthError(msg)
        return { ok: false, error: msg }
      }
      setPasswordRecovery(false)
      const { data: sessionData } = await supabase.auth.getSession()
      if (sessionData.session) {
        setSession(sessionData.session)
        await loadProfile(sessionData.session)
      }
      return { ok: true }
    },
    [loadProfile],
  )

  const signOut = useCallback(async () => {
    if (!supabase) return
    await supabase.auth.signOut()
    setSession(null)
    setProfile(null)
    setPasswordRecovery(false)
  }, [])

  const refreshProfile = useCallback(async () => {
    if (!session?.access_token) return
    await loadProfile(session)
  }, [session, loadProfile])

  const clearAuthError = useCallback(() => {
    setAuthError(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      configured: isSupabaseConfigured,
      loading,
      session,
      user: session?.user ?? null,
      profile,
      authError,
      passwordRecovery,
      signInWithEmail,
      signUpWithEmail,
      requestPasswordReset,
      updatePassword,
      signOut,
      refreshProfile,
      clearAuthError,
    }),
    [
      loading,
      session,
      profile,
      authError,
      passwordRecovery,
      signInWithEmail,
      signUpWithEmail,
      requestPasswordReset,
      updatePassword,
      signOut,
      refreshProfile,
      clearAuthError,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return ctx
}
