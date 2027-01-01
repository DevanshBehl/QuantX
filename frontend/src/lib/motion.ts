import { type PointerEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'

/** False under prefers-reduced-motion, and where there is no layout to animate (unit tests). */
const canAnimate = () => typeof window.matchMedia === 'function' && !window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** True once the element has come into view; it stays true. */
export function useInView<T extends Element>() {
  const ref = useRef<T>(null)
  const [seen, setSeen] = useState(() => !canAnimate() || typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (seen || !ref.current) return
    const io = new IntersectionObserver((entries) => entries.some((e) => e.isIntersecting) && setSeen(true), { threshold: 0.12 })
    io.observe(ref.current)
    return () => io.disconnect()
  }, [seen])
  return [ref, seen] as const
}

/** Counts from 0 to `value` once `run` is true, then always equals `value`. */
export function useCountUp(value: number, run = true, ms = 1100): number {
  const [share, setShare] = useState(() => (canAnimate() ? 0 : 1))
  const done = share >= 1
  useEffect(() => {
    if (!run || done) return
    let frame = 0
    let start: number | undefined
    const step = (t: number) => {
      start ??= t
      const x = Math.min((t - start) / ms, 1)
      setShare(x === 1 ? 1 : 1 - (1 - x) ** 4)
      if (x < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [run, done, ms])
  return done ? value : value * share
}

/**
 * Places a sliding highlight behind the active child (data-on or aria-current) of a positioned
 * box, through the --s* variables that `<Slider>` reads. Measured again when `dep` or the size changes.
 */
export function useSlider<T extends HTMLElement>(dep: unknown) {
  const ref = useRef<T>(null)
  useLayoutEffect(() => {
    const box = ref.current
    if (!box) return
    const place = () => {
      const el = box.querySelector<HTMLElement>('[data-on="true"], [aria-current="page"]')
      const put = (k: string, v: number) => box.style.setProperty(k, `${v}px`)
      put('--sx', el?.offsetLeft ?? 0)
      put('--sy', el?.offsetTop ?? 0)
      put('--sw', el?.offsetWidth ?? 0)
      put('--sh', el?.offsetHeight ?? 0)
    }
    place()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(place)
    ro.observe(box)
    return () => ro.disconnect()
  }, [dep])
  return ref
}

/** Lets a `panel`'s light follow the pointer. */
export function followPointer(e: PointerEvent<HTMLElement>) {
  const r = e.currentTarget.getBoundingClientRect()
  e.currentTarget.style.setProperty('--mx', `${e.clientX - r.left}px`)
  e.currentTarget.style.setProperty('--my', `${e.clientY - r.top}px`)
}
