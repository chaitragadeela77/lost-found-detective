import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, CheckCircle2, Mail } from 'lucide-react'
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

export function ForgotPasswordPage() {
  const { configured, requestPasswordReset, clearAuthError } = useAuth()
  const [email, setEmail] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [sent, setSent] = useState(false)

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)
    clearAuthError()

    if (!email.trim() || !email.includes('@')) {
      setFormError('Please enter the campus email address for your account.')
      return
    }

    setSubmitting(true)
    const result = await requestPasswordReset(email)
    setSubmitting(false)

    if (result.ok) {
      setSent(true)
    } else {
      setFormError(result.error ?? 'Could not send reset email.')
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-8">
      <Card padding="lg">
        <CardHeader>
          <Badge variant="primary" dot className="w-fit">
            Password Reset
          </Badge>
          <CardTitle className="mt-3 text-2xl">Forgot password?</CardTitle>
          <CardDescription>
            Enter your campus email and we&apos;ll send you a link to set a new password.
          </CardDescription>
        </CardHeader>

        <CardContent className="flex flex-col gap-4">
          {sent ? (
            <div
              role="status"
              className="flex flex-col items-start gap-3 rounded-[var(--radius-control)] border border-success/30 bg-success-soft p-4 text-sm text-success-text"
            >
              <div className="flex items-center gap-2 font-semibold">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Reset link sent</span>
              </div>
              <p className="opacity-90">
                If an account exists for <span className="font-medium">{email}</span>, a password
                reset link is on its way.
              </p>
              <Link to="/login" className="font-semibold underline">
                Back to Sign in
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
                  <p>{formError}</p>
                </div>
              ) : null}

              <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
                <Input
                  label="Campus email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@yourcollege.edu"
                  leftIcon={<Mail className="h-4 w-4" />}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />

                <Button type="submit" size="lg" fullWidth loading={submitting} disabled={!configured}>
                  Send reset link
                </Button>
              </form>

              <p className="text-center text-sm text-muted">
                Remembered it?{' '}
                <Link to="/login" className="font-medium text-primary-text hover:underline">
                  Back to Sign in
                </Link>
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
