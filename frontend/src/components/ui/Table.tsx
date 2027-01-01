import type { ReactNode, ThHTMLAttributes, TdHTMLAttributes } from 'react'

/**
 * Table parts with one padding scale (first column px-5 to line up with panel titles, others
 * px-3), right-aligned numbers and a sticky header.
 */
export function Table({ children, minWidth, label, scroll = true }: {
  children: ReactNode
  minWidth?: number
  label?: string
  scroll?: boolean // false inside a container that scrolls itself, so the sticky header sticks to it
}) {
  return (
    <div className={scroll ? 'overflow-x-auto' : undefined}>
      <table aria-label={label} className="w-full whitespace-nowrap text-[13px]" style={minWidth ? { minWidth } : undefined}>
        {children}
      </table>
    </div>
  )
}

export function THead({ children, sticky = false }: { children: ReactNode; sticky?: boolean }) {
  return (
    <thead className={`text-left bg-surface text-xs font-medium text-text-faint ${sticky ? 'sticky top-0 z-10' : ''}`}>
      <tr className="border-y border-border">{children}</tr>
    </thead>
  )
}

export function Th({ children, numeric = false, first = false, className = '', ...rest }: {
  numeric?: boolean
  first?: boolean
} & ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th scope="col" {...rest} className={`py-2 font-medium ${first ? 'pl-5 pr-3' : 'px-3'} ${numeric ? 'text-right' : ''} ${className}`}>
      {children}
    </th>
  )
}

export function Td({ children, numeric = false, first = false, className = '', ...rest }: {
  numeric?: boolean
  first?: boolean
} & TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td {...rest} className={`py-2.5 ${first ? 'pl-5 pr-3' : 'px-3'} ${numeric ? 'num text-right' : ''} ${className}`}>
      {children}
    </td>
  )
}

/** A body row with the shared hover and selection states. */
export function Tr({ children, selected = false, onClick, className = '' }: {
  children: ReactNode
  selected?: boolean
  onClick?: () => void
  className?: string
}) {
  return (
    <tr
      onClick={onClick}
      aria-selected={onClick ? selected : undefined}
      className={`border-b border-border/60 transition-colors last:border-0 ${onClick ? 'cursor-pointer' : ''} ${selected ? 'bg-accent-soft' : 'hover:bg-surface-2'} ${className}`}
    >
      {children}
    </tr>
  )
}

/** A sortable column header: shows the direction and announces it (aria-sort). */
export function SortTh({ label, active, desc, onClick, numeric = false, first = false, title }: {
  label: string
  active: boolean
  desc: boolean
  onClick: () => void
  numeric?: boolean
  first?: boolean
  title?: string
}) {
  return (
    <Th numeric={numeric} first={first} aria-sort={active ? (desc ? 'descending' : 'ascending') : 'none'}>
      <button type="button" onClick={onClick} title={title ?? `Sort by ${label}`} className={`group inline-flex items-center gap-1 ${numeric ? 'flex-row-reverse' : ''} hover:text-text ${active ? 'text-text' : ''}`}>
        {label}
        <span aria-hidden="true" className={`transition-transform duration-150 ${active ? 'opacity-100' : 'opacity-0 group-hover:opacity-50'} ${active && !desc ? 'rotate-180' : ''}`}>↓</span>
      </button>
    </Th>
  )
}
