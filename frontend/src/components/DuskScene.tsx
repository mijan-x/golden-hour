import { memo, type ReactNode } from 'react'
import { leafPath, type Leaf } from '../lib/palm'
import { drawTower, type Tower } from '../lib/skyline'

const WIDTH = 1600
const HEIGHT = 1000
const HORIZON = 668 // where the city meets the water
const ROAD = 722 // where the wet road begins
const SUN = { x: 800, y: 430, radius: 292 }

const CROWN: Leaf[] = [
  { angle: 178, length: 300, droop: 190 }, { angle: 156, length: 325, droop: 130 }, { angle: 128, length: 300, droop: 60 },
  { angle: 62, length: 300, droop: 60 }, { angle: 32, length: 335, droop: 135 }, { angle: 6, length: 310, droop: 200 },
  { angle: -32, length: 240, droop: 220 }, { angle: 212, length: 240, droop: 225 }, { angle: 244, length: 170, droop: 190 }, { angle: -62, length: 170, droop: 190 },
]
const BACK_LEAVES: Leaf[] = [
  { angle: 168, length: 270, droop: 250 }, { angle: 108, length: 255, droop: 50 }, { angle: 78, length: 260, droop: 45 },
  { angle: 46, length: 290, droop: 150 }, { angle: -8, length: 280, droop: 270 }, { angle: 228, length: 200, droop: 230 }, { angle: -46, length: 200, droop: 230 },
]

/** The tallest towers stand beside the form, not behind it. */
const NEAR: Tower[] = [
  { x: 196, width: 66, height: 92, style: 'block' }, { x: 270, width: 54, height: 148, style: 'glass' }, { x: 332, width: 70, height: 118, style: 'setback' },
  { x: 410, width: 56, height: 214, style: 'glass' }, { x: 472, width: 78, height: 322, style: 'crown' }, { x: 556, width: 56, height: 236, style: 'slant' },
  { x: 620, width: 82, height: 132, style: 'block' }, { x: 712, width: 64, height: 96, style: 'glass' }, { x: 790, width: 74, height: 112, style: 'setback' }, { x: 876, width: 84, height: 138, style: 'block' },
  { x: 968, width: 60, height: 248, style: 'glass' }, { x: 1036, width: 84, height: 340, style: 'setback' }, { x: 1128, width: 54, height: 222, style: 'slant' },
  { x: 1190, width: 72, height: 150, style: 'block' }, { x: 1270, width: 56, height: 168, style: 'crown' }, { x: 1334, width: 76, height: 96, style: 'glass' },
]
const FAR: Tower[] = [
  { x: 20, width: 84, height: 82, style: 'block' }, { x: 112, width: 58, height: 132, style: 'setback' }, { x: 178, width: 76, height: 104, style: 'glass' }, { x: 262, width: 50, height: 196, style: 'crown' },
  { x: 356, width: 66, height: 176, style: 'block' }, { x: 436, width: 52, height: 262, style: 'glass' }, { x: 530, width: 64, height: 214, style: 'setback' }, { x: 596, width: 52, height: 286, style: 'crown' },
  { x: 660, width: 76, height: 178, style: 'glass' }, { x: 748, width: 56, height: 222, style: 'block' }, { x: 818, width: 70, height: 168, style: 'slant' }, { x: 912, width: 54, height: 282, style: 'setback' },
  { x: 1008, width: 62, height: 206, style: 'glass' }, { x: 1094, width: 52, height: 268, style: 'crown' }, { x: 1160, width: 74, height: 172, style: 'block' }, { x: 1246, width: 52, height: 208, style: 'glass' },
  { x: 1312, width: 70, height: 126, style: 'setback' }, { x: 1398, width: 58, height: 150, style: 'block' }, { x: 1470, width: 90, height: 88, style: 'glass' },
]
const LAMPS = [{ x: 186, size: 1.26 }, { x: 398, size: 0.84 }, { x: 1202, size: 0.84 }, { x: 1414, size: 1.26 }]
const SHORE_LIGHTS = Array.from({ length: 46 }, (_, i) => 24 + i * 34.5)
const RAYS = [[-64, 5], [-47, 8], [-31, 4], [-12, 7], [9, 5], [26, 9], [44, 4], [61, 7]]
const DUST = Array.from({ length: 26 }, (_, i) => ({
  left: (i * 37.7) % 100, top: 18 + ((i * 53.3) % 70), size: 2 + ((i * 7) % 4), seconds: 13 + ((i * 11) % 12), wait: -((i * 5) % 17),
}))

