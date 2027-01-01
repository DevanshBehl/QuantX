import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'

import { useHealth } from '../../hooks/useHealth'
import { PAGE_GROUPS, pageFor } from '../../pages/registry'
import { Icon } from '../ui/Icon'
import { CommandPalette } from './CommandPalette'

/**
 * Where you are, search (⌘K or Ctrl K), the data date and the backend state. QUANTX never claims
 * live data: the date shown is the last stored daily bar (design.md §4).
 */
export function TopBar() {
  const { data, isError, isPending } = useHealth()
  const page = pageFor(useLocation().pathname)
  const group = PAGE_GROUPS.find((g) => g.pages.some((p) => p.route === page?.route))
  const [searching, setSearching] = useState(false)
  const close = useCallback(() => setSearching(false), [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 'k') return
      e.preventDefault()
      setSearching((on) => !on)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  let status: { text: string; dot: string }
  if (isPending) status = { text: 'Connecting…', dot: 'bg-neutral animate-breathe' }
  else if (isError) status = { text: 'Backend offline', dot: 'border border-white' }
  else if (data.status === 'ok') status = { text: 'Backend online', dot: 'bg-white' }
  else status = { text: 'Backend degraded', dot: 'bg-white/50 animate-breathe' }

  return (
    <>
      <header className="flex h-16 shrink-0 items-center justify-between gap-4 border-b border-border bg-bg px-6">
        <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-[13px]">
          {group && <><span className="text-text-faint">{group.title}</span><span className="text-text-faint" aria-hidden="true">/</span></>}
          <span className="truncate font-medium" aria-current="page">{page?.title ?? 'Not found'}</span>
        </nav>

        <div className="flex items-center gap-6">
          <p className="hidden whitespace-nowrap text-xs text-text-faint lg:block">
            Data as of <span className="num text-text">{data?.data_as_of ?? 'no data yet'}</span>
            <span className="ml-1">· daily bars</span>
          </p>
          <p className="flex items-center gap-2 whitespace-nowrap text-xs text-text-muted" role="status">
            <span aria-hidden="true" className={`size-1.5 rounded-full ${status.dot}`} />
            {status.text}
          </p>
          <button type="button" onClick={() => setSearching(true)} aria-haspopup="dialog" aria-label="Search workspaces and assets"
            className="flex h-9 items-center gap-2.5 rounded-md border border-border-strong bg-input pl-3 pr-2 text-[13px] text-text-faint hover:border-text-faint hover:text-text md:w-56">
            <Icon name="search" />
            <span className="hidden md:inline">Search</span>
            <kbd className="ml-auto hidden rounded-[5px] border border-border-strong px-1.5 py-0.5 font-sans text-[11px] md:inline">⌘K</kbd>
          </button>
        </div>
      </header>
      {searching && <CommandPalette onClose={close} />}
    </>
  )
}
