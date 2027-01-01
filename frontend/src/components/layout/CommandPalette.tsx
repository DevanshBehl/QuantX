import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { useAssets } from '../../hooks/useApi'
import { assetPath, PAGES } from '../../pages/registry'
import { Icon, type IconName } from '../ui/Icon'

interface Entry { id: string; title: string; detail: string; icon: IconName; to: string }

/**
 * Jump to any workspace or asset from the keyboard. Mounted only while open, so it always starts
 * empty. Focus stays in the field; the arrow keys move through the results.
 */
export function CommandPalette({ onClose }: { onClose: () => void }) {
  const assets = useAssets()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [at, setAt] = useState(0)
  const field = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLUListElement>(null)

  const entries: Entry[] = [
    ...PAGES.map((p) => ({ id: p.route, title: p.title, detail: 'Workspace', icon: p.icon, to: p.path })),
    ...(assets.data ?? []).map((a) => ({ id: a.symbol, title: a.symbol, detail: a.name ?? 'Asset', icon: 'asset' as const, to: assetPath(a.symbol) })),
  ]
  const q = query.trim().toLowerCase()
  const found = q ? entries.filter((e) => e.title.toLowerCase().includes(q) || e.detail.toLowerCase().includes(q)) : entries

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null
    field.current?.focus()
    return () => before?.focus?.()
  }, [])
  useEffect(() => {
    list.current?.children[at]?.scrollIntoView?.({ block: 'nearest' })
  }, [at])

  const open = (e: Entry | undefined) => {
    if (!e) return
    onClose()
    navigate(e.to)
  }
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') onClose()
    else if (e.key === 'Enter') open(found[at])
    else if (e.key === 'ArrowDown') setAt(Math.min(at + 1, found.length - 1))
    else if (e.key === 'ArrowUp') setAt(Math.max(at - 1, 0))
    else if (e.key !== 'Tab') return // Tab is held here: nothing behind the dialog may take focus
    e.preventDefault()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center px-4 pt-[14vh]">
      <div className="absolute inset-0 bg-black/70 backdrop-blur-sm animate-fade" onClick={onClose} aria-hidden="true" />
      <div role="dialog" aria-modal="true" aria-label="Search" onKeyDown={onKeyDown}
        className="relative w-full max-w-xl overflow-hidden rounded-xl border border-border-strong bg-surface shadow-[0_32px_80px_-16px_#000] animate-pop">
        <div className="flex items-center gap-3 border-b border-border px-4">
          <Icon name="search" className="text-text-faint" />
          <input ref={field} value={query} onChange={(e) => { setQuery(e.target.value); setAt(0) }}
            role="combobox" aria-expanded="true" aria-controls="palette-results" aria-activedescendant={found[at] ? `palette-${at}` : undefined}
            aria-label="Search workspaces and assets" placeholder="Search workspaces and assets"
            className="h-14 flex-1 border-0! bg-transparent px-0 text-base shadow-none!" />
          <kbd className="rounded-[5px] border border-border-strong px-1.5 py-0.5 font-sans text-[11px] text-text-faint">Esc</kbd>
        </div>
        <ul ref={list} id="palette-results" role="listbox" aria-label="Results" className="max-h-[46vh] overflow-y-auto p-2">
          {found.map((e, i) => (
            <li key={e.id} id={`palette-${i}`} role="option" aria-selected={i === at} onPointerMove={() => i !== at && setAt(i)} onClick={() => open(e)}
              className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2.5 text-[13px] ${i === at ? 'bg-white text-black' : 'text-text-muted'}`}>
              <Icon name={e.icon} />
              <span className="font-medium">{e.title}</span>
              <span className="ml-auto truncate text-xs opacity-70">{e.detail}</span>
            </li>
          ))}
        </ul>
        {found.length === 0 && <p className="px-5 pb-8 pt-4 text-center text-[13px] text-text-faint">Nothing matches “{query}”.</p>}
      </div>
    </div>
  )
}
