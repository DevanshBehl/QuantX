import { useState } from 'react'
import { NavLink } from 'react-router-dom'

import { useHealth } from '../../hooks/useHealth'
import { APP, PAGES } from '../../pages/registry'
import { Icon } from '../ui/Icon'

const KEY = 'quantx.sidebar.collapsed'

/** The QUANTX mark: three ascending bars inside a square (geometric, no imagery). */
export function Mark({ className = 'size-6' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <rect x="1" y="1" width="22" height="22" rx="5" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M7 16v-3M12 16V9M17 16V6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export function Sidebar() {
  // the user's choice wins; otherwise start as an icon rail on narrow screens (design.md §11)
  const [collapsed, setCollapsed] = useState(() => {
    const saved = localStorage.getItem(KEY)
    return saved === null ? window.innerWidth < 1024 : saved === '1'
  })
  const health = useHealth()
  const toggle = () => {
    localStorage.setItem(KEY, collapsed ? '0' : '1')
    setCollapsed(!collapsed)
  }

  return (
    <nav
      aria-label="Main"
      className={`flex shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-150 ${collapsed ? 'w-14' : 'w-56'}`}
    >
      <div className={`flex h-14 items-center border-b border-border ${collapsed ? 'justify-center' : 'gap-2.5 px-4'}`}>
        <Mark className="size-6 text-accent" />
        {!collapsed && <span className="text-[15px] font-semibold tracking-[0.18em]">QUANTX</span>}
      </div>

      <ul className="flex flex-1 flex-col gap-0.5 p-2">
        {PAGES.map((p) => (
          <li key={p.route}>
            <NavLink
              to={p.path}
              end={p.path === APP}
              title={collapsed ? p.title : undefined}
              aria-label={collapsed ? p.title : undefined}
              className={({ isActive }) =>
                `relative flex items-center gap-2.5 rounded-md py-1.5 text-[13px] transition-colors duration-150 ${
                  collapsed ? 'justify-center px-0' : 'px-2.5'
                } ${
                  isActive
                    ? 'bg-accent-soft font-medium text-text before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-accent'
                    : 'text-text-muted hover:bg-surface-2 hover:text-text'
                }`
              }
            >
              <Icon name={p.icon} />
              {!collapsed && <span className="truncate">{p.title}</span>}
            </NavLink>
          </li>
        ))}
      </ul>

      <div className="border-t border-border p-2">
        {!collapsed && (
          <div className="px-2.5 pb-2 text-[11px] leading-relaxed text-text-faint">
            <p className="eyebrow">Research environment</p>
            <p>Historical data · simulated only</p>
            {health.data && <p className="num">API v{health.data.version}</p>}
          </div>
        )}
        <button
          type="button"
          onClick={toggle}
          aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'}
          className={`flex w-full items-center gap-2 rounded-md py-1.5 text-xs text-text-faint hover:bg-surface-2 hover:text-text ${collapsed ? 'justify-center' : 'px-2.5'}`}
        >
          <Icon name={collapsed ? 'expand' : 'collapse'} />
          {!collapsed && 'Collapse'}
        </button>
      </div>
    </nav>
  )
}
