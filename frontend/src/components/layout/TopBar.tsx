import { useLocation, useNavigate } from 'react-router-dom'

import { useAssets } from '../../hooks/useApi'
import { useHealth } from '../../hooks/useHealth'
import { useTheme } from '../../lib/theme'
import { assetPath, pageFor } from '../../pages/registry'
import { Icon } from '../ui/Icon'

/**
 * Breadcrumb, asset jump, data date and backend state. QUANTX never claims live data: the date
 * shown is the last stored daily bar (design.md §4).
 */
export function TopBar() {
  const { data, isError, isPending } = useHealth()
  const assets = useAssets()
  const navigate = useNavigate()
  const [theme, toggleTheme] = useTheme()
  const page = pageFor(useLocation().pathname)

  let status: { text: string; dot: string }
  if (isPending) status = { text: 'Connecting…', dot: 'bg-neutral' }
  else if (isError) status = { text: 'Backend offline', dot: 'bg-negative' }
  else if (data.status === 'ok') status = { text: 'Backend online', dot: 'bg-positive' }
  else status = { text: 'Backend degraded', dot: 'bg-warning' }

  return (
    <header className="flex h-12 shrink-0 items-center justify-between gap-4 border-b border-border bg-surface px-5">
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 text-[13px]">
        <span className="text-text-faint">QUANTX</span>
        <span className="text-text-faint" aria-hidden="true">/</span>
        <span className="truncate font-medium" aria-current="page">{page?.title ?? 'Not found'}</span>
      </nav>

      <div className="flex items-center gap-5">
        <label className="flex items-center gap-1.5 text-text-faint">
          <Icon name="search" />
          <span className="sr-only">Open an asset</span>
          <select
            value=""
            onChange={(e) => e.target.value && navigate(assetPath(e.target.value))}
            className="w-36"
            disabled={!assets.data}
          >
            <option value="">Open asset…</option>
            {assets.data?.map((a) => <option key={a.symbol} value={a.symbol}>{a.symbol}</option>)}
          </select>
        </label>
        <p className="hidden whitespace-nowrap text-xs text-text-faint lg:block">
          Data as of <span className="num text-text">{data?.data_as_of ?? 'no data yet'}</span>
          <span className="ml-1">· daily bars</span>
        </p>
        <p className="flex items-center gap-2 whitespace-nowrap text-xs text-text-muted" role="status">
          <span aria-hidden="true" className={`size-1.5 rounded-full ${status.dot}`} />
          {status.text}
        </p>
        <button type="button" onClick={toggleTheme} aria-label={`Switch to the ${theme === 'dark' ? 'light' : 'dark'} theme`} title={`Switch to the ${theme === 'dark' ? 'light' : 'dark'} theme`}
          className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 hover:text-text">
          <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
        </button>
      </div>
    </header>
  )
}
