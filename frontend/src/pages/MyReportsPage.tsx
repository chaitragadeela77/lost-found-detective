import { useState } from 'react'
import { Link } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, ClipboardList, Edit3, Lock, MapPin, PlusCircle } from 'lucide-react'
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
  Select,
  useToast,
} from '@/components/ui'
import { ITEM_CATEGORIES, type ItemCategoryValue } from '@/config/campus'
import { useAuth } from '@/hooks/useAuth'
import { fetchMyItems, updateMyItem, type MyItem } from '@/lib/api'

export function MyReportsPage() {
  const { session } = useAuth()
  const queryClient = useQueryClient()
  const { toast } = useToast()

  const [editing, setEditing] = useState<MyItem | null>(null)
  const [closing, setClosing] = useState<MyItem | null>(null)

  const [editTitle, setEditTitle] = useState('')
  const [editCategory, setEditCategory] = useState<ItemCategoryValue>('other')
  const [editPlace, setEditPlace] = useState('')
  const [editDescription, setEditDescription] = useState('')
  const [editSecret, setEditSecret] = useState('')

  const itemsQuery = useQuery({
    queryKey: ['my-items'],
    queryFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return fetchMyItems(session.access_token)
    },
    enabled: Boolean(session?.access_token),
  })

  const updateMutation = useMutation({
    mutationFn: async ({
      id,
      payload,
    }: {
      id: string
      payload: Parameters<typeof updateMyItem>[2]
    }) => {
      if (!session?.access_token) throw new Error('Not signed in')
      return updateMyItem(session.access_token, id, payload)
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['my-items'] })
      setEditing(null)
      setClosing(null)
      toast({ variant: 'success', title: 'Report updated' })
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Update failed',
        description: err instanceof Error ? err.message : 'Please try again.',
      })
    },
  })

  const openEditModal = (item: MyItem) => {
    setEditing(item)
    setEditTitle(item.title)
    setEditCategory(item.category)
    setEditPlace(item.place_name)
    setEditDescription(item.description)
    setEditSecret(item.secret_details)
  }

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">My reports</h1>
          <p className="text-sm text-muted sm:text-base">
            Edit details or close reports once an item is returned.
          </p>
        </div>
        <Link to="/report">
          <Button leftIcon={<PlusCircle className="h-4 w-4" />}>New report</Button>
        </Link>
      </div>

      {itemsQuery.isPending ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <CardSkeleton />
          <CardSkeleton />
        </div>
      ) : itemsQuery.isError ? (
        <EmptyState
          icon={<ClipboardList className="h-6 w-6" />}
          title="Could not load your reports"
          description={
            itemsQuery.error instanceof Error
              ? itemsQuery.error.message
              : 'Make sure the API server is running.'
          }
          action={
            <Button variant="secondary" onClick={() => void itemsQuery.refetch()}>
              Retry
            </Button>
          }
        />
      ) : itemsQuery.data.length === 0 ? (
        <EmptyState
          icon={<ClipboardList className="h-6 w-6" />}
          title="No reports yet"
          description="Items you report as lost or found will appear here."
          action={
            <Link to="/report?type=lost">
              <Button variant="primary">Report lost item</Button>
            </Link>
          }
          secondaryAction={
            <Link to="/report?type=found">
              <Button variant="secondary">Report found item</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {itemsQuery.data.map((item) => (
            <Card key={item.id} className="flex flex-col justify-between gap-4">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant={item.kind === 'lost' ? 'primary' : 'success'}>
                      {item.kind}
                    </Badge>
                    <Badge variant={item.status === 'closed' ? 'neutral' : 'warning'} dot>
                      {item.status}
                    </Badge>
                  </div>
                  <span className="text-xs text-muted">
                    {new Date(item.created_at).toLocaleDateString()}
                  </span>
                </div>
                <CardTitle className="mt-2">{item.title}</CardTitle>
                <CardDescription className="inline-flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>{item.place_name || 'Campus'}</span>
                </CardDescription>
              </CardHeader>

              <CardContent className="mt-0 flex flex-col gap-3">
                {item.preview_urls.length > 0 ? (
                  <img
                    src={item.preview_urls[0]}
                    alt={`Blurred preview for ${item.title}`}
                    className="h-36 w-full rounded-[var(--radius-control)] border border-border object-cover"
                  />
                ) : null}

                {item.secret_details ? (
                  <p className="inline-flex items-center gap-1.5 text-xs text-muted">
                    <Lock className="h-3.5 w-3.5 shrink-0 text-primary-text" aria-hidden="true" />
                    <span>Private verification notes saved</span>
                  </p>
                ) : null}

                <div className="flex flex-wrap justify-end gap-2 pt-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    leftIcon={<Edit3 className="h-3.5 w-3.5" />}
                    onClick={() => openEditModal(item)}
                  >
                    Edit
                  </Button>
                  {item.status !== 'closed' ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                      onClick={() => setClosing(item)}
                    >
                      Close
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Edit modal */}
      <Modal
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title="Edit report"
        footer={
          <>
            <Button variant="secondary" onClick={() => setEditing(null)}>
              Cancel
            </Button>
            <Button
              loading={updateMutation.isPending}
              onClick={() => {
                if (!editing) return
                updateMutation.mutate({
                  id: editing.id,
                  payload: {
                    title: editTitle.trim(),
                    category: editCategory,
                    place_name: editPlace.trim(),
                    description: editDescription.trim(),
                    secret_details: editSecret.trim(),
                  },
                })
              }}
            >
              Save changes
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <Input label="Title" value={editTitle} onChange={(e) => setEditTitle(e.target.value)} />
          <Select
            label="Category"
            options={[...ITEM_CATEGORIES]}
            value={editCategory}
            onChange={(e) => setEditCategory(e.target.value as ItemCategoryValue)}
          />
          <Input
            label="Campus area"
            value={editPlace}
            onChange={(e) => setEditPlace(e.target.value)}
          />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-description" className="text-sm font-medium text-ink">
              Description
            </label>
            <textarea
              id="edit-description"
              rows={2}
              value={editDescription}
              onChange={(e) => setEditDescription(e.target.value)}
              className="w-full rounded-[var(--radius-control)] border border-border-strong bg-surface px-3 py-2 text-sm text-ink"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="edit-secret" className="text-sm font-medium text-ink">
              Secret details (private)
            </label>
            <textarea
              id="edit-secret"
              rows={2}
              value={editSecret}
              onChange={(e) => setEditSecret(e.target.value)}
              className="w-full rounded-[var(--radius-control)] border border-border-strong bg-surface px-3 py-2 text-sm text-ink"
            />
          </div>
        </div>
      </Modal>

      {/* Close confirmation modal */}
      <Modal
        open={Boolean(closing)}
        onClose={() => setClosing(null)}
        title="Close this report?"
        description="Closed reports are removed from public browse results."
        footer={
          <>
            <Button variant="secondary" onClick={() => setClosing(null)}>
              Keep open
            </Button>
            <Button
              variant="danger"
              loading={updateMutation.isPending}
              onClick={() => {
                if (!closing) return
                updateMutation.mutate({ id: closing.id, payload: { status: 'closed' } })
              }}
            >
              Close report
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted">
          Report: <span className="font-medium text-ink">{closing?.title}</span>
        </p>
      </Modal>
    </div>
  )
}
