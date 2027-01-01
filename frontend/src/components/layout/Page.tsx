import { Children, isValidElement, type ReactNode } from 'react'

/**
 * Every workspace's frame: the same padding and vertical rhythm on every page.
 */
export function Page({ children }: { children: ReactNode }) {
  return (
    <section className="mx-auto max-w-[1600px] space-y-4 px-6 py-5">
      {Children.toArray(children).map((child, i) => (
        // toArray's own keys stay put when an earlier optional section appears; the index would not
        <div key={isValidElement(child) ? child.key : i}>
          {child}
        </div>
      ))}
    </section>
  )
}
