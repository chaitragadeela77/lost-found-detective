import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Award, LogOut, Moon, QrCode, RefreshCw, Shield, ShieldAlert, Sun } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Skeleton,
  useToast,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import { useTheme } from '@/hooks/useTheme'
import { fetchApiHealth, updateMyProfile } from '@/lib/api'

export function ProfilePage() {
  const { theme, setTheme } = useTheme()
  const { profile, session, signOut, refreshProfile } = useAuth()
  const { toast } = useToast()

  const [name, setName] = useState(profile?.name ?? '')
  const [department, setDepartment] = useState(profile?.department ?? '')
  const [nameError, setNameError] = useState<string | undefined>(undefined)

  useEffect(() => {
    if (profile) {
      setName(profile.name)
      setDepartment(profile.department)
    }
  }, [profile])

  const healthQuery = useQuery({
    queryKey: ['api-health'],
    queryFn: ({ signal }) => fetchApiHealth(signal),
    retry: 1,
    staleTime: 30_000,
  })

  const updateMutation = useMutation({
    mutationFn: async (payload: { name: string; department: string }) => {
      if (!session?.access_token) {
        throw new Error('Your session has expired. Please sign in again.')
      }
      return updateMyProfile(session.access_token, payload)
    },
    onSuccess: async () => {
      await refreshProfile()
      toast({
        variant: 'success',
        title: 'Profile updated',
        description: 'Your campus profile details have been saved.',
      })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not save profile',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmedName = name.trim()
    if (trimmedName.length < 1) {
      setNameError('Please enter your name.')
      return
    }
    setNameError(undefined)
    updateMutation.mutate({ name: trimmedName, department: department.trim() })
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-2">
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">Profile</h1>
          <p className="text-sm leading-relaxed text-muted sm:text-base">
            Manage your campus details, appearance, and account session.
          </p>
        </div>

        <Button
          variant="secondary"
          leftIcon={<LogOut className="h-4 w-4" />}
          onClick={() => void signOut()}
        >
          Sign out
        </Button>
      </div>

      {/* Account details */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CardTitle>Campus account</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              {profile?.helpful_finder_badge ? (
                <Badge variant="success" icon={<Award className="h-3 w-3" />}>
                  Helpful Finder · {profile.thank_you_points} pts
                </Badge>
              ) : (
                <Badge variant="neutral" icon={<Award className="h-3 w-3" />}>
                  {profile?.thank_you_points ?? 0} thank-you pts
                </Badge>
              )}
              <Badge
                variant={profile?.role === 'admin' ? 'primary' : 'success'}
                icon={<Shield className="h-3 w-3" />}
              >
                {profile?.role ?? 'student'}
              </Badge>
            </div>
          </div>
          <CardDescription>{profile?.email}</CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-4">
            <Input
              label="Full name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              error={nameError}
              required
            />

            <Input
              label="Department"
              placeholder="e.g. Computer Science"
              value={department}
              onChange={(event) => setDepartment(event.target.value)}
            />

            <div className="flex justify-end pt-2">
              <Button type="submit" loading={updateMutation.isPending}>
                Save changes
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Campus tools: Printable QR poster & Admin Console */}
      <Card>
        <CardHeader>
          <CardTitle>Campus tools</CardTitle>
          <CardDescription>Print a QR poster for your building or open admin moderation.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Link to="/poster">
            <Button variant="secondary" leftIcon={<QrCode className="h-4 w-4" />}>
              Printable QR poster
            </Button>
          </Link>
          {profile?.role === 'admin' ? (
            <Link to="/admin">
              <Button variant="primary" leftIcon={<ShieldAlert className="h-4 w-4" />}>
                Open Admin Console
              </Button>
            </Link>
          ) : null}
        </CardContent>
      </Card>

      {/* Appearance card */}
      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Choose a comfortable theme for your screen.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Button
            variant={theme === 'light' ? 'primary' : 'secondary'}
            leftIcon={<Sun className="h-4 w-4" />}
            aria-pressed={theme === 'light'}
            onClick={() => setTheme('light')}
          >
            Light mode
          </Button>
          <Button
            variant={theme === 'dark' ? 'primary' : 'secondary'}
            leftIcon={<Moon className="h-4 w-4" />}
            aria-pressed={theme === 'dark'}
            onClick={() => setTheme('dark')}
          >
            Dark mode
          </Button>
        </CardContent>
      </Card>

      {/* Live API status card */}
      <Card>
        <CardHeader className="flex-row items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <CardTitle>API connection</CardTitle>
            <CardDescription>Live check against GET /health on the FastAPI backend.</CardDescription>
          </div>
          <Button
            size="sm"
            variant="secondary"
            loading={healthQuery.isFetching}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            onClick={() => void healthQuery.refetch()}
          >
            Retry
          </Button>
        </CardHeader>
        <CardContent>
          {healthQuery.isPending ? (
            <div className="flex flex-col gap-2" role="status" aria-label="Checking API health">
              <Skeleton variant="text" className="w-32" />
              <Skeleton variant="text" className="w-56" />
            </div>
          ) : healthQuery.isError ? (
            <div className="flex flex-col items-start gap-2" role="alert">
              <Badge variant="warning" dot>
                Unreachable
              </Badge>
              <p className="text-sm text-muted">
                Could not reach the API. Start the backend server and retry.
              </p>
            </div>
          ) : (
            <div className="flex flex-col items-start gap-2">
              <Badge variant="success" dot>
                Connected · v{healthQuery.data.version}
              </Badge>
              <p className="text-sm text-muted">
                Environment:{' '}
                <span className="font-medium text-ink">{healthQuery.data.environment}</span>
              </p>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