/** One sheet of the picture. Sheets move by different amounts, which gives the scene its depth. */
function Layer({ depth, className = '', children }: { depth: number; className?: string; children: ReactNode }) {
  return (
    <svg className={`dusk-layer ${className}`} style={{ '--depth': depth }} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="xMidYMid slice">
      {children}
    </svg>
  )
}

function City({ towers, look }: { towers: Tower[]; look: 'near' | 'far' }) {
  return (
    <g className={`city-${look}`}>
      {towers.map((tower) => {
        const shapes = drawTower(tower, HORIZON, SUN.x)
        return (
          <g key={tower.x}>
            <path className="tower-roof" d={shapes.roof} />
            <path className="tower-body" d={shapes.body} />
            <path className="tower-unlit" d={shapes.unlit} />
            <path className="tower-floors" d={shapes.floors} />
            <path className="tower-shade" d={shapes.shade} />
            <path className="tower-lit" d={shapes.lit} />
            <path className="tower-rim" d={shapes.rim} />
          </g>
        )
      })}
    </g>
  )
}

/** Blinking lights on the spires. They have a sheet of their own, so that the city behind them is drawn only once. */
function Beacons() {
  return NEAR.map((tower) => {
    const { beacon } = drawTower(tower, HORIZON, SUN.x)
    return beacon && <circle key={tower.x} className="tower-beacon" cx={beacon.x} cy={beacon.y} r="2.800" />
  })
}

type Tone = 'front' | 'middle' | 'far'

/** A tall palm. Its colours come from `tone`: nearer trees are darker. */
function Palm({ x, y, scale, lean, height, tone }: { x: number; y: number; scale: number; lean: number; height: number; tone: Tone }) {
  const [top, foot] = [9, 17]
  const bend = lean * 0.2
  const isSunOnRight = x < SUN.x
  const trunk = `M${-top},0 Q${bend - top - 2},${height * 0.5} ${lean - foot},${height} L${lean + foot},${height} Q${bend + top + 3},${height * 0.5} ${top},0 Z`
  const lightSide = isSunOnRight
    ? `M${top - 4},0 Q${bend + top - 2},${height * 0.5} ${lean + foot - 6},${height} L${lean + foot},${height} Q${bend + top + 3},${height * 0.5} ${top},0 Z`
    : `M${4 - top},0 Q${bend - top + 3},${height * 0.5} ${lean - foot + 6},${height} L${lean - foot},${height} Q${bend - top - 2},${height * 0.5} ${-top},0 Z`
  // The scars that old leaves leave behind
  const rings = Array.from({ length: Math.floor(height / 17) }, (_, i) => {
    const t = (i + 1) / (height / 17)
    const middle = 2 * (1 - t) * t * bend + t * t * lean
    const half = top + (foot - top) * t - 1
    return `M${(middle - half).toFixed(1)},${(t * height).toFixed(1)}q${half.toFixed(1)},5 ${(half * 2).toFixed(1)},0`
  }).join('')
  return (
    <g transform={`translate(${x},${y}) scale(${scale})`} className={`palm-${tone}`}>
      <g className="palm-back">{BACK_LEAVES.map((leaf) => <path key={leaf.angle} d={leafPath(leaf)} />)}</g>
      <path className="palm-trunk" d={trunk} />
      <path className="palm-light" d={lightSide} />
      <path className="palm-rings" d={rings} />
      <g className="palm-crown">{CROWN.map((leaf) => <path key={leaf.angle} d={leafPath(leaf)} />)}</g>
    </g>
  )
}

function Streetlight({ x, size }: { x: number; size: number }) {
  const arm = x < SUN.x ? 1 : -1
  return (
    <g transform={`translate(${x},${ROAD + 30}) scale(${size * arm},${size})`}>
      <ellipse cx="34" cy="8" rx="74" ry="11" fill="url(#dusk-lamp)" opacity="0.5" />
      <path d="M-2.500,0 L-1.400,-176 Q0,-196 24,-196 L40,-195 L40,-192 L25,-192.500 Q3,-192 2,-174 L2.500,0 Z" fill="#3a0f55" />
      <rect x="-5.500" y="-10" width="11" height="12" rx="2" fill="#3a0f55" />
      <path d="M28,-196 h20 l-3,5 h-14 Z" fill="#3a0f55" />
      <ellipse cx="38" cy="-190" rx="7" ry="2.200" fill="#fff8e4" />
      <path d="M32,-190 h12 L82,2 H-6 Z" fill="url(#dusk-cone)" />
      <circle className="lamp-glow" cx="38" cy="-188" r="42" fill="url(#dusk-lamp)" />
    </g>
  )
}

