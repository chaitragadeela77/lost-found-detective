import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, CheckCheck } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type NotificationItem,
} from '@/lib/api'
import { cn } from '@/lib/cn'
import { supabase } from '@/lib/supabase'

export function NotificationBell() {
  const { session, user } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    const handleClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('keydown', handleKey)
    document.addEventListener('mousedown', handleClick)
    return () => {
      document.removeEventListener('keydown', handleKey)
      document.removeEventListener('mousedown', handleClick)
    }
  }, [open])

  const notifQuery = useQuery({
    queryKey: ['notifications'],
    queryFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return fetchNotifications(session.access_token)
    },
    enabled: Boolean(session?.access_token),
    staleTime: 20_000,
  })

  useEffect(() => {
    if (!supabase || !user?.id) return

    const channel = supabase
      .channel(`notifications:${user.id}`)
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'notifications',
          filter: `user_id=eq.${user.id}`,
        },
        () => {
          void queryClient.invalidateQueries({ queryKey: ['notifications'] })
        },
      )
      .subscribe()

    return () => {
      void supabase?.removeChannel(channel)
    }
  }, [user?.id, queryClient])

  const readAllMutation = useMutation({
    mutationFn: () => {
      if (!session?.access_token) throw new Error('Not signed in')
      return markAllNotificationsRead(session.access_token)
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  })

  const handleItemClick = async (item: NotificationItem) => {
    setOpen(false)
    if (!item.read && session?.access_token) {
      await markNotificationRead(session.access_token, item.id)
      void queryClient.invalidateQueries({ queryKey: ['notifications'] })
    }
    if (item.link) {
      navigate(item.link)
    }
  }

  if (!session) return null

  const unreadCount = notifQuery.data?.unread_count ?? 0
  const items = notifQuery.data?.notifications ?? []

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-label={`Notifications${unreadCount > 0 ? ` (${unreadCount} unread)` : ''}`}
        aria-expanded={open}
        className="relative inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-[var(--radius-control)] border border-border bg-surface text-muted transition-colors duration-150 hover:bg-surface-subtle hover:text-ink"
      >
        <Bell className="h-4.5 w-4.5" aria-hidden="true" />
        {unreadCount > 0 ? (
          <span className="absolute -top-1 -right-1 inline-flex min-w-5 items-center justify-center rounded-full bg-danger px-1.5 py-0.5 text-[10px] font-bold text-on-danger">
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          role="region"
          aria-label="Notifications list"
          className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-[var(--radius-card)] border border-border bg-surface shadow-[var(--shadow-modal)]"
        >
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <span className="text-sm font-semibold text-ink">Notifications</span>
            {unreadCount > 0 ? (
              <button
                type="button"
                onClick={() => readAllMutation.mutate()}
                className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-primary-text hover:underline"
              >
                <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Mark all read
              </button>
            ) : null}
          </div>

          {items.length === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-muted">No notifications yet.</p>
          ) : (
            <ul className="max-h-80 divide-y divide-border overflow-y-auto">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => void handleItemClick(item)}
                    className={cn(
                      'flex w-full cursor-pointer flex-col gap-0.5 px-4 py-3 text-left transition-colors hover:bg-surface-subtle',
                      !item.read && 'bg-primary-soft/40',
                    )}
                  >
                    <span className="text-sm font-medium text-ink">{item.title}</span>
                    <span className="text-xs text-muted">
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  )
}
