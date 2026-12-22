import { PageHeader } from '../components/layout/PageHeader'
import type { PageDef } from './registry'

export function PlaceholderPage({ page }: { page: PageDef }) {
  return (
    <section className="space-y-4 p-5">
      <PageHeader title={page.title} nature={page.nature} subtitle={page.subtitle} />
      <div className="rounded-lg border border-dashed border-border bg-surface p-10 text-center text-[13px] text-text-faint">
        This workspace is not built yet (planned for {page.phase}).
      </div>
    </section>
  )
}
