import type { ReactNode, ThHTMLAttributes, TdHTMLAttributes } from 'react'

/**
 * Table parts with one padding scale (first column px-5 to line up with panel titles, others
 * px-3), right-aligned numbers and a sticky header.
 */
export function Table({ children, minWidth, label }: { children: ReactNode; minWidth?: number; label?: string }) {
  return (
    <div className="overflow-x-auto">
      <table aria-label={label} className="w-full whitespace-nowrap text-[13px]" style={minWidth ? { minWidth } : undefined}>
        {children}
      </table>
    </div>
  )
}

export function THead({ children, sticky = false }: { children: ReactNode; sticky?: boolean }) {
  return (
    <thead className={`text-left text-[11px] font-medium uppercase tracking-wide text-text-faint ${sticky ? 'sticky top-0 z-10 bg-surface' : ''}`}>
      <tr className="border-b border-border">{children}</tr>
    </thead>
  )
}

export function Th({ children, numeric = false, first = false, className = '', ...rest }: {
  numeric?: boolean
  first?: boolean
} & ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th scope="col" {...rest} className={`py-2.5 font-medium ${first ? 'pl-5 pr-3' : 'px-3'} ${numeric ? 'text-right' : ''} ${className}`}>
      {children}
    </th>
  )
}

export function Td({ children, numeric = false, first = false, className = '', ...rest }: {
  numeric?: boolean
  first?: boolean
} & TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td {...rest} className={`py-2 ${first ? 'pl-5 pr-3' : 'px-3'} ${numeric ? 'num text-right' : ''} ${className}`}>
      {children}
    </td>
  )
}

/** A body row with the shared hover and selection states. */
export function Tr({ children, selected = false, onClick, className = '', index }: {
  children: ReactNode
  selected?: boolean
  onClick?: () => void
  className?: string
  index?: number // rows fade in one after another when given their position
}) {
  return (
    <tr
      onClick={onClick}
      style={index === undefined ? undefined : { animationDelay: `${Math.min(index, 24) * 18}ms` }}
      aria-selected={onClick ? selected : undefined}
      className={`border-b border-border/60 last:border-0 ${index === undefined ? '' : 'animate-enter'} ${onClick ? 'cursor-pointer' : ''} ${selected ? 'bg-accent-soft/50' : 'hover:bg-surface-2/70'} ${className}`}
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
      <button type="button" onClick={onClick} title={title ?? `Sort by ${label}`} className={`group inline-flex items-center gap-1 uppercase tracking-wide hover:text-text ${active ? 'text-text' : ''}`}>
        {label}
        <span aria-hidden="true" className={`transition-transform duration-150 ${active ? 'opacity-100' : 'opacity-0 group-hover:opacity-50'} ${active && !desc ? 'rotate-180' : ''}`}>↓</span>
      </button>
    </Th>
  )
}
