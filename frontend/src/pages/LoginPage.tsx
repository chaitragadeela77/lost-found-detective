import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { AlertTriangle, Lock, LogIn, Mail, ShieldCheck } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'

export function LoginPage() {
  const { configured, loading, session, profile, authError, signInWithEmail, clearAuthError } =
    useAuth()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const nextPath = searchParams.get('next')
  const safeNext = nextPath && nextPath.startsWith('/') ? nextPath : '/profile'

  useEffect(() => {
    if (!loading && session && profile) {
      navigate(safeNext, { replace: true })
    }
  }, [loading, session, profile, safeNext, navigate])

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)
    clearAuthError()

    if (!email.trim() || !email.includes('@')) {
      setFormError('Please enter a valid campus email address.')
      return
    }
    if (!password) {
      setFormError('Please enter your password.')
      return
    }

    setSubmitting(true)
    const result = await signInWithEmail(email, password)
    setSubmitting(false)

    if (result.ok) {
      navigate(safeNext, { replace: true })
    } else if (result.error) {
      setFormError(result.error)
    }
  }

  const displayError = formError ?? authError

  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-8">
      <Card padding="lg">
        <CardHeader>
          <Badge variant="primary" dot className="w-fit">
            Sign In
          </Badge>
          <CardTitle className="mt-3 text-2xl">Sign in</CardTitle>
          <CardDescription>
            Sign in with your email and password to report items, view matches, and coordinate
            handovers.
          </CardDescription>
        </CardHeader>

        <CardContent className="flex flex-col gap-4">
          {displayError ? (
            <div
              role="alert"
              className="flex items-start gap-3 rounded-[var(--radius-control)] border border-danger/30 bg-danger-soft p-3 text-sm text-danger-text"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div className="flex-1">
                <p className="font-medium">Could not sign in</p>
                <p className="mt-0.5 opacity-90">{displayError}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setFormError(null)
                  clearAuthError()
                }}
                className="cursor-pointer text-xs font-medium underline"
              >
                Dismiss
              </button>
            </div>
          ) : null}

          {!configured ? (
            <div
              role="status"
              className="rounded-[var(--radius-control)] border border-warning/30 bg-warning-soft p-3 text-sm text-warning-text"
            >
              Supabase environment variables are not set yet. Add{' '}
              <code className="font-mono text-xs">VITE_SUPABASE_URL</code> and{' '}
              <code className="font-mono text-xs">VITE_SUPABASE_PUBLISHABLE_KEY</code> to{' '}
              <code className="font-mono text-xs">/frontend/.env</code>.
            </div>
          ) : null}

          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <Input
              label="Email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              leftIcon={<Mail className="h-4 w-4" />}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />

            <Input
              label="Password"
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password"
              leftIcon={<Lock className="h-4 w-4" />}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            <div className="flex justify-end">
              <Link
                to="/forgot-password"
                className="text-xs font-medium text-primary-text hover:underline"
              >
                Forgot password?
              </Link>
            </div>

            <Button
              type="submit"
              size="lg"
              fullWidth
              loading={submitting || loading}
              disabled={!configured}
              leftIcon={<LogIn className="h-4 w-4" />}
            >
              Sign in
            </Button>
          </form>

          <p className="text-center text-sm text-muted">
            New here?{' '}
            <Link to="/signup" className="font-medium text-primary-text hover:underline">
              Create an account
            </Link>
          </p>

          <p className="flex items-center justify-center gap-1.5 text-xs text-muted">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Protected by email verification and server-side security.</span>
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
