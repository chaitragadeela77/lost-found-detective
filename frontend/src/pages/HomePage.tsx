import { Link } from 'react-router'
import { ArrowRight, HandHeart, MapPin, Search, ShieldCheck, Sparkles } from 'lucide-react'
import { Badge, Card } from '@/components/ui'

const HOW_IT_WORKS = [
  {
    icon: MapPin,
    title: 'Share a few details',
    description: 'Add a quick description, photo, and the campus area where it happened.',
  },
  {
    icon: Sparkles,
    title: 'Smart campus matching',
    description: 'We compare reports behind the scenes so likely matches surface quickly.',
  },
  {
    icon: ShieldCheck,
    title: 'Verify and reunite',
    description: 'Confirm ownership privately before arranging a safe handoff on campus.',
  },
]

export function HomePage() {
  return (
    <div className="flex flex-1 flex-col gap-10 md:gap-12">
      {/* Hero */}
      <section className="mx-auto flex max-w-2xl flex-col items-center pt-4 text-center md:pt-8">
        <Badge variant="primary" dot>
          Campus Lost &amp; Found
        </Badge>
        <h1 className="mt-4 text-3xl font-bold tracking-tight text-ink sm:text-4xl md:text-5xl">
          Find what went missing, or return what you found.
        </h1>
        <p className="mt-4 max-w-xl text-base leading-relaxed text-muted sm:text-lg">
          A calm, private place for our campus community to report lost and found items and reunite
          them safely.
        </p>
      </section>

      {/* Two large primary actions */}
      <section
        aria-label="Report an item"
        className="mx-auto grid w-full max-w-3xl grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6"
      >
        <Link
          to="/report?type=lost"
          className="group flex min-h-56 flex-col justify-between rounded-[var(--radius-card)] border border-border bg-surface p-6 text-left shadow-[var(--shadow-soft)] transition-all duration-150 hover:-translate-y-0.5 hover:border-primary/50 hover:shadow-[var(--shadow-elevated)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring sm:p-8"
        >
          <div>
            <span
              className="inline-flex h-12 w-12 items-center justify-center rounded-[var(--radius-control)] bg-primary text-on-primary shadow-[var(--shadow-soft)]"
              aria-hidden="true"
            >
              <Search className="h-6 w-6" />
            </span>
            <h2 className="mt-6 text-2xl font-semibold tracking-tight text-ink">
              I lost something
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              Describe what you misplaced and where you last saw it. We&apos;ll watch for matching
              found reports.
            </p>
          </div>
          <span className="mt-6 inline-flex items-center gap-2 text-sm font-semibold text-primary-text">
            Start a lost report
            <ArrowRight
              className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </span>
        </Link>

        <Link
          to="/report?type=found"
          className="group flex min-h-56 flex-col justify-between rounded-[var(--radius-card)] border border-border bg-surface p-6 text-left shadow-[var(--shadow-soft)] transition-all duration-150 hover:-translate-y-0.5 hover:border-success/50 hover:shadow-[var(--shadow-elevated)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring sm:p-8"
        >
          <div>
            <span
              className="inline-flex h-12 w-12 items-center justify-center rounded-[var(--radius-control)] bg-success text-on-success shadow-[var(--shadow-soft)]"
              aria-hidden="true"
            >
              <HandHeart className="h-6 w-6" />
            </span>
            <h2 className="mt-6 text-2xl font-semibold tracking-tight text-ink">
              I found something
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              Snap a quick photo and note where you picked it up so the owner can verify and claim
              it.
            </p>
          </div>
          <span className="mt-6 inline-flex items-center gap-2 text-sm font-semibold text-success-text">
            Log a found item
            <ArrowRight
              className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5"
              aria-hidden="true"
            />
          </span>
        </Link>
      </section>

      {/* Quick links to Browse and My Reports (especially handy on mobile) */}
      <div className="mx-auto flex flex-wrap items-center justify-center gap-4 text-sm">
        <Link
          to="/browse"
          className="font-medium text-primary-text underline-offset-4 hover:underline"
        >
          Browse campus items
        </Link>
        <span className="text-border-strong" aria-hidden="true">
          ·
        </span>
        <Link
          to="/my-reports"
          className="font-medium text-muted underline-offset-4 hover:text-ink hover:underline"
        >
          Manage my reports
        </Link>
      </div>

      {/* Calm 3-step explanation */}
      <section aria-labelledby="how-it-works-heading" className="mx-auto w-full max-w-4xl pt-2">
        <h2
          id="how-it-works-heading"
          className="text-center text-sm font-semibold tracking-wide text-muted uppercase"
        >
          How it works
        </h2>
        <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3 md:gap-6">
          {HOW_IT_WORKS.map(({ icon: Icon, title, description }) => (
            <Card key={title} padding="md" className="flex flex-col gap-3">
              <span
                className="inline-flex h-10 w-10 items-center justify-center rounded-[var(--radius-control)] bg-surface-subtle text-primary-text"
                aria-hidden="true"
              >
                <Icon className="h-5 w-5" />
              </span>
              <h3 className="text-base font-semibold text-ink">{title}</h3>
              <p className="text-sm leading-relaxed text-muted">{description}</p>
            </Card>
          ))}
        </div>
      </section>
    </div>
  )
}
