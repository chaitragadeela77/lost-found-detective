import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Calendar, Compass, MapPin } from 'lucide-react'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardSkeleton,
  EmptyState,
  Input,
  Select,
} from '@/components/ui'
import { ITEM_CATEGORIES, type ItemCategoryValue } from '@/config/campus'
import { useAuth } from '@/hooks/useAuth'
import { fetchBrowseItems } from '@/lib/api'

export function BrowsePage() {
  const { session } = useAuth()
  const [kind, setKind] = useState<'lost' | 'found' | ''>('')
  const [category, setCategory] = useState<ItemCategoryValue | ''>('')
  const [area, setArea] = useState('')
  const [dateFrom, setDateFrom] = useState('')

  const browseQuery = useQuery({
    queryKey: ['browse-items', kind, category, area, dateFrom],
    queryFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return fetchBrowseItems(session.access_token, {
        kind,
        category,
        area,
        date_from: dateFrom,
      })
    },
    enabled: Boolean(session?.access_token),
  })

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">Browse campus</h1>
        <p className="text-sm text-muted sm:text-base">
          For privacy, listings show only category, blurred preview, rough campus area, and date.
        </p>
      </div>

      {/* Filters */}
      <Card padding="sm" className="sm:p-6">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Select
            label="Type"
            value={kind}
            onChange={(e) => setKind(e.target.value as 'lost' | 'found' | '')}
            options={[
              { value: '', label: 'All reports' },
              { value: 'lost', label: 'Lost items' },
              { value: 'found', label: 'Found items' },
            ]}
          />
          <Select
            label="Category"
            value={category}
            onChange={(e) => setCategory(e.target.value as ItemCategoryValue | '')}
            options={[{ value: '', label: 'All categories' }, ...ITEM_CATEGORIES]}
          />
          <Input
            label="Rough area"
            placeholder="e.g. Library"
            value={area}
            onChange={(e) => setArea(e.target.value)}
          />
          <Input
            type="date"
            label="Reported since"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
        </div>
      </Card>

      {browseQuery.isPending ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <CardSkeleton />
          <CardSkeleton />
          <CardSkeleton />
        </div>
      ) : browseQuery.isError ? (
        <EmptyState
          icon={<Compass className="h-6 w-6" />}
          title="Could not load campus reports"
          description={
            browseQuery.error instanceof Error
              ? browseQuery.error.message
              : 'Please try again in a moment.'
          }
          action={
            <Button variant="secondary" onClick={() => void browseQuery.refetch()}>
              Retry
            </Button>
          }
        />
      ) : browseQuery.data.length === 0 ? (
        <EmptyState
          icon={<Compass className="h-6 w-6" />}
          title="No matching items found"
          description="Try clearing a filter or check back soon as new campus reports arrive."
          action={
            <Button
              variant="secondary"
              onClick={() => {
                setKind('')
                setCategory('')
                setArea('')
                setDateFrom('')
              }}
            >
              Clear filters
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {browseQuery.data.map((item) => {
            const categoryLabel =
              ITEM_CATEGORIES.find((c) => c.value === item.category)?.label ?? item.category
            const dateLabel = new Date(item.occurred_from ?? item.created_at).toLocaleDateString()

            return (
              <Card key={item.id} padding="sm" className="flex flex-col gap-3">
                <div className="relative aspect-[4/3] w-full overflow-hidden rounded-[var(--radius-control)] border border-border bg-surface-subtle">
                  {item.preview_urls.length > 0 ? (
                    <img
                      src={item.preview_urls[0]}
                      alt={`Blurred preview of ${categoryLabel}`}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center text-xs text-muted">
                      No photo provided
                    </div>
                  )}
                  <Badge
                    variant={item.kind === 'lost' ? 'primary' : 'success'}
                    className="absolute top-2 left-2"
                  >
                    {item.kind}
                  </Badge>
                </div>

                <CardContent className="mt-0 flex flex-col gap-2">
                  <p className="text-base font-semibold text-ink">{categoryLabel}</p>
                  <p className="inline-flex items-center gap-1.5 text-sm text-muted">
                    <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{item.place_name || 'Campus'}</span>
                  </p>
                  <p className="inline-flex items-center gap-1.5 text-xs text-muted">
                    <Calendar className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{dateLabel}</span>
                  </p>
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
