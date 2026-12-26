import { useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { useMutation } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  HandHeart,
  Lock,
  Search,
  Sparkles,
} from 'lucide-react'
import { CampusLocationPicker, type LocationValue } from '@/components/maps/CampusLocationPicker'
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  ImageUploader,
  Input,
  Select,
  useToast,
} from '@/components/ui'
import { ITEM_CATEGORIES, type ItemCategoryValue } from '@/config/campus'
import { useAuth } from '@/hooks/useAuth'
import { analyzeItemPhotos, createItemReport } from '@/lib/api'
import { cn } from '@/lib/cn'

type ReportKind = 'lost' | 'found'
type StepIndex = 0 | 1 | 2 | 3

const STEPS = [
  { id: 'photo', label: 'Photo' },
  { id: 'details', label: 'Details' },
  { id: 'where-when', label: 'Where & when' },
  { id: 'review', label: 'Review' },
] as const

function toIsoOrNull(localDateTime: string): string | null {
  if (!localDateTime) return null
  const parsed = new Date(localDateTime)
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString()
}

export function ReportPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const { session } = useAuth()
  const { toast } = useToast()

  const initialKind: ReportKind = searchParams.get('type') === 'found' ? 'found' : 'lost'
  const [kind, setKind] = useState<ReportKind>(initialKind)
  const [step, setStep] = useState<StepIndex>(0)

  // Step 1: Photos
  const [files, setFiles] = useState<File[]>([])
  const [photoError, setPhotoError] = useState<string | undefined>(undefined)
  const [aiPrefilled, setAiPrefilled] = useState(false)
  const [analyzePhase, setAnalyzePhase] = useState<'idle' | 'uploading' | 'analysing'>('idle')
  const analyzeAbortRef = useRef<AbortController | null>(null)
  const phaseTimerRef = useRef<number | null>(null)

  // Step 2: Details
  const [category, setCategory] = useState<ItemCategoryValue | ''>('')
  const [title, setTitle] = useState('')
  const [colour, setColour] = useState('')
  const [brand, setBrand] = useState('')
  const [description, setDescription] = useState('')
  const [secretDetails, setSecretDetails] = useState('')
  const [detailErrors, setDetailErrors] = useState<{ category?: string; title?: string }>({})

  // Step 3: Where and when
  const [location, setLocation] = useState<LocationValue>({
    lat: null,
    lng: null,
    placeName: '',
  })
  const [occurredFrom, setOccurredFrom] = useState('')
  const [occurredTo, setOccurredTo] = useState('')
  const [whereWhenErrors, setWhereWhenErrors] = useState<{
    placeName?: string
    occurredFrom?: string
    occurredTo?: string
  }>({})

  const isLost = kind === 'lost'

  const clearPhaseTimer = () => {
    if (phaseTimerRef.current !== null) {
      window.clearTimeout(phaseTimerRef.current)
      phaseTimerRef.current = null
    }
  }

  const analyzeMutation = useMutation({
    mutationFn: async (selectedFiles: File[]) => {
      if (!session?.access_token) throw new Error('Please sign in first.')
      const controller = new AbortController()
      analyzeAbortRef.current = controller
      setAnalyzePhase('uploading')
      clearPhaseTimer()
      phaseTimerRef.current = window.setTimeout(() => {
        setAnalyzePhase('analysing')
      }, 600)
      return analyzeItemPhotos(session.access_token, selectedFiles, controller.signal)
    },
    onSuccess: (suggestion) => {
      clearPhaseTimer()
      setAnalyzePhase('idle')
      analyzeAbortRef.current = null
      if (suggestion.ai_analyzed) {
        if (!category && suggestion.category) setCategory(suggestion.category)
        if (!title && suggestion.title) setTitle(suggestion.title)
        if (!colour && suggestion.colour) setColour(suggestion.colour)
        if (!brand && suggestion.brand) setBrand(suggestion.brand)
        if (!description && suggestion.distinctive_marks) {
          setDescription(suggestion.distinctive_marks)
        }
        setAiPrefilled(true)
        toast({
          variant: 'success',
          title: 'Details pre-filled from your photo',
          description: 'Review and edit anything before continuing.',
        })
      } else {
        toast({
          variant: 'warning',
          title: 'Auto-fill took too long',
          description: 'No problem—you can fill in the item details manually.',
        })
      }
      setStep(1)
    },
    onError: (err) => {
      clearPhaseTimer()
      setAnalyzePhase('idle')
      const aborted = err instanceof DOMException && err.name === 'AbortError'
      analyzeAbortRef.current = null
      if (aborted) return
      toast({
        variant: 'warning',
        title: 'Could not auto-fill from photo',
        description:
          err instanceof Error
            ? `${err.message} You can fill in the details manually.`
            : 'No problem—you can fill in the details manually.',
      })
      setStep(1)
    },
  })

  const handleSkipAnalyze = () => {
    clearPhaseTimer()
    setAnalyzePhase('idle')
    if (analyzeAbortRef.current) {
      analyzeAbortRef.current.abort()
      analyzeAbortRef.current = null
    }
    setStep(1)
  }

  const submitMutation = useMutation({
    mutationFn: async () => {
      if (!session?.access_token) throw new Error('Session expired. Please sign in again.')
      return createItemReport(
        session.access_token,
        {
          kind,
          category: (category || 'other') as ItemCategoryValue,
          title: title.trim(),
          description: description.trim(),
          colour: colour.trim(),
          brand: brand.trim(),
          secret_details: secretDetails.trim(),
          occurred_from: toIsoOrNull(occurredFrom),
          occurred_to: isLost ? toIsoOrNull(occurredTo) : null,
          lat: location.lat,
          lng: location.lng,
          place_name: location.placeName.trim(),
        },
        files,
      )
    },
    onSuccess: () => {
      toast({
        variant: 'success',
        title: isLost ? 'Lost report published' : 'Found report published',
        description: 'Blurred previews were created and a matching job has been queued.',
      })
      navigate('/my-reports')
    },
    onError: (err) => {
      toast({
        variant: 'danger',
        title: 'Submission failed',
        description: err instanceof Error ? err.message : 'Please check your input and try again.',
      })
    },
  })

  const handleKindChange = (next: ReportKind) => {
    setKind(next)
    setSearchParams({ type: next }, { replace: true })
    setPhotoError(undefined)
  }

  const handleStep1Continue = () => {
    if (!isLost && files.length === 0) {
      setPhotoError('At least one photo is required when reporting a found item.')
      return
    }
    setPhotoError(undefined)

    if (files.length > 0 && !aiPrefilled) {
      analyzeMutation.mutate(files)
    } else {
      setStep(1)
    }
  }

  const handleStep2Continue = () => {
    const next: { category?: string; title?: string } = {}
    if (!category) next.category = 'Please choose a category.'
    if (title.trim().length < 3) next.title = 'Enter a short item name (at least 3 characters).'
    setDetailErrors(next)
    if (Object.keys(next).length > 0) return
    setStep(2)
  }

  const handleStep3Continue = () => {
    const next: { placeName?: string; occurredFrom?: string; occurredTo?: string } = {}
    if (location.placeName.trim().length < 2) {
      next.placeName = 'Please select a campus landmark, pin, or enter the area.'
    }
    if (!occurredFrom) {
      next.occurredFrom = isLost
        ? 'Choose the earliest date and time it may have been lost.'
        : 'Choose when you found the item.'
    }
    if (isLost && occurredFrom && occurredTo && new Date(occurredFrom) > new Date(occurredTo)) {
      next.occurredTo = 'End of the time range must be after the start.'
    }
    setWhereWhenErrors(next)
    if (Object.keys(next).length > 0) return
    setStep(3)
  }

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6">
      <div className="flex flex-col gap-2">
        <Badge variant={isLost ? 'primary' : 'success'} dot className="w-fit">
          {isLost ? 'Report lost' : 'Report found'}
        </Badge>
        <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
          {isLost ? 'Report a lost item' : 'Report a found item'}
        </h1>
      </div>

      {/* Mode switcher */}
      <div
        role="group"
        aria-label="Report type"
        className="grid grid-cols-2 gap-2 rounded-[var(--radius-card)] border border-border bg-surface p-1 shadow-[var(--shadow-soft)]"
      >
        <button
          type="button"
          aria-pressed={isLost}
          onClick={() => handleKindChange('lost')}
          className={cn(
            'inline-flex min-h-10 cursor-pointer items-center justify-center gap-2 rounded-[var(--radius-control)] px-4 py-2 text-sm font-medium transition-colors',
            isLost
              ? 'bg-primary text-on-primary shadow-[var(--shadow-soft)]'
              : 'text-muted hover:bg-surface-subtle hover:text-ink',
          )}
        >
          <Search className="h-4 w-4" aria-hidden="true" />
          Report lost
        </button>
        <button
          type="button"
          aria-pressed={!isLost}
          onClick={() => handleKindChange('found')}
          className={cn(
            'inline-flex min-h-10 cursor-pointer items-center justify-center gap-2 rounded-[var(--radius-control)] px-4 py-2 text-sm font-medium transition-colors',
            !isLost
              ? 'bg-success text-on-success shadow-[var(--shadow-soft)]'
              : 'text-muted hover:bg-surface-subtle hover:text-ink',
          )}
        >
          <HandHeart className="h-4 w-4" aria-hidden="true" />
          Report found
        </button>
      </div>

      {/* 4-step progress indicator */}
      <nav aria-label="Report progress">
        <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {STEPS.map((item, idx) => {
            const completed = idx < step
            const current = idx === step
            return (
              <li
                key={item.id}
                className={cn(
                  'flex items-center gap-2 rounded-[var(--radius-control)] border px-3 py-2 text-xs font-medium',
                  current
                    ? 'border-primary bg-primary-soft text-primary-text'
                    : completed
                      ? 'border-success/30 bg-success-soft text-success-text'
                      : 'border-border bg-surface text-muted',
                )}
              >
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-surface text-[11px] font-semibold">
                  {completed ? <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" /> : idx + 1}
                </span>
                <span className="truncate">{item.label}</span>
              </li>
            )
          })}
        </ol>
      </nav>

      {/* Step 1: Photo */}
      {step === 0 ? (
        <Card padding="md" className="sm:p-8">
          <CardHeader>
            <CardTitle>Step 1: Photo</CardTitle>
            <CardDescription>
              {isLost
                ? 'Optional for lost items. If you have a photo, we compress it and strip GPS metadata before upload.'
                : 'Required for found items. We compress it, strip GPS metadata, and ask AI to pre-fill item details.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <ImageUploader
              files={files}
              onChange={(next) => {
                setFiles(next)
                setPhotoError(undefined)
                if (next.length === 0) setAiPrefilled(false)
              }}
              maxFiles={3}
              required={!isLost}
              error={photoError}
            />
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-wrap items-center gap-3">
                {analyzePhase !== 'idle' ? (
                  <p role="status" className="text-sm font-medium text-primary-text">
                    {analyzePhase === 'uploading' ? 'Uploading photo...' : 'Analysing...'}
                  </p>
                ) : null}
                {(files.length > 0 || analyzeMutation.isPending) ? (
                  <Button
                    type="button"
                    variant="secondary"
                    size="lg"
                    onClick={handleSkipAnalyze}
                  >
                    Skip and fill manually
                  </Button>
                ) : null}
              </div>

              <Button
                size="lg"
                variant={isLost ? 'primary' : 'success'}
                loading={analyzeMutation.isPending}
                rightIcon={<ArrowRight className="h-4 w-4" />}
                onClick={handleStep1Continue}
              >
                {analyzePhase === 'uploading'
                  ? 'Uploading photo...'
                  : analyzePhase === 'analysing'
                    ? 'Analysing...'
                    : files.length > 0 && !aiPrefilled
                      ? 'Analyze & continue'
                      : 'Continue'}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Step 2: Details */}
      {step === 1 ? (
        <Card padding="md" className="sm:p-8">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle>Step 2: Details</CardTitle>
              {aiPrefilled ? (
                <Badge variant="primary" icon={<Sparkles className="h-3 w-3" />}>
                  AI pre-filled · editable
                </Badge>
              ) : null}
            </div>
            <CardDescription>
              Check and adjust the details below so our matching engine has accurate attributes.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <Select
              label="Category"
              placeholder="Select a category"
              options={[...ITEM_CATEGORIES]}
              value={category}
              onChange={(e) => setCategory(e.target.value as ItemCategoryValue)}
              error={detailErrors.category}
              required
            />

            <Input
              label="Item title"
              placeholder="e.g. Navy Hydro Flask 32oz"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              error={detailErrors.title}
              required
            />

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Input
                label="Colour"
                placeholder="e.g. Navy blue"
                value={colour}
                onChange={(e) => setColour(e.target.value)}
              />
              <Input
                label="Brand"
                placeholder="e.g. Hydro Flask, Apple"
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label htmlFor="item-description" className="text-sm font-medium text-ink">
                Visible marks or description
              </label>
              <textarea
                id="item-description"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="General condition, case style, or visible features"
                className="w-full rounded-[var(--radius-control)] border border-border-strong bg-surface px-4 py-2.5 text-sm text-ink placeholder:text-muted/80 focus-visible:outline-2 focus-visible:outline-focus-ring"
              />
            </div>

            <div className="flex flex-col gap-1.5 rounded-[var(--radius-control)] border border-border bg-surface-subtle/60 p-4">
              <label
                htmlFor="secret-details"
                className="inline-flex items-center gap-1.5 text-sm font-medium text-ink"
              >
                <Lock className="h-4 w-4 text-primary-text" aria-hidden="true" />
                Secret details (never shown to others)
              </label>
              <p className="text-xs leading-relaxed text-muted">
                Stored privately on the backend for ownership verification only—never shown in
                browse results or to other students. Include things like scratches, inside contents,
                lock-screen wallpaper, or serial numbers.
              </p>
              <textarea
                id="secret-details"
                rows={3}
                value={secretDetails}
                onChange={(e) => setSecretDetails(e.target.value)}
                placeholder="e.g. Small dent near bottom, mountain wallpaper, last 4 of serial"
                className="mt-1 w-full rounded-[var(--radius-control)] border border-border-strong bg-surface px-4 py-2.5 text-sm text-ink placeholder:text-muted/80 focus-visible:outline-2 focus-visible:outline-focus-ring"
              />
            </div>

            <div className="flex items-center justify-between gap-3 pt-2">
              <Button variant="secondary" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => setStep(0)}>
                Back
              </Button>
              <Button
                variant={isLost ? 'primary' : 'success'}
                rightIcon={<ArrowRight className="h-4 w-4" />}
                onClick={handleStep2Continue}
              >
                Continue
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Step 3: Where and when */}
      {step === 2 ? (
        <Card padding="md" className="sm:p-8">
          <CardHeader>
            <CardTitle>Step 3: Where and when</CardTitle>
            <CardDescription>
              {isLost
                ? 'Choose the campus area and a time window when it may have gone missing.'
                : 'Pin where you found the item and the date and time you picked it up.'}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <CampusLocationPicker
              value={location}
              onChange={setLocation}
              error={whereWhenErrors.placeName}
            />

            {isLost ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                  type="datetime-local"
                  label="Earliest possible time"
                  value={occurredFrom}
                  onChange={(e) => setOccurredFrom(e.target.value)}
                  error={whereWhenErrors.occurredFrom}
                  required
                />
                <Input
                  type="datetime-local"
                  label="Latest possible time"
                  value={occurredTo}
                  onChange={(e) => setOccurredTo(e.target.value)}
                  error={whereWhenErrors.occurredTo}
                />
              </div>
            ) : (
              <Input
                type="datetime-local"
                label="Date and time found"
                value={occurredFrom}
                onChange={(e) => setOccurredFrom(e.target.value)}
                error={whereWhenErrors.occurredFrom}
                required
              />
            )}

            <div className="flex items-center justify-between gap-3 pt-2">
              <Button variant="secondary" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => setStep(1)}>
                Back
              </Button>
              <Button
                variant={isLost ? 'primary' : 'success'}
                rightIcon={<ArrowRight className="h-4 w-4" />}
                onClick={handleStep3Continue}
              >
                Review
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Step 4: Review */}
      {step === 3 ? (
        <Card padding="md" className="sm:p-8">
          <CardHeader>
            <CardTitle>Step 4: Review &amp; submit</CardTitle>
            <CardDescription>
              Confirm your details before saving. Blurred previews will be generated and a match job
              will be queued automatically.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <dl className="grid grid-cols-1 gap-4 rounded-[var(--radius-control)] border border-border bg-surface-subtle/50 p-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="text-muted">Report type</dt>
                <dd className="font-medium text-ink capitalize">{kind}</dd>
              </div>
              <div>
                <dt className="text-muted">Category</dt>
                <dd className="font-medium text-ink">
                  {ITEM_CATEGORIES.find((c) => c.value === category)?.label ?? category}
                </dd>
              </div>
              <div>
                <dt className="text-muted">Item</dt>
                <dd className="font-medium text-ink">{title}</dd>
              </div>
              <div>
                <dt className="text-muted">Colour / Brand</dt>
                <dd className="font-medium text-ink">
                  {[colour, brand].filter(Boolean).join(' · ') || '—'}
                </dd>
              </div>
              <div>
                <dt className="text-muted">Campus area</dt>
                <dd className="font-medium text-ink">{location.placeName}</dd>
              </div>
              <div>
                <dt className="text-muted">Photos</dt>
                <dd className="font-medium text-ink">{files.length} selected</dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="text-muted">Time</dt>
                <dd className="font-medium text-ink">
                  {occurredFrom ? new Date(occurredFrom).toLocaleString() : '—'}
                  {isLost && occurredTo ? ` → ${new Date(occurredTo).toLocaleString()}` : ''}
                </dd>
              </div>
              {secretDetails.trim() ? (
                <div className="sm:col-span-2">
                  <dt className="text-muted">Secret details (private)</dt>
                  <dd className="font-medium text-ink">{secretDetails}</dd>
                </div>
              ) : null}
            </dl>

            <div className="flex items-center justify-between gap-3">
              <Button variant="secondary" leftIcon={<ArrowLeft className="h-4 w-4" />} onClick={() => setStep(2)}>
                Back
              </Button>
              <Button
                size="lg"
                variant={isLost ? 'primary' : 'success'}
                loading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                Submit report
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  )
}
