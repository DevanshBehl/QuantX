import { useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'

import { useHealth } from '../../hooks/useHealth'
import { useSlider } from '../../lib/motion'
import { APP, PAGE_GROUPS } from '../../pages/registry'
import { Icon } from '../ui/Icon'
import { Slider } from '../ui/Motion'

const KEY = 'quantx.sidebar.collapsed'

/** The QUANTX mark: three ascending bars cut out of a solid tile. */
export function Mark({ className = 'size-6' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <rect width="24" height="24" rx="6" fill="#fff" />
      <path d="M6 18v-4h3v4zM10.5 18v-8h3v8zM15 18V6h3v12z" fill="#000" />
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
  const list = useSlider<HTMLDivElement>(`${useLocation().pathname}${collapsed}`)
  const quiet = `flex w-full items-center gap-2.5 rounded-md py-1.5 text-xs text-text-muted hover:bg-surface-2 hover:text-text ${collapsed ? 'justify-center' : 'px-2.5'}`

  return (
    <nav aria-label="Main" className={`flex shrink-0 flex-col overflow-y-auto overflow-x-hidden border-r border-border bg-bg transition-[width] duration-300 ease-out ${collapsed ? 'w-16' : 'w-60'}`}>
      <Link to="/" title="QUANTX: about the project" className={`flex h-16 shrink-0 items-center ${collapsed ? 'justify-center' : 'gap-3 px-5'}`}>
        <Mark className="size-6" />
        {!collapsed && <span className="text-base font-semibold tracking-[0.02em]">QUANTX</span>}
      </Link>

      <div ref={list} className="relative flex-1 px-3 pb-4">
        <Slider className="rounded-md bg-white" />
        {PAGE_GROUPS.map((g) => (
          <div key={g.title} className={collapsed ? 'mt-2 border-t border-border pt-2' : 'mt-6 first-of-type:mt-2'}>
            {!collapsed && <p className="mb-1 px-2.5 text-[11.5px] text-text-faint">{g.title}</p>}
            <ul className="space-y-0.5">
              {g.pages.map((p) => (
                <li key={p.route}>
                  <NavLink
                    to={p.path}
                    end={p.path === APP}
                    title={collapsed ? p.title : undefined}
                    aria-label={collapsed ? p.title : undefined}
                    className={({ isActive }) =>
                      `relative flex h-9 items-center gap-3 rounded-md text-[13px] ${collapsed ? 'justify-center' : 'px-2.5'} ${
                        isActive ? 'font-medium text-black' : 'text-text-muted hover:bg-surface-2 hover:text-text'
                      }`
                    }
                  >
                    <Icon name={p.icon} />
                    {!collapsed && <span className="truncate">{p.title}</span>}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <div className="border-t border-border p-3">
        <Link to="/" title={collapsed ? 'About the project' : undefined} aria-label={collapsed ? 'About the project' : undefined} className={quiet}>
          <Icon name="info" />
          {!collapsed && <span className="flex flex-1 justify-between">About the project{health.data && <span className="num text-text-faint">v{health.data.version}</span>}</span>}
        </Link>
        <button type="button" onClick={toggle} aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'} className={quiet}>
          <Icon name={collapsed ? 'expand' : 'collapse'} />
          {!collapsed && 'Collapse'}
        </button>
      </div>
    </nav>
  )
}
