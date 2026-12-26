import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Ban,
  Calendar,
  CheckCircle2,
  Flag,
  KeyRound,
  MapPin,
  MessageSquare,
  Send,
  ShieldCheck,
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
  Modal,
  useToast,
} from '@/components/ui'
import { useAuth } from '@/hooks/useAuth'
import {
  cancelHandoverSession,
  confirmHandoverCode,
  fetchSessions,
  generateHandoverCode,
  proposeOrAcceptPickup,
  reportSessionUser,
  sendSessionMessage,
} from '@/lib/api'
import { cn } from '@/lib/cn'
import { supabase } from '@/lib/supabase'

export function MessagesPage() {
  const { session: authSession } = useAuth()
  const queryClient = useQueryClient()
  const { toast } = useToast()

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [messageText, setMessageText] = useState('')
  const [pickupPlace, setPickupPlace] = useState('')
  const [pickupTime, setPickupTime] = useState('')
  const [generatedCode, setGeneratedCode] = useState<{ code: string; expires_at: string } | null>(
    null,
  )
  const [finderCode, setFinderCode] = useState('')
  const [cancelOpen, setCancelOpen] = useState(false)
  const [reportOpen, setReportOpen] = useState(false)
  const [reportReason, setReportReason] = useState('')

  const sessionsQuery = useQuery({
    queryKey: ['sessions'],
    queryFn: () => {
      if (!authSession?.access_token) throw new Error('Not signed in')
      return fetchSessions(authSession.access_token)
    },
    enabled: Boolean(authSession?.access_token),
  })

  const sessions = sessionsQuery.data ?? []
  const activeSession = sessions.find((s) => s.id === selectedId) ?? sessions[0] ?? null

  useEffect(() => {
    if (activeSession) {
      setPickupPlace(activeSession.pickup_place || activeSession.suggested_pickup_place)
      setPickupTime(
        activeSession.pickup_time ? activeSession.pickup_time.slice(0, 16) : '',
      )
    }
  }, [activeSession?.id, activeSession?.pickup_place, activeSession?.pickup_time])

  // Subscribe to Supabase Realtime messages for the active session
  useEffect(() => {
    if (!supabase || !activeSession?.id) return

    const channel = supabase
      .channel(`messages:${activeSession.id}`)
      .on(
        'postgres_changes',
        {
          event: 'INSERT',
          schema: 'public',
          table: 'messages',
          filter: `session_id=eq.${activeSession.id}`,
        },
        () => {
          void queryClient.invalidateQueries({ queryKey: ['sessions'] })
        },
      )
      .subscribe()

    return () => {
      void supabase?.removeChannel(channel)
    }
  }, [activeSession?.id, queryClient])

  const sendMutation = useMutation({
    mutationFn: (body: string) => {
      if (!authSession?.access_token || !activeSession) throw new Error('No session')
      return sendSessionMessage(authSession.access_token, activeSession.id, body)
    },
    onSuccess: () => {
      setMessageText('')
      void queryClient.invalidateQueries({ queryKey: ['sessions'] })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Message not sent',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const pickupMutation = useMutation({
    mutationFn: (payload: { pickup_place?: string; pickup_time?: string; accept?: boolean }) => {
      if (!authSession?.access_token || !activeSession) throw new Error('No session')
      return proposeOrAcceptPickup(authSession.access_token, activeSession.id, payload)
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['sessions'] })
      toast({ variant: 'success', title: 'Pickup details updated' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not update pickup',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const codeMutation = useMutation({
    mutationFn: () => {
      if (!authSession?.access_token || !activeSession) throw new Error('No session')
      return generateHandoverCode(authSession.access_token, activeSession.id)
    },
    onSuccess: (res) => {
      setGeneratedCode(res)
      void queryClient.invalidateQueries({ queryKey: ['sessions'] })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not generate code',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const confirmMutation = useMutation({
    mutationFn: (code: string) => {
      if (!authSession?.access_token || !activeSession) throw new Error('No session')
      return confirmHandoverCode(authSession.access_token, activeSession.id, code)
    },
    onSuccess: () => {
      setFinderCode('')
      void queryClient.invalidateQueries({ queryKey: ['sessions'] })
      toast({
        variant: 'success',
        title: 'Handover confirmed',
        description: 'Both items have been marked returned and the session is closed.',
      })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Handover confirmation failed',
        description: err instanceof Error ? err.message : 'Please check the code and try again.',
      })
    },
  })

  const cancelMutation = useMutation({
    mutationFn: () => {
      if (!authSession?.access_token || !activeSession) throw new Error('No session')
      return cancelHandoverSession(authSession.access_token, activeSession.id)
    },
    onSuccess: () => {
      setCancelOpen(false)
      void queryClient.invalidateQueries({ queryKey: ['sessions'] })
      toast({ variant: 'info', title: 'Session cancelled' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not cancel session',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const reportMutation = useMutation({
    mutationFn: (reason: string) => {
      if (!authSession?.access_token || !activeSession) throw new Error('No session')
      return reportSessionUser(authSession.access_token, activeSession.id, reason)
    },
    onSuccess: () => {
      setReportOpen(false)
      setReportReason('')
      toast({
        variant: 'success',
        title: 'Report submitted',
        description: 'Campus admins will review this report.',
      })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not submit report',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const handleSend = (event: FormEvent) => {
    event.preventDefault()
    if (!messageText.trim()) return
    sendMutation.mutate(messageText.trim())
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">Messages</h1>
        <p className="text-sm text-muted sm:text-base">
          Private handover coordination. Phone numbers and emails are never shared.
        </p>
      </div>

      {sessionsQuery.isPending ? (
        <div className="flex flex-col gap-4">
          <CardSkeleton />
        </div>
      ) : sessionsQuery.isError ? (
        <EmptyState
          icon={<MessageSquare className="h-6 w-6" />}
          title="Could not load handover sessions"
          description={
            sessionsQuery.error instanceof Error ? sessionsQuery.error.message : 'Try again.'
          }
          action={
            <Button variant="secondary" onClick={() => void sessionsQuery.refetch()}>
              Retry
            </Button>
          }
        />
      ) : !activeSession ? (
        <EmptyState
          icon={<MessageSquare className="h-6 w-6" />}
          title="No conversations yet"
          description="Private handover chats open automatically once an ownership claim passes."
          action={
            <Link to="/matches">
              <Button variant="secondary">View matches</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[260px_1fr]">
          {/* Session selector */}
          <div className="flex flex-col gap-2">
            {sessions.map((sess) => (
              <button
                key={sess.id}
                type="button"
                onClick={() => {
                  setSelectedId(sess.id)
                  setGeneratedCode(null)
                }}
                className={cn(
                  'flex w-full cursor-pointer flex-col gap-1 rounded-[var(--radius-card)] border p-4 text-left transition-colors',
                  sess.id === activeSession.id
                    ? 'border-primary bg-primary-soft/50'
                    : 'border-border bg-surface hover:bg-surface-subtle',
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-ink truncate">{sess.item_title}</span>
                  <Badge variant={sess.status === 'completed' ? 'success' : sess.status === 'scheduled' ? 'primary' : 'neutral'}>
                    {sess.status}
                  </Badge>
                </div>
                <span className="text-xs text-muted">
                  With {sess.counterpart_label} · {sess.pickup_place}
                </span>
              </button>
            ))}
          </div>

          {/* Active handover workspace */}
          <div className="flex flex-col gap-4">
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle>{activeSession.item_title}</CardTitle>
                    <CardDescription>
                      Private session with {activeSession.counterpart_label} (you are the{' '}
                      {activeSession.my_role})
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      leftIcon={<Flag className="h-3.5 w-3.5" />}
                      onClick={() => setReportOpen(true)}
                    >
                      Report user
                    </Button>
                    {activeSession.status === 'scheduled' ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        leftIcon={<Ban className="h-3.5 w-3.5" />}
                        onClick={() => setCancelOpen(true)}
                      >
                        Cancel session
                      </Button>
                    ) : null}
                  </div>
                </div>
              </CardHeader>

              <CardContent className="flex flex-col gap-6">
                {/* Unblurred photo + suggested pickup point */}
                {activeSession.unblurred_photo_urls.length > 0 ? (
                  <div className="flex flex-col gap-2">
                    <span className="text-xs font-semibold tracking-wide text-muted uppercase">
                      Verified item photo (unblurred for handover)
                    </span>
                    <img
                      src={activeSession.unblurred_photo_urls[0]}
                      alt={activeSession.item_title}
                      className="h-48 w-full max-w-sm rounded-[var(--radius-control)] border border-border object-cover"
                    />
                  </div>
                ) : null}

                {/* Pickup proposal */}
                <div className="flex flex-col gap-3 rounded-[var(--radius-control)] border border-border bg-surface-subtle/50 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-ink">
                      <MapPin className="h-4 w-4 text-primary-text" aria-hidden="true" />
                      Suggested safe pickup: {activeSession.suggested_pickup_place}
                    </span>
                    {activeSession.pickup_accepted ? (
                      <Badge variant="success" icon={<CheckCircle2 className="h-3 w-3" />}>
                        Confirmed
                      </Badge>
                    ) : null}
                  </div>

                  {activeSession.status === 'scheduled' ? (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <Input
                        label="Pickup place"
                        value={pickupPlace}
                        onChange={(e) => setPickupPlace(e.target.value)}
                      />
                      <Input
                        type="datetime-local"
                        label="Meeting time"
                        value={pickupTime}
                        onChange={(e) => setPickupTime(e.target.value)}
                      />
                      <div className="flex flex-wrap gap-2 sm:col-span-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          leftIcon={<Calendar className="h-3.5 w-3.5" />}
                          loading={pickupMutation.isPending}
                          onClick={() => {
                            if (!pickupTime) return
                            pickupMutation.mutate({
                              pickup_place: pickupPlace,
                              pickup_time: new Date(pickupTime).toISOString(),
                            })
                          }}
                        >
                          Propose time
                        </Button>
                        {activeSession.pickup_time &&
                        !activeSession.pickup_accepted &&
                        !activeSession.pickup_proposed_by_me ? (
                          <Button
                            size="sm"
                            variant="success"
                            loading={pickupMutation.isPending}
                            onClick={() => pickupMutation.mutate({ accept: true })}
                          >
                            Accept proposed time
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  ) : null}
                </div>

                {/* 6-digit handover code */}
                {activeSession.status === 'scheduled' ? (
                  <div className="flex flex-col gap-3 rounded-[var(--radius-control)] border border-border p-4">
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-ink">
                      <KeyRound className="h-4 w-4 text-primary-text" aria-hidden="true" />
                      Handover confirmation
                    </span>

                    {activeSession.my_role === 'owner' ? (
                      <div className="flex flex-col gap-3">
                        <p className="text-xs text-muted">
                          When you meet and inspect the item, generate a 6-digit one-time code and
                          share it with the finder to complete the return.
                        </p>
                        {generatedCode ? (
                          <div className="flex items-center gap-3">
                            <span className="rounded-[var(--radius-control)] bg-primary-soft px-4 py-2 font-mono text-2xl font-bold tracking-widest text-primary-text">
                              {generatedCode.code}
                            </span>
                            <span className="text-xs text-muted">
                              Expires {new Date(generatedCode.expires_at).toLocaleTimeString()}
                            </span>
                          </div>
                        ) : null}
                        <div>
                          <Button
                            size="sm"
                            loading={codeMutation.isPending}
                            onClick={() => codeMutation.mutate()}
                          >
                            {generatedCode || activeSession.has_active_code
                              ? 'Generate new 6-digit code'
                              : 'Generate 6-digit handover code'}
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex flex-col gap-3">
                        <p className="text-xs text-muted">
                          Enter the 6-digit code shown by the owner at pickup to mark both items
                          returned.
                        </p>
                        <div className="flex flex-wrap items-end gap-3">
                          <div className="w-44">
                            <Input
                              label="6-digit code"
                              inputMode="numeric"
                              maxLength={6}
                              placeholder="000000"
                              value={finderCode}
                              onChange={(e) => setFinderCode(e.target.value.replace(/\D/g, ''))}
                            />
                          </div>
                          <Button
                            variant="success"
                            loading={confirmMutation.isPending}
                            disabled={finderCode.length !== 6}
                            leftIcon={<ShieldCheck className="h-4 w-4" />}
                            onClick={() => confirmMutation.mutate(finderCode)}
                          >
                            Confirm handover
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>
                ) : null}

                {/* Realtime chat */}
                <div className="flex flex-col gap-3">
                  <span className="text-sm font-semibold text-ink">Chat</span>
                  <div className="flex max-h-72 flex-col gap-2 overflow-y-auto rounded-[var(--radius-control)] border border-border bg-bg p-3">
                    {activeSession.messages.length === 0 ? (
                      <p className="py-6 text-center text-xs text-muted">
                        No messages yet. Say hello to coordinate a campus meetup.
                      </p>
                    ) : (
                      activeSession.messages.map((msg) => {
                        const isMine = msg.sender_role === activeSession.my_role
                        return (
                          <div
                            key={msg.id}
                            className={cn(
                              'flex max-w-[80%] flex-col gap-0.5 rounded-[var(--radius-control)] px-3 py-2 text-sm',
                              isMine
                                ? 'self-end bg-primary text-on-primary'
                                : 'self-start border border-border bg-surface text-ink',
                            )}
                          >
                            <span>{msg.body}</span>
                            <span
                              className={cn(
                                'text-[10px]',
                                isMine ? 'text-white/75' : 'text-muted',
                              )}
                            >
                              {msg.sender_role} · {new Date(msg.created_at).toLocaleTimeString()}
                            </span>
                          </div>
                        )
                      })
                    )}
                  </div>

                  {activeSession.status === 'scheduled' ? (
                    <form onSubmit={handleSend} className="flex items-center gap-2">
                      <Input
                        placeholder="Write a message..."
                        value={messageText}
                        onChange={(e) => setMessageText(e.target.value)}
                      />
                      <Button
                        type="submit"
                        loading={sendMutation.isPending}
                        leftIcon={<Send className="h-4 w-4" />}
                      >
                        Send
                      </Button>
                    </form>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {/* Cancel session modal */}
      <Modal
        open={cancelOpen}
        onClose={() => setCancelOpen(false)}
        title="Cancel this handover session?"
        description="The other participant will be notified and chat will be closed."
        footer={
          <>
            <Button variant="secondary" onClick={() => setCancelOpen(false)}>
              Keep session
            </Button>
            <Button
              variant="danger"
              loading={cancelMutation.isPending}
              onClick={() => cancelMutation.mutate()}
            >
              Cancel session
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted">
          Item: <span className="font-medium text-ink">{activeSession?.item_title}</span>
        </p>
      </Modal>

      {/* Report user modal */}
      <Modal
        open={reportOpen}
        onClose={() => setReportOpen(false)}
        title="Report user"
        description="Share what happened so campus administrators can review it."
        footer={
          <>
            <Button variant="secondary" onClick={() => setReportOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={reportReason.trim().length < 5}
              loading={reportMutation.isPending}
              onClick={() => reportMutation.mutate(reportReason.trim())}
            >
              Submit report
            </Button>
          </>
        }
      >
        <textarea
          rows={3}
          value={reportReason}
          onChange={(e) => setReportReason(e.target.value)}
          placeholder="Describe the issue (at least 5 characters)..."
          className="w-full rounded-[var(--radius-control)] border border-border-strong bg-surface px-3 py-2 text-sm text-ink"
        />
      </Modal>
    </div>
  )
}
