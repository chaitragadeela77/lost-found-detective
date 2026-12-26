import { useState } from 'react'
import { APIProvider, AdvancedMarker, Map, Pin } from '@vis.gl/react-google-maps'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Ban,
  CheckCircle2,
  ClipboardCheck,
  MapPin,
  ShieldAlert,
  Trash2,
  XCircle,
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
  Input,
  useToast,
} from '@/components/ui'
import { CAMPUS_CONFIG } from '@/config/campus'
import { useAuth } from '@/hooks/useAuth'
import {
  adminBlockUser,
  adminRemoveItem,
  decideAdminClaim,
  fetchAdminAuditLogs,
  fetchAdminClaims,
  fetchAdminDashboard,
  fetchAdminReports,
  resolveAdminReport,
} from '@/lib/api'
import { cn } from '@/lib/cn'
import { env } from '@/lib/env'

type AdminTab = 'dashboard' | 'claims' | 'reports' | 'audit'

export function AdminPage() {
  const { session, profile } = useAuth()
  const queryClient = useQueryClient()
  const { toast } = useToast()

  const [tab, setTab] = useState<AdminTab>('dashboard')
  const [notes, setNotes] = useState<Record<string, string>>({})

  const token = session?.access_token ?? ''
  const isAdmin = profile?.role === 'admin'

  const dashQuery = useQuery({
    queryKey: ['admin-dashboard'],
    queryFn: () => fetchAdminDashboard(token),
    enabled: Boolean(token && isAdmin),
  })

  const claimsQuery = useQuery({
    queryKey: ['admin-claims'],
    queryFn: () => fetchAdminClaims(token),
    enabled: Boolean(token && isAdmin),
  })

  const reportsQuery = useQuery({
    queryKey: ['admin-reports'],
    queryFn: () => fetchAdminReports(token),
    enabled: Boolean(token && isAdmin),
  })

  const auditQuery = useQuery({
    queryKey: ['admin-audit'],
    queryFn: () => fetchAdminAuditLogs(token),
    enabled: Boolean(token && isAdmin),
  })

  const invalidateAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ['admin-dashboard'] }),
      queryClient.invalidateQueries({ queryKey: ['admin-claims'] }),
      queryClient.invalidateQueries({ queryKey: ['admin-reports'] }),
      queryClient.invalidateQueries({ queryKey: ['admin-audit'] }),
    ])
  }

  const claimMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'approve' | 'reject' }) =>
      decideAdminClaim(token, id, decision, notes[id] ?? ''),
    onSuccess: async () => {
      await invalidateAll()
      toast({ variant: 'success', title: 'Claim decision recorded' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Action failed',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const reportMutation = useMutation({
    mutationFn: ({ id, statusVal }: { id: string; statusVal: 'resolved' | 'dismissed' }) =>
      resolveAdminReport(token, id, statusVal, notes[id] ?? ''),
    onSuccess: async () => {
      await invalidateAll()
      toast({ variant: 'success', title: 'Report updated' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not update report',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const blockMutation = useMutation({
    mutationFn: ({ userId, blocked, note }: { userId: string; blocked: boolean; note: string }) =>
      adminBlockUser(token, userId, blocked, note),
    onSuccess: async () => {
      await invalidateAll()
      toast({ variant: 'info', title: 'User status updated' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not update user',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const removeItemMutation = useMutation({
    mutationFn: ({ itemId, note }: { itemId: string; note: string }) =>
      adminRemoveItem(token, itemId, note),
    onSuccess: async () => {
      await invalidateAll()
      toast({ variant: 'info', title: 'Item removed from active listings' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not remove item',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  if (!isAdmin) {
    return (
      <div className="mx-auto w-full max-w-2xl py-8">
        <EmptyState
          icon={<ShieldAlert className="h-6 w-6 text-danger-text" />}
          title="Administrator access required"
          description="Only campus administrators can view the review queue, moderation tools, and analytics."
        />
      </div>
    )
  }

  const hasMapsKey = Boolean(env.googleMapsApiKey) && env.googleMapsApiKey !== 'replace_me'

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Badge variant="primary" dot>
            Admin Console
          </Badge>
          <h1 className="mt-2 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Campus Operations &amp; Review
          </h1>
        </div>
      </div>

      {/* Section tabs */}
      <div role="tablist" aria-label="Admin sections" className="flex flex-wrap gap-2">
        {(
          [
            ['dashboard', 'Dashboard'],
            ['claims', `Review queue (${claimsQuery.data?.length ?? 0})`],
            ['reports', `Reports (${reportsQuery.data?.filter((r) => r.status === 'open').length ?? 0})`],
            ['audit', 'Audit log'],
          ] as Array<[AdminTab, string]>
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={cn(
              'min-h-10 cursor-pointer rounded-[var(--radius-control)] border px-4 py-2 text-sm font-medium transition-colors',
              tab === key
                ? 'border-primary bg-primary text-on-primary'
                : 'border-border bg-surface text-muted hover:bg-surface-subtle hover:text-ink',
            )}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Dashboard */}
      {tab === 'dashboard' ? (
        dashQuery.isPending ? (
          <CardSkeleton />
        ) : dashQuery.data ? (
          <div className="flex flex-col gap-6">
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <Card>
                <CardDescription>Open items</CardDescription>
                <p className="mt-1 text-3xl font-bold text-ink">{dashQuery.data.open_items}</p>
              </Card>
              <Card>
                <CardDescription>Returned items</CardDescription>
                <p className="mt-1 text-3xl font-bold text-success-text">
                  {dashQuery.data.returned_items}
                </p>
              </Card>
              <Card>
                <CardDescription>Recovery rate</CardDescription>
                <p className="mt-1 text-3xl font-bold text-primary-text">
                  {Math.round(dashQuery.data.recovery_rate * 100)}%
                </p>
              </Card>
              <Card>
                <CardDescription>Median return time</CardDescription>
                <p className="mt-1 text-3xl font-bold text-ink">
                  {dashQuery.data.median_time_to_return_hours !== null
                    ? `${dashQuery.data.median_time_to_return_hours}h`
                    : '—'}
                </p>
              </Card>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Top categories</CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-2">
                  {dashQuery.data.top_categories.length === 0 ? (
                    <p className="text-sm text-muted">No items yet.</p>
                  ) : (
                    dashQuery.data.top_categories.map((c) => (
                      <div key={c.category} className="flex items-center justify-between text-sm">
                        <span className="font-medium text-ink capitalize">{c.category}</span>
                        <Badge variant="neutral">{c.count}</Badge>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Loss hotspots</CardTitle>
                  <CardDescription>Most frequent areas for lost-item reports.</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  {hasMapsKey && dashQuery.data.loss_hotspots.length > 0 ? (
                    <div className="h-56 w-full overflow-hidden rounded-[var(--radius-control)] border border-border">
                      <APIProvider apiKey={env.googleMapsApiKey}>
                        <Map
                          defaultCenter={CAMPUS_CONFIG.center}
                          defaultZoom={15}
                          mapId={env.googleMapsMapId}
                        >
                          {dashQuery.data.loss_hotspots.map((spot, idx) => (
                            <AdvancedMarker
                              key={`${spot.place_name}-${idx}`}
                              position={{ lat: spot.lat, lng: spot.lng }}
                              title={`${spot.place_name} (${spot.count})`}
                            >
                              <Pin background="#B91C1C" glyphColor="#FFFFFF" borderColor="#7F1D1D" />
                            </AdvancedMarker>
                          ))}
                        </Map>
                      </APIProvider>
                    </div>
                  ) : null}

                  {dashQuery.data.loss_hotspots.length === 0 ? (
                    <p className="text-sm text-muted">No pinned loss hotspots yet.</p>
                  ) : (
                    <ul className="flex flex-col gap-1.5 text-sm">
                      {dashQuery.data.loss_hotspots.map((spot, idx) => (
                        <li key={`${spot.place_name}-${idx}`} className="flex items-center justify-between">
                          <span className="inline-flex items-center gap-1.5 text-ink">
                            <MapPin className="h-3.5 w-3.5 text-danger-text" aria-hidden="true" />
                            {spot.place_name}
                          </span>
                          <Badge variant="danger">{spot.count}</Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>
        ) : null
      ) : null}

      {/* Review queue */}
      {tab === 'claims' ? (
        claimsQuery.isPending ? (
          <CardSkeleton />
        ) : !claimsQuery.data || claimsQuery.data.length === 0 ? (
          <EmptyState
            icon={<ClipboardCheck className="h-6 w-6" />}
            title="Review queue is clear"
            description="Claims needing admin approval will appear here."
          />
        ) : (
          <div className="flex flex-col gap-4">
            {claimsQuery.data.map((claim) => (
              <Card key={claim.id}>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle>{claim.item_title}</CardTitle>
                    <Badge variant="warning">
                      AI confidence: {Math.round(claim.confidence * 100)}%
                    </Badge>
                  </div>
                  <CardDescription>
                    Category: {claim.item_category} · Attempts: {claim.attempts}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  {claim.questions.map((q) => (
                    <div
                      key={q.id}
                      className="rounded-[var(--radius-control)] border border-border bg-surface-subtle/50 p-3 text-sm"
                    >
                      <p className="font-medium text-ink">{q.question}</p>
                      <p className="mt-1 text-xs text-muted">
                        Expected: <span className="text-ink">{q.expected_answer}</span>
                      </p>
                      <p className="mt-1 text-xs text-muted">
                        Claimant answered: <span className="text-ink">{q.user_answer ?? '—'}</span>
                      </p>
                    </div>
                  ))}

                  <Input
                    label="Decision note"
                    placeholder="Reason for approval or rejection..."
                    value={notes[claim.id] ?? ''}
                    onChange={(e) => setNotes((prev) => ({ ...prev, [claim.id]: e.target.value }))}
                  />

                  <div className="flex flex-wrap justify-end gap-2">
                    <Button
                      size="sm"
                      variant="danger"
                      leftIcon={<XCircle className="h-4 w-4" />}
                      loading={claimMutation.isPending}
                      onClick={() => claimMutation.mutate({ id: claim.id, decision: 'reject' })}
                    >
                      Reject
                    </Button>
                    <Button
                      size="sm"
                      variant="success"
                      leftIcon={<CheckCircle2 className="h-4 w-4" />}
                      loading={claimMutation.isPending}
                      onClick={() => claimMutation.mutate({ id: claim.id, decision: 'approve' })}
                    >
                      Approve &amp; open handover
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )
      ) : null}

      {/* Reports & Moderation */}
      {tab === 'reports' ? (
        reportsQuery.isPending ? (
          <CardSkeleton />
        ) : !reportsQuery.data || reportsQuery.data.length === 0 ? (
          <EmptyState
            icon={<ShieldAlert className="h-6 w-6" />}
            title="No abuse reports"
            description="User and item reports will appear here."
          />
        ) : (
          <div className="flex flex-col gap-4">
            {reportsQuery.data.map((rep) => (
              <Card key={rep.id}>
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-base capitalize">
                      {rep.target_type} report
                    </CardTitle>
                    <Badge variant={rep.status === 'open' ? 'danger' : 'neutral'}>
                      {rep.status}
                    </Badge>
                  </div>
                  <CardDescription>{rep.reason}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-3">
                  <Input
                    label="Moderation note"
                    value={notes[rep.id] ?? ''}
                    onChange={(e) => setNotes((prev) => ({ ...prev, [rep.id]: e.target.value }))}
                  />
                  <div className="flex flex-wrap justify-end gap-2">
                    {rep.target_type === 'user' ? (
                      <Button
                        size="sm"
                        variant="danger"
                        leftIcon={<Ban className="h-3.5 w-3.5" />}
                        onClick={() =>
                          blockMutation.mutate({
                            userId: rep.target_id,
                            blocked: true,
                            note: notes[rep.id] ?? 'Blocked from report',
                          })
                        }
                      >
                        Block user
                      </Button>
                    ) : null}
                    {rep.target_type === 'item' ? (
                      <Button
                        size="sm"
                        variant="danger"
                        leftIcon={<Trash2 className="h-3.5 w-3.5" />}
                        onClick={() =>
                          removeItemMutation.mutate({
                            itemId: rep.target_id,
                            note: notes[rep.id] ?? 'Removed from report',
                          })
                        }
                      >
                        Remove item
                      </Button>
                    ) : null}
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => reportMutation.mutate({ id: rep.id, statusVal: 'dismissed' })}
                    >
                      Dismiss
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => reportMutation.mutate({ id: rep.id, statusVal: 'resolved' })}
                    >
                      Mark resolved
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )
      ) : null}

      {/* Audit log */}
      {tab === 'audit' ? (
        <Card>
          <CardHeader>
            <CardTitle>Admin audit log</CardTitle>
            <CardDescription>All moderation and review decisions are recorded here.</CardDescription>
          </CardHeader>
          <CardContent>
            {!auditQuery.data || auditQuery.data.length === 0 ? (
              <p className="text-sm text-muted">No admin actions recorded yet.</p>
            ) : (
              <ul className="divide-y divide-border text-sm">
                {auditQuery.data.map((entry) => (
                  <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <div>
                      <span className="font-semibold text-ink">{entry.action}</span>{' '}
                      <span className="text-muted">
                        ({entry.target_type} {entry.target_id.slice(0, 8)})
                      </span>
                      {entry.note ? <p className="text-xs text-muted">{entry.note}</p> : null}
                    </div>
                    <span className="text-xs text-muted">
                      {new Date(entry.created_at).toLocaleString()}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
