import { Link, useNavigate } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  MapPin,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  CardSkeleton,
  EmptyState,
  useToast,
} from '@/components/ui'
import { ITEM_CATEGORIES } from '@/config/campus'
import { useAuth } from '@/hooks/useAuth'
import { fetchMyMatches, runMatchingJobs, startClaim } from '@/lib/api'

export function MatchesPage() {
  const { session } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { toast } = useToast()

  const matchesQuery = useQuery({
    queryKey: ['my-matches'],
    queryFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return fetchMyMatches(session.access_token)
    },
    enabled: Boolean(session?.access_token),
  })

  const runJobsMutation = useMutation({
    mutationFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return runMatchingJobs(session.access_token)
    },
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ['my-matches'] })
      toast({
        variant: 'info',
        title:
          res.processed > 0
            ? `Checked ${res.processed} queued report(s)`
            : 'All reports are up to date',
      })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not refresh matches',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const claimMutation = useMutation({
    mutationFn: (matchId: string) => {
      if (!session?.access_token) throw new Error('Not signed in')
      return startClaim(session.access_token, matchId)
    },
    onSuccess: (claim) => {
      navigate(`/claims/${claim.id}`)
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not start claim',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const matches = matchesQuery.data?.matches ?? []
  const recentEvents = matchesQuery.data?.recent_events ?? []

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">Matches</h1>
          <p className="text-sm text-muted sm:text-base">
            Strong matches (≥ 75%) and possible matches (55–74%) with AI reasoning and timeline.
          </p>
        </div>

        <Button
          variant="secondary"
          size="sm"
          loading={runJobsMutation.isPending || matchesQuery.isFetching}
          leftIcon={<RefreshCw className="h-4 w-4" />}
          onClick={() => runJobsMutation.mutate()}
        >
          Check for matches
        </Button>
      </div>

      {matchesQuery.isPending ? (
        <div className="flex flex-col gap-4">
          <CardSkeleton />
          <CardSkeleton />
        </div>
      ) : matchesQuery.isError ? (
        <EmptyState
          icon={<Sparkles className="h-6 w-6" />}
          title="Could not load matches"
          description={
            matchesQuery.error instanceof Error
              ? matchesQuery.error.message
              : 'Make sure the API server is running.'
          }
          action={
            <Button variant="secondary" onClick={() => void matchesQuery.refetch()}>
              Retry
            </Button>
          }
        />
      ) : matches.length === 0 ? (
        <div className="flex flex-col gap-6">
          <EmptyState
            icon={<Sparkles className="h-6 w-6" />}
            title="No matches yet"
            description="Our detective agent watches for new campus reports and updates this page as soon as a likely match arrives."
            action={
              <Link to="/report?type=lost">
                <Button variant="primary">Report a lost item</Button>
              </Link>
            }
            secondaryAction={
              <Link to="/report?type=found">
                <Button variant="secondary">Report a found item</Button>
              </Link>
            }
          />

          {recentEvents.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>Agent timeline</CardTitle>
                <CardDescription>Recent steps completed on your reports.</CardDescription>
              </CardHeader>
              <CardContent>
                <ol className="flex flex-col gap-3 border-l border-border pl-4">
                  {recentEvents.map((ev) => (
                    <li key={ev.id} className="flex flex-col gap-0.5 text-sm">
                      <span className="text-xs font-semibold tracking-wide text-primary-text uppercase">
                        {ev.step}
                      </span>
                      <span className="text-ink">{ev.summary}</span>
                      <span className="text-xs text-muted">
                        {new Date(ev.created_at).toLocaleString()}
                      </span>
                    </li>
                  ))}
                </ol>
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          {matches.map((match) => {
            const pct = Math.round(match.score * 100)
            const isStrong = match.tier === 'match' || match.score >= 0.75
            const categoryLabel =
              ITEM_CATEGORIES.find((c) => c.value === match.counterpart.category)?.label ??
              match.counterpart.category

            return (
              <Card key={match.id} className="flex flex-col gap-4">
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={isStrong ? 'success' : 'warning'} dot>
                        {isStrong ? 'Match' : 'Possible match'} · {pct}%
                      </Badge>
                      <Badge variant="neutral">{categoryLabel}</Badge>
                    </div>
                    <span className="inline-flex items-center gap-1 text-xs text-muted">
                      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                      {new Date(match.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  <CardTitle className="mt-2">
                    Candidate for &ldquo;{match.my_item_title}&rdquo;
                  </CardTitle>
                  <CardDescription className="inline-flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{match.counterpart.place_name || 'Campus'}</span>
                  </CardDescription>
                </CardHeader>

                <CardContent className="mt-0 flex flex-col gap-4">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-[160px_1fr]">
                    {match.counterpart.preview_urls.length > 0 ? (
                      <img
                        src={match.counterpart.preview_urls[0]}
                        alt={`Blurred preview of ${categoryLabel}`}
                        className="h-32 w-full rounded-[var(--radius-control)] border border-border object-cover sm:w-40"
                      />
                    ) : (
                      <div className="flex h-32 items-center justify-center rounded-[var(--radius-control)] border border-border bg-surface-subtle text-xs text-muted">
                        No photo
                      </div>
                    )}

                    <div className="flex flex-col gap-3">
                      {match.reasons.length > 0 ? (
                        <div>
                          <p className="text-xs font-semibold tracking-wide text-muted uppercase">
                            Why it may match
                          </p>
                          <ul className="mt-1.5 flex flex-col gap-1">
                            {match.reasons.map((reason) => (
                              <li
                                key={reason}
                                className="inline-flex items-start gap-1.5 text-sm text-ink"
                              >
                                <CheckCircle2
                                  className="mt-0.5 h-4 w-4 shrink-0 text-success-text"
                                  aria-hidden="true"
                                />
                                <span>{reason}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}

                      {match.conflicts.length > 0 ? (
                        <div>
                          <p className="text-xs font-semibold tracking-wide text-muted uppercase">
                            Differences to check
                          </p>
                          <ul className="mt-1.5 flex flex-col gap-1">
                            {match.conflicts.map((conflict) => (
                              <li
                                key={conflict}
                                className="inline-flex items-start gap-1.5 text-sm text-muted"
                              >
                                <AlertCircle
                                  className="mt-0.5 h-4 w-4 shrink-0 text-warning-text"
                                  aria-hidden="true"
                                />
                                <span>{conflict}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : null}
                    </div>
                  </div>

                  {/* Agent timeline */}
                  {match.timeline.length > 0 ? (
                    <details className="rounded-[var(--radius-control)] border border-border bg-surface-subtle/50 p-3">
                      <summary className="cursor-pointer text-xs font-semibold text-ink">
                        Agent timeline ({match.timeline.length} steps)
                      </summary>
                      <ol className="mt-3 flex flex-col gap-2 border-l border-border pl-3">
                        {match.timeline.map((ev) => (
                          <li key={ev.id} className="flex flex-col gap-0.5 text-xs">
                            <span className="font-semibold text-primary-text uppercase">
                              {ev.step}
                            </span>
                            <span className="text-ink">{ev.summary}</span>
                          </li>
                        ))}
                      </ol>
                    </details>
                  ) : null}

                  {match.counterpart.kind === 'found' ? (
                    <div className="flex justify-end pt-1">
                      <Button
                        variant="primary"
                        loading={claimMutation.isPending && claimMutation.variables === match.id}
                        leftIcon={<ShieldCheck className="h-4 w-4" />}
                        onClick={() => claimMutation.mutate(match.id)}
                      >
                        This is mine
                      </Button>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
