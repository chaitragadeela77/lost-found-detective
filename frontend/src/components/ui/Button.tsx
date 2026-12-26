import { forwardRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Loader2 } from 'lucide-react'
import { cn } from '@/lib/cn'

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'success' | 'danger'
export type ButtonSize = 'sm' | 'md' | 'lg'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
  fullWidth?: boolean
  leftIcon?: ReactNode
  rightIcon?: ReactNode
}

const variantStyles: Record<ButtonVariant, string> = {
  primary:
    'bg-primary text-on-primary shadow-[var(--shadow-soft)] hover:bg-primary-hover active:translate-y-px',
  secondary:
    'bg-surface text-ink border border-border-strong shadow-[var(--shadow-soft)] hover:bg-surface-subtle active:translate-y-px',
  ghost: 'bg-transparent text-ink hover:bg-surface-subtle',
  success:
    'bg-success text-on-success shadow-[var(--shadow-soft)] hover:bg-success-hover active:translate-y-px',
  danger:
    'bg-danger text-on-danger shadow-[var(--shadow-soft)] hover:bg-danger-hover active:translate-y-px',
}

const sizeStyles: Record<ButtonSize, string> = {
  sm: 'min-h-8 px-3 py-1.5 text-sm gap-1.5 rounded-[var(--radius-control)]',
  md: 'min-h-10 px-4 py-2 text-sm gap-2 rounded-[var(--radius-control)]',
  lg: 'min-h-12 px-6 py-3 text-base gap-2 rounded-[var(--radius-control)]',
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    className,
    variant = 'primary',
    size = 'md',
    loading = false,
    fullWidth = false,
    leftIcon,
    rightIcon,
    disabled,
    type = 'button',
    children,
    ...props
  },
  ref,
) {
  const isDisabled = disabled || loading

  return (
    <button
      ref={ref}
      type={type}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      className={cn(
        'inline-flex items-center justify-center font-medium transition-colors duration-150',
        'cursor-pointer select-none whitespace-nowrap',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring',
        'disabled:cursor-not-allowed disabled:opacity-55',
        variantStyles[variant],
        sizeStyles[size],
        fullWidth && 'w-full',
        className,
      )}
      {...props}
    >
      {loading ? (
        <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
      ) : leftIcon ? (
        <span className="inline-flex shrink-0" aria-hidden="true">
          {leftIcon}
        </span>
      ) : null}
      <span>{children}</span>
      {!loading && rightIcon ? (
        <span className="inline-flex shrink-0" aria-hidden="true">
          {rightIcon}
        </span>
      ) : null}
    </button>
  )
})
