import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Button, CardSkeleton, EmptyState } from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'

export function ProtectedRoute({ children }: { children: ReactNode }) {
  const { loading, session, profile, authError, refreshProfile, signOut } = useAuth()
  const location = useLocation()

  if (loading) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-4 py-8">
        <CardSkeleton />
        <CardSkeleton />
      </div>
    )
  }

  if (!session) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`)
    return <Navigate to={`/login?next=${next}`} replace />
  }

  if (!profile) {
    return (
      <div className="mx-auto w-full max-w-lg py-12">
        <EmptyState
          icon={<AlertTriangle className="h-6 w-6 text-warning-text" />}
          title="Signed in, but profile couldn't load"
          description={authError ?? 'Check that the backend API is running and try again.'}
          action={
            <Button leftIcon={<RefreshCw className="h-4 w-4" />} onClick={() => void refreshProfile()}>
              Retry
            </Button>
          }
          secondaryAction={
            <Button variant="secondary" onClick={() => void signOut()}>
              Sign out
            </Button>
          }
        />
      </div>
    )
  }

  return <>{children}</>
}
