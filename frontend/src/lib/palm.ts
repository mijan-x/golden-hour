/** Draws the leaves of a palm tree as SVG paths, so that the tree stays sharp at any size. */

interface Point {
  x: number
  y: number
}

export interface Leaf {
  /** Direction in degrees: 0 points right, 90 points up. */
  angle: number
  length: number
  /** How far the tip hangs down. */
  droop: number
}

const LEAFLETS = 30
const round = (value: number) => Math.round(value * 10) / 10
const at = ({ x, y }: Point) => `${round(x)},${round(y)}`

/** One leaf: a bent stem with thin leaflets on both sides, pulled down by their weight. */
export function leafPath({ angle, length, droop }: Leaf): string {
  const radians = (angle * Math.PI) / 180
  const bend = { x: Math.cos(radians) * length * 0.55, y: -Math.sin(radians) * length * 0.62 }
  const tip = { x: Math.cos(radians) * length, y: -Math.sin(radians) * length * 0.72 + droop }
  const stem = (t: number): Point => ({
    x: 2 * (1 - t) * t * bend.x + t * t * tip.x,
    y: 2 * (1 - t) * t * bend.y + t * t * tip.y,
  })

  const shapes: string[] = []
  for (let i = 1; i <= LEAFLETS; i++) {
    const t = 0.06 + (i / LEAFLETS) * 0.94
    const [from, to] = [stem(t - 0.05), stem(t)]
    const size = Math.hypot(to.x - from.x, to.y - from.y) || 1
    const along = { x: (to.x - from.x) / size, y: (to.y - from.y) / size }
    // Short at the crown and at the tip, and a little uneven, like a real leaf.
    const reach = length * (0.07 + 0.25 * Math.sin(Math.PI * Math.min(t * 0.92 + 0.08, 1)) ** 0.8) * (0.86 + ((i * 37) % 10) / 36)
    for (const side of [-1, 1]) {
      const pull = { x: along.x * 0.95 - along.y * side * 0.5, y: along.y * 0.95 + along.x * side * 0.5 + 0.8 }
      const strength = Math.hypot(pull.x, pull.y)
      const end = { x: to.x + (pull.x / strength) * reach, y: to.y + (pull.y / strength) * reach }
      // Both sides turn the same way round. Otherwise they would cut holes where they overlap.
      shapes.push(side > 0 ? `M${at(from)}L${at(to)}L${at(end)}Z` : `M${at(to)}L${at(from)}L${at(end)}Z`)
    }
  }

  const thick = length * 0.016
  const middle = stem(0.5)
  shapes.push(`M${-thick},0Q${at({ x: middle.x * 1.02, y: middle.y * 1.06 - thick })} ${at(stem(1))}Q${at({ x: middle.x * 1.02, y: middle.y * 1.06 + thick })} ${thick},${thick}Z`)
  return shapes.join('')
}
