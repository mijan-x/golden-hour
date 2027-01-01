/** Designs the towers of Byte City. Each tower becomes a few paths, so that thousands of windows stay fast. */

type Style = 'glass' | 'setback' | 'crown' | 'slant' | 'block'

export interface Tower {
  x: number
  width: number
  height: number
  style: Style
}

interface Tier {
  x: number
  width: number
  top: number
  bottom: number
}

export interface TowerShapes {
  body: string
  /** The wall that faces away from the sun. */
  shade: string
  /** The edge that catches the sun. */
  rim: string
  floors: string
  lit: string
  unlit: string
  roof: string
  beacon?: { x: number; y: number }
}

const CELL = { x: 7.5, y: 10 }
const WINDOW = { width: 4.6, height: 6 }

/** The same "random" number every time, so that the city never flickers. */
function chance(a: number, b: number, c: number) {
  const value = Math.sin(a * 127.1 + b * 311.7 + c * 74.7) * 43758.5453
  return value - Math.floor(value)
}

const box = (x: number, y: number, width: number, height: number) => `M${x.toFixed(1)},${y.toFixed(1)}h${width.toFixed(1)}v${height.toFixed(1)}h${(-width).toFixed(1)}z`

/** A tower is a stack of tiers that get narrower towards the top. */
function tiersOf({ x, width, height, style }: Tower, ground: number): Tier[] {
  const tier = (share: number, from: number, to: number): Tier => ({
    x: x + (width * (1 - share)) / 2, width: width * share, top: ground - height * to, bottom: ground - height * from,
  })
  if (style === 'setback') return [tier(1, 0, 0.55), tier(0.8, 0.55, 0.82), tier(0.58, 0.82, 1)]
  if (style === 'crown') return [tier(1, 0, 0.84), tier(0.74, 0.84, 0.92), tier(0.46, 0.92, 1)]
  return [tier(1, 0, 1)]
}

export function drawTower(tower: Tower, ground: number, sunX: number): TowerShapes {
  const shapes: TowerShapes = { body: '', shade: '', rim: '', floors: '', lit: '', unlit: '', roof: '' }
  const isSunOnRight = tower.x + tower.width / 2 < sunX
  const tiers = tiersOf(tower, ground)

  for (const { x, width, top, bottom } of tiers) {
    const height = bottom - top
    const shaded = width * 0.3
    shapes.body += box(x, top, width, height)
    shapes.shade += box(isSunOnRight ? x : x + width - shaded, top, shaded, height)
    shapes.rim += box(isSunOnRight ? x + width - 1.8 : x, top, 1.8, height) + box(x, top, width, 1.4)

    const columns = Math.floor((width - 6) / CELL.x)
    const rows = Math.floor((height - 8) / CELL.y)
    const margin = (width - columns * CELL.x) / 2
    for (let row = 0; row < rows; row++) {
      const y = top + 6 + row * CELL.y
      if (tower.style === 'glass' || row % 6 === 5) shapes.floors += box(x, y + WINDOW.height + 1.6, width, 0.9)
      const busy = chance(tower.x, row, 1) // some floors still work late, others are empty
      for (let column = 0; column < columns; column++) {
        const isLit = chance(tower.x + column, row, 2) < 0.1 + busy * 0.42
        shapes[isLit ? 'lit' : 'unlit'] += box(x + margin + column * CELL.x + 1.4, y, WINDOW.width, WINDOW.height)
      }
    }
  }

  const peak = tiers[tiers.length - 1]
  const middle = peak.x + peak.width / 2
  if (tower.style === 'slant') {
    const rise = tower.width * 0.42
    const high = isSunOnRight ? peak.x + peak.width : peak.x
    shapes.body += `M${peak.x},${peak.top + 1}L${high},${peak.top - rise}L${peak.x + peak.width},${peak.top + 1}z`
    shapes.rim += `M${peak.x},${peak.top}L${high},${peak.top - rise}v2L${peak.x},${peak.top + 2}z`
  } else if (tower.style === 'crown' || tower.style === 'setback') {
    const spire = tower.height * 0.16
    shapes.roof += `M${middle - 2.2},${peak.top}L${middle - 0.6},${peak.top - spire}h1.2L${middle + 2.2},${peak.top}z`
    shapes.beacon = { x: middle, y: peak.top - spire }
  } else {
    // Lift housing, cooling units and a mast
    shapes.roof += box(peak.x + peak.width * 0.18, peak.top - 9, peak.width * 0.34, 9) + box(peak.x + peak.width * 0.62, peak.top - 5, peak.width * 0.2, 5)
    shapes.roof += box(peak.x + peak.width * 0.32, peak.top - 26, 1.4, 18)
  }
  return shapes
}
