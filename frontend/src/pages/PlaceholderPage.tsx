import { DataNatureBadge } from '../components/ui/DataNatureBadge'
import type { PageDef } from './registry'

export function PlaceholderPage({ page }: { page: PageDef }) {
  return (
    <section className="p-6">
      <div className="flex items-center gap-3">
        <h1 className="text-xl font-semibold">{page.title}</h1>
        <DataNatureBadge nature={page.nature} />
      </div>
      <p className="mt-1 text-sm text-text-muted">{page.summary}</p>
      <div className="mt-6 rounded-lg border border-dashed border-border bg-surface p-10 text-center text-sm text-text-muted">
        Not built yet (planned for {page.phase}).
      </div>
    </section>
  )
}
