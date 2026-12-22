import { ApiError } from '../../services/apiClient'

/** Loading, error and empty states, so every panel fails the same readable way. */
export function Skeleton({ className = 'h-40' }: { className?: string }) {
  return <div role="status" aria-label="Loading" className={`animate-pulse rounded-md bg-surface-2 ${className}`} />
}

export function ErrorState({ error }: { error: unknown }) {
  const e = error instanceof ApiError ? error : null
  return (
    <div role="alert" className="rounded-md border border-negative/40 bg-negative/10 p-3 text-sm">
      <p className="font-medium text-negative">{e ? e.code.replaceAll('_', ' ') : 'Error'}</p>
      <p className="mt-0.5 text-text-muted">{e?.message ?? String(error)}</p>
    </div>
  )
}

export function Empty({ children }: { children: string }) {
  return <p className="py-6 text-center text-sm text-text-muted">{children}</p>
}
