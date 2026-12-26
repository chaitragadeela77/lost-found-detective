import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { AlertTriangle, CheckCircle2, Lock, Mail, ShieldCheck, User, UserPlus } from 'lucide-react'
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

const MIN_PASSWORD_LENGTH = 8

export function SignupPage() {
  const { configured, signUpWithEmail, clearAuthError } = useAuth()
  const navigate = useNavigate()

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [confirmedPending, setConfirmedPending] = useState(false)

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)
    clearAuthError()

    if (fullName.trim().length < 2) {
      setFormError('Please enter your full name (at least 2 characters).')
      return
    }
    if (!email.trim() || !email.includes('@')) {
      setFormError('Please enter a valid campus email address.')
      return
    }
    if (password.length < MIN_PASSWORD_LENGTH) {
      setFormError(`Password must be at least ${MIN_PASSWORD_LENGTH} characters long.`)
      return
    }
    if (password !== confirmPassword) {
      setFormError('Passwords do not match.')
      return
    }

    setSubmitting(true)
    const result = await signUpWithEmail(email, password, fullName)
    setSubmitting(false)

    if (!result.ok) {
      setFormError(result.error ?? 'Could not create your account.')
      return
    }

    if (result.needsEmailConfirmation) {
      setConfirmedPending(true)
    } else {
      navigate('/profile', { replace: true })
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-8">
      <Card padding="lg">
        <CardHeader>
          <Badge variant="primary" dot className="w-fit">
            Create Account
          </Badge>
          <CardTitle className="mt-3 text-2xl">Sign up</CardTitle>
          <CardDescription>
            Register with any valid email address to report items, view matches, and coordinate
            handovers.
          </CardDescription>
        </CardHeader>

        <CardContent className="flex flex-col gap-4">
          {confirmedPending ? (
            <div
              role="status"
              className="flex flex-col items-start gap-3 rounded-[var(--radius-control)] border border-success/30 bg-success-soft p-4 text-sm text-success-text"
            >
              <div className="flex items-center gap-2 font-semibold">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Check your email</span>
              </div>
              <p className="opacity-90">
                We sent a confirmation link to <span className="font-medium">{email}</span>. Please
                confirm your email address to activate your account, then sign in.
              </p>
              <Link to="/login" className="font-semibold underline">
                Go to Sign in
              </Link>
            </div>
          ) : (
            <>
              {formError ? (
                <div
                  role="alert"
                  className="flex items-start gap-3 rounded-[var(--radius-control)] border border-danger/30 bg-danger-soft p-3 text-sm text-danger-text"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <div className="flex-1">
                    <p className="font-medium">Sign-up failed</p>
                    <p className="mt-0.5 opacity-90">{formError}</p>
                  </div>
                </div>
              ) : null}

              <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
                <Input
                  label="Full name"
                  autoComplete="name"
                  placeholder="Alex Rivera"
                  leftIcon={<User className="h-4 w-4" />}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />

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
                  autoComplete="new-password"
                  placeholder="At least 8 characters"
                  leftIcon={<Lock className="h-4 w-4" />}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />

                <Input
                  label="Confirm password"
                  type="password"
                  autoComplete="new-password"
                  placeholder="Re-enter your password"
                  leftIcon={<Lock className="h-4 w-4" />}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />

                <Button
                  type="submit"
                  size="lg"
                  fullWidth
                  loading={submitting}
                  disabled={!configured}
                  leftIcon={<UserPlus className="h-4 w-4" />}
                >
                  Create account
                </Button>
              </form>

              <p className="text-center text-sm text-muted">
                Already have an account?{' '}
                <Link to="/login" className="font-medium text-primary-text hover:underline">
                  Sign in
                </Link>
              </p>

              <p className="flex items-center justify-center gap-1.5 text-xs text-muted">
                <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>You will need to confirm your email before signing in.</span>
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