function Paints() {
  return (
    <svg className="dusk-paints">
      <defs>
        <linearGradient id="dusk-sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e93a8a" /><stop offset="0.36" stopColor="#ff5d88" /><stop offset="0.7" stopColor="#ff8a72" /><stop offset="1" stopColor="#ffba7c" />
        </linearGradient>
        <radialGradient id="dusk-sun" cx="0.5" cy="0.42" r="0.6">
          <stop offset="0" stopColor="#fffefa" /><stop offset="0.6" stopColor="#fff4d8" /><stop offset="1" stopColor="#ffdba2" />
        </radialGradient>
        <radialGradient id="dusk-glow">
          <stop offset="0.36" stopColor="#fff1c9" stopOpacity="0.95" /><stop offset="0.52" stopColor="#ffd29b" stopOpacity="0.55" /><stop offset="1" stopColor="#ff8f80" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="dusk-ray" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff3d0" stopOpacity="0.5" /><stop offset="1" stopColor="#ffd6a8" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="dusk-cloud-fade" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" /><stop offset="0.55" stopColor="#fff" stopOpacity="0.7" /><stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <mask id="dusk-cloud-mask"><rect x="-200" width="2000" height="560" fill="url(#dusk-cloud-fade)" /></mask>
        <filter id="dusk-clouds" x="0" y="0" width="1" height="1">
          <feTurbulence type="fractalNoise" baseFrequency="0.0019 0.0115" numOctaves="5" seed="11" />
          <feColorMatrix values="0 0 0 0 1  0 0 0 0 0.79  0 0 0 0 0.74  2.700 0 0 0 -1.290" />
        </filter>

        <linearGradient id="tower-near" gradientUnits="userSpaceOnUse" x1="0" y1="330" x2="0" y2={HORIZON}>
          <stop offset="0" stopColor="#7c1d74" /><stop offset="0.6" stopColor="#a82c80" /><stop offset="1" stopColor="#dd5a8c" />
        </linearGradient>
        <linearGradient id="tower-far" gradientUnits="userSpaceOnUse" x1="0" y1="380" x2="0" y2={HORIZON}>
          <stop offset="0" stopColor="#dd5a90" /><stop offset="1" stopColor="#fb9690" />
        </linearGradient>
        <linearGradient id="dusk-mist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ff9f8f" stopOpacity="0" /><stop offset="1" stopColor="#ffb69c" stopOpacity="0.9" />
        </linearGradient>
        <linearGradient id="dusk-sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#f2719a" /><stop offset="1" stopColor="#a52f86" /></linearGradient>
        <linearGradient id="dusk-road" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#9a3088" /><stop offset="0.4" stopColor="#57206f" /><stop offset="1" stopColor="#250a42" />
        </linearGradient>
        <linearGradient id="dusk-dry" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#8c2580" stopOpacity="0.12" /><stop offset="0.5" stopColor="#5a1a70" stopOpacity="0.46" /><stop offset="1" stopColor="#1d0637" stopOpacity="0.92" />
        </linearGradient>
        <radialGradient id="dusk-shine">
          <stop offset="0" stopColor="#ffe9c6" stopOpacity="0.85" /><stop offset="0.5" stopColor="#ffa7a0" stopOpacity="0.42" /><stop offset="1" stopColor="#ff6f9a" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="dusk-lamp">
          <stop offset="0" stopColor="#fff6dc" stopOpacity="0.95" /><stop offset="0.24" stopColor="#ffdb9c" stopOpacity="0.5" /><stop offset="1" stopColor="#ffb36b" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="dusk-cone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffe7b5" stopOpacity="0.32" /><stop offset="1" stopColor="#ffd08a" stopOpacity="0" /></linearGradient>
        <linearGradient id="dusk-streak" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffe9bd" stopOpacity="0.75" /><stop offset="1" stopColor="#ffc07a" stopOpacity="0" /></linearGradient>
        <linearGradient id="dusk-near" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#340a4c" /><stop offset="1" stopColor="#561766" /></linearGradient>
        <radialGradient id="dusk-edge" cx="0.5" cy="0.46" r="0.78"><stop offset="0.6" stopColor="#3a0a4e" stopOpacity="0" /><stop offset="1" stopColor="#21043a" stopOpacity="0.62" /></radialGradient>

        {/* Wet asphalt: small waves bend the mirror image, then it blurs downwards. */}
        <filter id="dusk-wet" x="0" y="0" width="1" height="1">
          <feTurbulence type="fractalNoise" baseFrequency="0.006 0.055" numOctaves="3" seed="4" result="waves" />
          <feDisplacementMap in="SourceGraphic" in2="waves" scale="26" xChannelSelector="R" yChannelSelector="G" />
          <feGaussianBlur stdDeviation="1.800 5" />
        </filter>
        <filter id="dusk-grit" x="0" y="0" width="1" height="1">
          <feTurbulence type="fractalNoise" baseFrequency="0.02 0.16" numOctaves="4" seed="9" />
          <feColorMatrix values="0 0 0 0 1  0 0 0 0 0.75  0 0 0 0 0.85  1.500 0 0 0 -0.720" />
        </filter>
        <filter id="dusk-soft" x="-0.2" y="-0.2" width="1.400" height="1.400"><feGaussianBlur stdDeviation="5" /></filter>
        <clipPath id="dusk-road-only"><rect x="-60" y={ROAD} width={WIDTH + 120} height={HEIGHT - ROAD + 40} /></clipPath>
        <clipPath id="dusk-sea-only"><rect x="-60" y={HORIZON} width={WIDTH + 120} height={ROAD - HORIZON} /></clipPath>
      </defs>
    </svg>
  )
}

