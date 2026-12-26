import { NavLink, Outlet } from 'react-router'
import {
  ClipboardList,
  Compass,
  Home,
  MessageSquare,
  Moon,
  PlusCircle,
  Search,
  Sparkles,
  Sun,
  User,
} from 'lucide-react'
import { NotificationBell } from '@/components/layout/NotificationBell'
import { useTheme } from '@/hooks/useTheme'
import { cn } from '@/lib/cn'

interface NavItem {
  to: string
  label: string
  icon: typeof Home
  end?: boolean
}

const DESKTOP_NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/report', label: 'Report', icon: PlusCircle },
  { to: '/browse', label: 'Browse', icon: Compass },
  { to: '/my-reports', label: 'My Reports', icon: ClipboardList },
  { to: '/matches', label: 'Matches', icon: Sparkles },
  { to: '/messages', label: 'Messages', icon: MessageSquare },
  { to: '/profile', label: 'Profile', icon: User },
]

const MOBILE_NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/report', label: 'Report', icon: PlusCircle },
  { to: '/matches', label: 'Matches', icon: Sparkles },
  { to: '/messages', label: 'Messages', icon: MessageSquare },
  { to: '/profile', label: 'Profile', icon: User },
]

export function AppShell() {
  const { theme, toggleTheme } = useTheme()

  return (
    <div className="flex min-h-screen flex-col bg-bg text-ink">
      {/* Skip link for keyboard accessibility */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:rounded-[var(--radius-control)] focus:bg-primary focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-on-primary"
      >
        Skip to main content
      </a>

      {/* Desktop & mobile top bar */}
      <header className="sticky top-0 z-40 border-b border-border bg-surface/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-4 px-4 md:px-6">
          {/* Brand mark */}
          <NavLink
            to="/"
            end
            className="inline-flex items-center gap-2.5 rounded-[var(--radius-control)] text-ink"
          >
            <span
              className="flex h-9 w-9 items-center justify-center rounded-[var(--radius-control)] bg-primary text-on-primary shadow-[var(--shadow-soft)]"
              aria-hidden="true"
            >
              <Search className="h-4.5 w-4.5" strokeWidth={2.25} />
            </span>
            <span className="text-base font-semibold tracking-tight">
              Lost &amp; Found Detective
            </span>
          </NavLink>

          {/* Desktop primary navigation */}
          <nav aria-label="Main navigation" className="hidden items-center gap-1 md:flex">
            {DESKTOP_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cn(
                    'inline-flex min-h-10 items-center gap-2 rounded-[var(--radius-control)] px-3 py-2 text-sm font-medium transition-colors duration-150',
                    isActive
                      ? 'bg-primary-soft text-primary-text'
                      : 'text-muted hover:bg-surface-subtle hover:text-ink',
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>

          {/* Right actions: Notification bell + Theme toggle */}
          <div className="flex items-center gap-2">
            <NotificationBell />
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
              className="inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-[var(--radius-control)] border border-border bg-surface text-muted transition-colors duration-150 hover:bg-surface-subtle hover:text-ink"
            >
              {theme === 'dark' ? (
                <Sun className="h-4.5 w-4.5" aria-hidden="true" />
              ) : (
                <Moon className="h-4.5 w-4.5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </header>

      {/* Page content (leaves room for mobile bottom nav) */}
      <main
        id="main-content"
        className="mx-auto flex w-full max-w-5xl flex-1 flex-col px-4 pt-6 pb-24 md:px-6 md:pt-10 md:pb-12"
      >
        <Outlet />
      </main>

      {/* Mobile bottom navigation */}
      <nav
        aria-label="Mobile navigation"
        className="fixed right-0 bottom-0 left-0 z-40 border-t border-border bg-surface/95 backdrop-blur-md md:hidden"
      >
        <ul className="mx-auto grid max-w-lg grid-cols-5 px-2 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]">
          {MOBILE_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={end}
                className={({ isActive }) =>
                  cn(
                    'flex min-h-12 flex-col items-center justify-center gap-1 rounded-[var(--radius-control)] px-1 py-1 text-xs font-medium transition-colors duration-150',
                    isActive ? 'text-primary-text' : 'text-muted hover:text-ink',
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    <span
                      className={cn(
                        'flex h-7 w-12 items-center justify-center rounded-full transition-colors duration-150',
                        isActive ? 'bg-primary-soft' : 'bg-transparent',
                      )}
                    >
                      <Icon className="h-4.5 w-4.5" aria-hidden="true" />
                    </span>
                    <span className="truncate">{label}</span>
                  </>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  )
}
