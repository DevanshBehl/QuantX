import { NavLink } from 'react-router-dom'

import { PAGES } from '../../pages/registry'

export function Sidebar() {
  return (
    <nav aria-label="Main" className="flex w-56 shrink-0 flex-col border-r border-border bg-surface">
      <div className="px-5 py-5">
        <span className="text-lg font-bold tracking-widest text-text">
          QUANT<span className="text-positive">X</span>
        </span>
        <p className="mt-0.5 text-[11px] text-text-muted">Research &amp; simulation only</p>
      </div>
      <ul className="flex flex-col gap-0.5 px-2">
        {PAGES.map((p) => (
          <li key={p.path}>
            <NavLink
              to={p.path}
              end={p.path === '/'}
              className={({ isActive }) =>
                `block rounded-md px-3 py-2 text-sm transition-colors ${
                  isActive
                    ? 'bg-surface-2 font-medium text-text'
                    : 'text-text-muted hover:bg-surface-2 hover:text-text'
                }`
              }
            >
              {p.title}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