/** Turns a drawing upside down at a height, and presses it flat by `press`. */
const mirror = (height: number, press: number) => `translate(0,${height * (1 + press)}) scale(1,${-press})`

const PALM_BASE = ROAD + 46

/**
 * The picture behind sign-in: sunset over Byte City, palms on both sides and a
 * wet road that mirrors everything. Its middle stays calm, for the form.
 */
export const DuskScene = memo(function DuskScene() {
  return (
    <div className="dusk" aria-hidden>
      <Paints />
      <Layer depth={3}>
        <g id="dusk-sky-part">
          <rect x="-60" y="-40" width={WIDTH + 120} height={HORIZON + 60} fill="url(#dusk-sky)" />
        </g>
      </Layer>
      <Layer depth={4} className="dusk-clouds"><g mask="url(#dusk-cloud-mask)"><rect x="-200" width="2000" height="560" filter="url(#dusk-clouds)" /></g></Layer>
      <Layer depth={5}>
        <g id="dusk-sun-part">
          <circle cx={SUN.x} cy={SUN.y} r={SUN.radius * 2.150} fill="url(#dusk-glow)" />
          <circle cx={SUN.x} cy={SUN.y} r={SUN.radius} fill="url(#dusk-sun)" />
        </g>
      </Layer>
      <Layer depth={7}><g id="dusk-far-part"><City towers={FAR} look="far" /><rect x="-60" y={HORIZON - 230} width={WIDTH + 120} height="230" fill="url(#dusk-mist)" /></g></Layer>
      <Layer depth={11}>
        <g id="dusk-near-part">
          <City towers={NEAR} look="near" />
          <rect x="-60" y={HORIZON - 120} width={WIDTH + 120} height="120" fill="url(#dusk-mist)" opacity="0.8" />
          {SHORE_LIGHTS.map((x) => <circle key={x} cx={x} cy={HORIZON - 3} r="5" fill="url(#dusk-lamp)" />)}
        </g>
      </Layer>
      <Layer depth={11}><Beacons /></Layer>
      <Layer depth={4} className="dusk-rays">
        {RAYS.map(([angle, spread]) => (
          <path key={angle} transform={`rotate(${angle} ${SUN.x} ${SUN.y})`} d={`M${SUN.x},${SUN.y} L${SUN.x - spread * 9},${SUN.y + 760} L${SUN.x + spread * 9},${SUN.y + 760} Z`} fill="url(#dusk-ray)" />
        ))}
      </Layer>

      <Layer depth={14}>
        <rect x="-60" y={HORIZON} width={WIDTH + 120} height={ROAD - HORIZON + 2} fill="url(#dusk-sea)" />
        <g clipPath="url(#dusk-sea-only)">
          <g filter="url(#dusk-wet)" opacity="0.6"><g transform={mirror(HORIZON, 0.24)}><use href="#dusk-sky-part" /><use href="#dusk-sun-part" /><use href="#dusk-far-part" /><use href="#dusk-near-part" /></g></g>
          <rect x="-60" y={HORIZON} width={WIDTH + 120} height={ROAD - HORIZON} filter="url(#dusk-grit)" opacity="0.55" />
        </g>

        <rect x="-60" y={ROAD} width={WIDTH + 120} height={HEIGHT - ROAD + 40} fill="url(#dusk-road)" />
        <g clipPath="url(#dusk-road-only)">
          <g filter="url(#dusk-wet)" opacity="0.86"><g transform={mirror(ROAD - 20, 0.6)}><use href="#dusk-sky-part" /><use href="#dusk-sun-part" /><use href="#dusk-far-part" /><use href="#dusk-near-part" /></g></g>
          <rect x="-60" y={ROAD} width={WIDTH + 120} height={HEIGHT - ROAD + 40} fill="url(#dusk-dry)" />
          <rect x="-60" y={ROAD} width={WIDTH + 120} height={HEIGHT - ROAD + 40} filter="url(#dusk-grit)" opacity="0.2" />
          <ellipse cx={SUN.x} cy={ROAD + 76} rx="330" ry="210" fill="url(#dusk-shine)" />
          <path d={`M800,640 L-500,${HEIGHT} M800,640 L180,${HEIGHT} M800,640 L1420,${HEIGHT} M800,640 L2100,${HEIGHT} M-60,772 H1660 M-60,856 H1660`} stroke="#2b0a49" strokeWidth="2.500" opacity="0.5" fill="none" />
          <path d="M-60,774.500 H1660 M-60,858.500 H1660" stroke="#ffb0c4" strokeWidth="1.200" opacity="0.35" />
          {/* The sun is behind the palms, so their shadows fall towards us and outwards. */}
          <g className="dusk-shadow">
            <g transform={`translate(${-PALM_BASE * 0.62 * 0.5},${PALM_BASE * 1.500}) matrix(1,0,0.310,-0.500,0,0)`}><use href="#dusk-palm-left" /></g>
            <g transform={`translate(${PALM_BASE * 0.62 * 0.5},${PALM_BASE * 1.500}) matrix(1,0,-0.310,-0.500,0,0)`}><use href="#dusk-palm-right" /></g>
          </g>
          {LAMPS.map(({ x, size }) => <rect key={x} x={x + (x < SUN.x ? 38 : -38) * size - 7} y={ROAD + 36} width="14" height={190 * size} fill="url(#dusk-streak)" filter="url(#dusk-soft)" />)}
        </g>
        <rect x="-60" y={ROAD - 2} width={WIDTH + 120} height="6" fill="#5b1a6c" />
        <rect x="-60" y={ROAD - 3} width={WIDTH + 120} height="2" fill="#ffd0c0" opacity="0.9" />
        {LAMPS.map((lamp) => <Streetlight key={lamp.x} {...lamp} />)}
      </Layer>

      <Layer depth={20}>
        <g id="dusk-palm-left"><Palm x={318} y={206} scale={0.62} lean={-30} height={(PALM_BASE - 206) / 0.62} tone="middle" /></g>
        <g id="dusk-palm-right"><Palm x={1322} y={186} scale={0.66} lean={30} height={(PALM_BASE - 186) / 0.66} tone="middle" /></g>
      </Layer>
      <Layer depth={34} className="dusk-sway"><Palm x={112} y={128} scale={1.02} lean={-52} height={920} tone="front" /></Layer>
      <Layer depth={34} className="dusk-sway dusk-sway-right"><Palm x={1498} y={104} scale={1.060} lean={46} height={920} tone="front" /></Layer>

      <Layer depth={0}><rect width={WIDTH} height={HEIGHT} fill="url(#dusk-edge)" /></Layer>
      {DUST.map(({ left, top, size, seconds, wait }) => (
        <i key={`${left}-${top}`} className="dust" style={{ left: `${left}%`, top: `${top}%`, width: size, height: size, animationDuration: `${seconds}s`, animationDelay: `${wait}s` }} />
      ))}
    </div>
  )
})
