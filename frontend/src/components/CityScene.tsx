import { drawTower, type Tower } from '../lib/skyline'

const GROUND = 196
const SUN = { x: 430, radius: 62 }
const TOWERS: Tower[] = [
  { x: 120, width: 44, height: 58, style: 'block' }, { x: 170, width: 34, height: 92, style: 'glass' }, { x: 212, width: 46, height: 74, style: 'setback' }, { x: 266, width: 36, height: 126, style: 'crown' },
  { x: 312, width: 46, height: 88, style: 'block' }, { x: 368, width: 34, height: 62, style: 'glass' }, { x: 466, width: 36, height: 78, style: 'block' }, { x: 510, width: 40, height: 138, style: 'setback' }, { x: 558, width: 42, height: 98, style: 'slant' }, { x: 606, width: 40, height: 66, style: 'glass' },
]

/**
 * A quiet reminder of Byte City in the corner of a header. `saved` is the share
 * of the stolen money that is frozen, and lifts the sun: 0 is sunset, 1 a full sun.
 */
export function CityScene({ saved = 1 }: { saved?: number }) {
  const rise = Math.max(0.1, Math.min(saved, 1))
  return (
    <svg className="city" viewBox="0 0 640 200" preserveAspectRatio="xMaxYMax slice" aria-hidden>
      <defs>
        <linearGradient id="city-sun" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffc567" /><stop offset="1" stopColor="#ff7f6b" /></linearGradient>
        <linearGradient id="city-wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#b24a94" /><stop offset="1" stopColor="#f39a9a" /></linearGradient>
      </defs>
      <circle className="city-sun" cx={SUN.x} r={SUN.radius} fill="url(#city-sun)" style={{ transform: `translateY(${GROUND + SUN.radius - rise * (SUN.radius * 2 + 34)}px)` }} />
      {TOWERS.map((tower) => {
        const shapes = drawTower(tower, GROUND + 6, SUN.x)
        return <g key={tower.x}><path d={shapes.roof + shapes.body} fill="url(#city-wall)" /><path d={shapes.lit} fill="#fff3da" opacity="0.8" /></g>
      })}
    </svg>
  )
}
