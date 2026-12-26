import type { HTMLAttributes, ReactNode } from 'react'
import { cn } from '@/lib/cn'

export type BadgeVariant = 'neutral' | 'primary' | 'success' | 'warning' | 'danger'

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant
  dot?: boolean
  icon?: ReactNode
}

const variantStyles: Record<BadgeVariant, string> = {
  neutral: 'bg-surface-subtle text-muted border-border',
  primary: 'bg-primary-soft text-primary-text border-transparent',
  success: 'bg-success-soft text-success-text border-transparent',
  warning: 'bg-warning-soft text-warning-text border-transparent',
  danger: 'bg-danger-soft text-danger-text border-transparent',
}

const dotStyles: Record<BadgeVariant, string> = {
  neutral: 'bg-muted',
  primary: 'bg-primary-text',
  success: 'bg-success-text',
  warning: 'bg-warning-text',
  danger: 'bg-danger-text',
}

export function Badge({
  className,
  variant = 'neutral',
  dot = false,
  icon,
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-[var(--radius-pill)] border px-2.5 py-0.5 text-xs font-medium leading-5 whitespace-nowrap',
        variantStyles[variant],
        className,
      )}
      {...props}
    >
      {dot ? (
        <span
          className={cn('h-1.5 w-1.5 rounded-full', dotStyles[variant])}
          aria-hidden="true"
        />
      ) : null}
      {icon ? (
        <span className="inline-flex h-3.5 w-3.5 items-center justify-center" aria-hidden="true">
          {icon}
        </span>
      ) : null}
      <span>{children}</span>
    </span>
  )
}
