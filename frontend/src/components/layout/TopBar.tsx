import { useHealth } from '../../hooks/useHealth'

/** Data date is shown on every page; QUANTX never claims real-time data (plan.md §4.2). */
export function TopBar() {
  const { data, isError, isPending } = useHealth()

  let status: { text: string; dot: string }
  if (isPending) status = { text: 'Connecting…', dot: 'bg-neutral' }
  else if (isError) status = { text: 'Backend offline', dot: 'bg-negative' }
  else if (data.status === 'ok') status = { text: 'Backend online', dot: 'bg-positive' }
  else status = { text: 'Backend degraded', dot: 'bg-warning' }

  return (
    <header className="flex h-14 items-center justify-between border-b border-border bg-surface px-6">
      <p className="text-sm text-text-muted">
        Data as of{' '}
        <span className="num text-text">{data?.data_as_of ?? 'no data yet'}</span>{' '}
        <span className="text-xs">(delayed / historical)</span>
      </p>
      <p className="flex items-center gap-2 text-sm text-text-muted" role="status">
        <span aria-hidden="true" className={`size-2 rounded-full ${status.dot}`} />
        {status.text}
        {data?.active_model_version && (
          <span className="num ml-3 text-xs">model {data.active_model_version}</span>
        )}
      </p>
    </header>
  )
}
