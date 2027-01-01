import { useEffect, type RefObject } from 'react'

/**
 * Follows the mouse and writes its place to CSS: --px and --py from -1 to 1 for
 * the depth of the scene, --mx and --my in pixels for the light on the card.
 */
export function useParallax(target: RefObject<HTMLElement | null>, card: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const element = target.current
    const isStill = window.matchMedia('(prefers-reduced-motion: reduce), (pointer: coarse)').matches
    if (!element || isStill) return
    let frame = 0
    const follow = (event: PointerEvent) => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        element.style.setProperty('--px', String((event.clientX / window.innerWidth) * 2 - 1))
        element.style.setProperty('--py', String((event.clientY / window.innerHeight) * 2 - 1))
        const edge = card.current?.getBoundingClientRect()
        if (!edge) return
        element.style.setProperty('--mx', `${event.clientX - edge.left}px`)
        element.style.setProperty('--my', `${event.clientY - edge.top}px`)
      })
    }
    window.addEventListener('pointermove', follow)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', follow)
    }
  }, [target, card])
}
