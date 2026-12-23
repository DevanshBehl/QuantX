import { Children, type ReactNode } from 'react'

/**
 * Every workspace's frame: the same padding and vertical rhythm on every page, and its sections
 * fading up into place one after another when the page opens.
 */
export function Page({ children }: { children: ReactNode }) {
  return (
    <section className="mx-auto max-w-[1600px] space-y-5 px-6 py-6">
      {Children.toArray(children).map((child, i) => (
        <div key={i} className="animate-enter" style={{ animationDelay: `${Math.min(i, 6) * 50}ms` }}>
          {child}
        </div>
      ))}
    </section>
  )
}
