import type { ReactNode } from 'react'

import { useCountUp, useInView } from '../../lib/motion'

/** Content that rises into place the first time it is scrolled into view. */
export function Reveal({ children, delay = 0, className = '' }: { children: ReactNode; delay?: number; className?: string }) {
  const [ref, seen] = useInView<HTMLDivElement>()
  return (
    <div ref={ref} className={`${seen ? 'animate-rise' : 'opacity-0'} ${className}`} style={{ animationDelay: `${delay}ms` }}>
      {children}
    </div>
  )
}

/** A figure that counts up once when it comes into view. */
export function CountUp({ value, format = (v) => Math.round(v).toLocaleString('en-US') }: { value: number; format?: (v: number) => string }) {
  const [ref, seen] = useInView<HTMLSpanElement>()
  return <span ref={ref}>{format(useCountUp(value, seen))}</span>
}

/** The moving highlight of a `useSlider` box. */
export const Slider = ({ className }: { className: string }) => (
  <span aria-hidden="true" className={`pointer-events-none absolute left-0 top-0 transition-[transform,width,height] duration-300 ease-out ${className}`}
    style={{ transform: 'translate(var(--sx), var(--sy))', width: 'var(--sw)', height: 'var(--sh)' }} />
)
