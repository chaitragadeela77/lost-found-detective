import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { AlertTriangle, CheckCircle2, Lock } from 'lucide-react'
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

export function ResetPasswordPage() {
  const { configured, session, passwordRecovery, updatePassword } = useAuth()
  const navigate = useNavigate()

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [updated, setUpdated] = useState(false)

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)

    if (password.length < MIN_PASSWORD_LENGTH) {
      setFormError(`Password must be at least ${MIN_PASSWORD_LENGTH} characters long.`)
      return
    }
    if (password !== confirmPassword) {
      setFormError('Passwords do not match.')
      return
    }

    setSubmitting(true)
    const result = await updatePassword(password)
    setSubmitting(false)

    if (result.ok) {
      setUpdated(true)
    } else {
      setFormError(result.error ?? 'Could not update your password. The link may have expired.')
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-8">
      <Card padding="lg">
        <CardHeader>
          <Badge variant="primary" dot className="w-fit">
            New Password
          </Badge>
          <CardTitle className="mt-3 text-2xl">Set a new password</CardTitle>
          <CardDescription>
            Choose a strong password (at least 8 characters) for your campus account.
          </CardDescription>
        </CardHeader>

        <CardContent className="flex flex-col gap-4">
          {updated ? (
            <div
              role="status"
              className="flex flex-col items-start gap-3 rounded-[var(--radius-control)] border border-success/30 bg-success-soft p-4 text-sm text-success-text"
            >
              <div className="flex items-center gap-2 font-semibold">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Password updated</span>
              </div>
              <p className="opacity-90">Your password has been changed successfully.</p>
              <Button size="sm" variant="success" onClick={() => navigate('/profile', { replace: true })}>
                Continue to Profile
              </Button>
            </div>
          ) : !session && !passwordRecovery ? (
            <div
              role="status"
              className="flex flex-col items-start gap-3 rounded-[var(--radius-control)] border border-warning/30 bg-warning-soft p-4 text-sm text-warning-text"
            >
              <p>
                Open the password reset link from your email to set a new password, or request a
                new link below.
              </p>
              <Link to="/forgot-password" className="font-semibold underline">
                Request a reset link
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
                  label="New password"
                  type="password"
                  autoComplete="new-password"
                  placeholder="At least 8 characters"
                  leftIcon={<Lock className="h-4 w-4" />}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />

                <Input
                  label="Confirm new password"
                  type="password"
                  autoComplete="new-password"
                  placeholder="Re-enter your new password"
                  leftIcon={<Lock className="h-4 w-4" />}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />

                <Button type="submit" size="lg" fullWidth loading={submitting} disabled={!configured}>
                  Save new password
                </Button>
              </form>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
