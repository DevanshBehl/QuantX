import { Children, isValidElement, type ReactNode } from 'react'

/** Every workspace's frame: one rhythm, with the sections rising into place one after another. */
export function Page({ children }: { children: ReactNode }) {
  return (
    <section className="mx-auto max-w-[1600px] space-y-4 px-6 pb-10 pt-7">
      {Children.toArray(children).map((child, i) => (
        // toArray's own keys stay put when an earlier optional section appears; the index would not
        <div key={isValidElement(child) ? child.key : i} className="animate-rise" style={{ animationDelay: `${Math.min(i, 6) * 60}ms` }}>
          {child}
        </div>
      ))}
    </section>
  )
}
