import { useState } from 'react'
import { Link, NavLink } from 'react-router-dom'

import { useHealth } from '../../hooks/useHealth'
import { APP, PAGES } from '../../pages/registry'
import { Icon } from '../ui/Icon'

const KEY = 'quantx.sidebar.collapsed'

/** The QUANTX mark: three ascending bars cut out of a solid tile. */
export function Mark({ className = 'size-6' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <rect width="24" height="24" rx="4" fill="#2F6BD0" />
      <path d="M6 18v-4h3v4zM10.5 18v-8h3v8zM15 18V6h3v12z" fill="#fff" />
    </svg>
  )
}

/** The workspaces in registry order, under three headings (the number of pages in each). */
const GROUPS = [
  { title: 'Markets', size: 4 },
  { title: 'Analysis', size: 2 },
  { title: 'Simulation', size: 3 },
].map((g, i, all) => {
  const from = all.slice(0, i).reduce((n, x) => n + x.size, 0)
  return { title: g.title, pages: PAGES.slice(from, from + g.size) }
})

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
  const quiet = `flex w-full items-center gap-2.5 rounded-md py-1.5 text-xs text-text-muted hover:bg-white/5 hover:text-text ${collapsed ? 'justify-center' : 'px-2.5'}`

  return (
    // the frame is navy in both themes, so it always uses the dark text colours
    <nav aria-label="Main" data-theme="dark" className={`flex shrink-0 flex-col overflow-y-auto bg-chrome ${collapsed ? 'w-14' : 'w-56'}`}>
      <Link to="/" title="QUANTX: about the project" className={`flex h-14 shrink-0 items-center ${collapsed ? 'justify-center' : 'gap-2.5 px-4'}`}>
        <Mark className="size-6" />
        {!collapsed && <span className="text-[15px] font-semibold tracking-[0.02em]">QUANTX</span>}
      </Link>

      <div className="flex-1 px-2 pb-4">
        {GROUPS.map((g) => (
          <div key={g.title} className={collapsed ? 'mt-2 border-t border-white/10 pt-2' : 'mt-4 first:mt-2'}>
            {!collapsed && <p className="mb-1 px-2.5 text-[11.5px] text-text-faint">{g.title}</p>}
            <ul className="space-y-px">
              {g.pages.map((p) => (
                <li key={p.route}>
                  <NavLink
                    to={p.path}
                    end={p.path === APP}
                    title={collapsed ? p.title : undefined}
                    aria-label={collapsed ? p.title : undefined}
                    className={({ isActive }) =>
                      `flex h-8 items-center gap-2.5 rounded-md text-[13px] ${collapsed ? 'justify-center' : 'px-2.5'} ${
                        isActive ? 'bg-white/12 font-medium text-white' : 'text-text-muted hover:bg-white/5 hover:text-text'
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

      <div className="border-t border-white/10 p-2">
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
