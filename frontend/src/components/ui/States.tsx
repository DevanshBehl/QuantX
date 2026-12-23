import { ApiError } from '../../services/apiClient'
import { Icon } from './Icon'

/** Loading, empty and error states, so every panel fails the same readable way (design.md §12). */
export function Skeleton({ className = 'h-40' }: { className?: string }) {
  return <div role="status" aria-label="Loading" className={`skeleton rounded-md ${className}`} />
}

const NEXT: Record<string, string> = {
  NETWORK_ERROR: 'Start the backend (scripts/dev.sh) and reload.',
  MODEL_UNAVAILABLE: 'Train and activate a model (see docs/models.md).',
  INSUFFICIENT_DATA: 'Ingest more history for this asset.',
  ASSET_NOT_FOUND: 'Pick an asset from the universe.',
}

export function ErrorState({ error }: { error: unknown }) {
  const e = error instanceof ApiError ? error : null
  const next = e ? NEXT[e.code] : 'Check that the backend is running, then reload.'
  return (
    <div role="alert" className="flex gap-2 rounded-md border border-negative/40 bg-negative/5 p-3 text-sm">
      <Icon name="alert" className="mt-0.5 size-4 text-negative" />
      <div>
        <p className="font-medium text-negative">{e ? e.code.replaceAll('_', ' ') : 'Could not load data'}</p>
        <p className="mt-0.5 text-text-muted">{e?.message ?? String(error)}</p>
        {next && <p className="mt-1 text-xs text-text-faint">{next}</p>}
      </div>
    </div>
  )
}

export function Empty({ children }: { children: string }) {
  return (
    <div className="flex flex-col items-center gap-2 px-5 py-10 text-center text-sm text-text-faint animate-fade">
      <Icon name="info" className="size-5 text-text-faint/70" />
      <p className="max-w-md">{children}</p>
    </div>
  )
}
