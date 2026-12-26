import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Clock, ShieldAlert, ShieldCheck, XCircle } from 'lucide-react'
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
import { useAuth } from '@/hooks/useAuth'
import { fetchClaimState, submitClaimAnswers } from '@/lib/api'

export function ClaimPage() {
  const { claimId = '' } = useParams<{ claimId: string }>()
  const { session } = useAuth()
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)

  const claimQuery = useQuery({
    queryKey: ['claim', claimId],
    queryFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return fetchClaimState(session.access_token, claimId)
    },
    enabled: Boolean(session?.access_token && claimId),
  })

  useEffect(() => {
    if (claimQuery.data?.questions) {
      const initial: Record<string, string> = {}
      for (const q of claimQuery.data.questions) {
        initial[q.id] = ''
      }
      setAnswers(initial)
      setFormError(null)
    }
  }, [claimQuery.data?.questions])

  const submitMutation = useMutation({
    mutationFn: async (payload: Array<{ question_id: string; answer: string }>) => {
      if (!session?.access_token) throw new Error('Not signed in')
      return submitClaimAnswers(session.access_token, claimId, payload)
    },
    onSuccess: (nextState) => {
      queryClient.setQueryData(['claim', claimId], nextState)
      if (nextState.status === 'questioning') {
        toast({
          variant: 'warning',
          title: 'Please try these new questions',
          description: 'Answer each question in your own words.',
        })
      }
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Could not submit answers',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  if (claimQuery.isPending) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-4">
        <CardSkeleton />
      </div>
    )
  }

  if (claimQuery.isError || !claimQuery.data) {
    return (
      <div className="mx-auto w-full max-w-2xl">
        <EmptyState
          icon={<ShieldAlert className="h-6 w-6" />}
          title="Could not load verification"
          description={
            claimQuery.error instanceof Error ? claimQuery.error.message : 'Claim unavailable.'
          }
          action={
            <Button variant="secondary" onClick={() => void claimQuery.refetch()}>
              Retry
            </Button>
          }
        />
      </div>
    )
  }

  const claim = claimQuery.data

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const payload = claim.questions.map((q) => ({
      question_id: q.id,
      answer: (answers[q.id] ?? '').trim(),
    }))
    if (payload.some((item) => item.answer.length === 0)) {
      setFormError('Please answer all 3 verification questions before submitting.')
      return
    }
    setFormError(null)
    submitMutation.mutate(payload)
  }

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Badge variant="primary" dot>
          Ownership verification
        </Badge>
        <span className="text-xs text-muted">
          Attempt {Math.min(claim.attempts + (claim.status === 'questioning' ? 1 : 0), claim.max_attempts)} of{' '}
          {claim.max_attempts}
        </span>
      </div>

      {claim.status === 'questioning' ? (
        <Card padding="md" className="sm:p-8">
          <CardHeader>
            <CardTitle>Verify this item is yours</CardTitle>
            <CardDescription>{claim.message}</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-5">
              {claim.questions.map((q, idx) => (
                <Input
                  key={q.id}
                  label={`Question ${idx + 1}: ${q.question}`}
                  placeholder="Answer in your own words"
                  value={answers[q.id] ?? ''}
                  onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  required
                />
              ))}

              {formError ? (
                <p role="alert" className="text-sm text-danger-text">
                  {formError}
                </p>
              ) : null}

              <div className="flex items-center justify-between gap-3 pt-2">
                <Link to="/matches">
                  <Button variant="secondary">Back to matches</Button>
                </Link>
                <Button type="submit" loading={submitMutation.isPending}>
                  Submit answers
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {claim.status === 'passed' ? (
        <EmptyState
          icon={<CheckCircle2 className="h-6 w-6 text-success-text" />}
          title="Ownership verified"
          description={claim.message}
          action={
            <Link to="/messages">
              <Button variant="success" leftIcon={<ShieldCheck className="h-4 w-4" />}>
                Go to messages
              </Button>
            </Link>
          }
        />
      ) : null}

      {claim.status === 'review' ? (
        <EmptyState
          icon={<Clock className="h-6 w-6 text-warning-text" />}
          title="Sent for admin review"
          description={claim.message}
          action={
            <Link to="/matches">
              <Button variant="secondary">Back to matches</Button>
            </Link>
          }
        />
      ) : null}

      {claim.status === 'rejected' ? (
        <EmptyState
          icon={<XCircle className="h-6 w-6 text-danger-text" />}
          title="Verification unsuccessful"
          description={claim.message}
          action={
            <Link to="/matches">
              <Button variant="secondary">Back to matches</Button>
            </Link>
          }
        />
      ) : null}
    </div>
  )
}
