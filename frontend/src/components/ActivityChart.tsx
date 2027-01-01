import { useEffect, useRef, useState } from 'react'
import type { Risk, Transfer } from '../lib/activity'
import { cityMinute, count, taka } from '../lib/format'

const SERIES: { risk: Risk; name: string }[] = [
  { risk: 'high', name: 'To involved accounts' },
  { risk: 'medium', name: 'To unsure accounts' },
  { risk: 'low', name: 'To innocent accounts' },
  { risk: 'unknown', name: 'Not judged yet' },
]
const HEIGHT = 340
const EDGE = { left: 58, right: 8, top: 14, bottom: 30 }
const MOST_BARS = 22

interface Bar {
  start: number
  amounts: Record<Risk, number>
  total: number
  transfers: number
}

const minuteOf = (at: string) => Math.floor(Date.parse(at) / 60000)
/** City time has its own zone, so we read the clock from a transfer and count minutes from there. */
const clockAt = (minute: number, sample: Transfer) => {
  const [hours, minutes] = cityMinute(sample.at).split(':').map(Number)
  const total = (((hours * 60 + minutes + minute - minuteOf(sample.at)) % 1440) + 1440) % 1440
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

function barsOf(transfers: Transfer[]) {
  const minutes = transfers.map((transfer) => minuteOf(transfer.at))
  const [first, last] = [Math.min(...minutes), Math.max(...minutes)]
  const size = [1, 2, 5, 10, 15, 30, 60].find((step) => (last - first + 1) / step <= MOST_BARS) ?? 120
  const from = Math.floor(first / size) * size
  const bars = Array.from({ length: Math.floor((last - from) / size) + 1 }, (_, i): Bar => ({
    start: from + i * size, amounts: { high: 0, medium: 0, low: 0, unknown: 0 }, total: 0, transfers: 0,
  }))
  transfers.forEach((transfer, i) => {
    const bar = bars[Math.floor((minutes[i] - from) / size)]
    bar.amounts[transfer.risk] += transfer.amount
    bar.total += transfer.amount
    bar.transfers += 1
  })
  return { bars, size }
}

/** A round top for the scale, such as 50,000 or 200,000. */
function roundUp(amount: number) {
  const unit = 10 ** Math.floor(Math.log10(amount))
  return [1, 2, 2.5, 5, 10].map((step) => step * unit).find((top) => top >= amount) ?? amount
}

const short = (amount: number) => (amount >= 1000 ? `${amount / 1000}k` : String(amount))

/** How much money moved in the cases, minute by minute, and where it went. */
export function ActivityChart({ transfers }: { transfers: Transfer[] }) {
  const frame = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(640)
  const [active, setActive] = useState<number | null>(null)

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(300, entry.contentRect.width)))
    observer.observe(frame.current!)
    return () => observer.disconnect()
  }, [])

  const { bars, size } = barsOf(transfers)
  const top = roundUp(Math.max(...bars.map((bar) => bar.total)))
  const plot = { width: width - EDGE.left - EDGE.right, height: HEIGHT - EDGE.top - EDGE.bottom }
  const step = plot.width / bars.length
  const thickness = Math.min(step * 0.64, 34)
  const yOf = (amount: number) => EDGE.top + plot.height * (1 - amount / top)
  const labelEvery = Math.ceil(bars.length / Math.max(2, Math.floor(width / 84)))
  const used = SERIES.filter(({ risk }) => bars.some((bar) => bar.amounts[risk] > 0))
  const shown = active === null ? undefined : bars[active]

  return (
    <div className="chart" ref={frame}>
      <ul className="legend">{used.map(({ risk, name }) => <li key={risk}><i className={`risk-${risk}`} />{name}</li>)}</ul>
      <svg width={width} height={HEIGHT} role="img" aria-label={`Money moved in every ${count(size, 'minute')}. The table of transfers holds the same numbers.`} onPointerLeave={() => setActive(null)}>
        {[0, 0.25, 0.5, 0.75, 1].map((share) => (
          <g key={share}>
            <line className={share === 0 ? 'chart-base' : 'chart-grid'} x1={EDGE.left} x2={width - EDGE.right} y1={yOf(top * share)} y2={yOf(top * share)} />
            <text className="chart-label" x={EDGE.left - 10} y={yOf(top * share) + 5} textAnchor="end">{short(top * share)}</text>
          </g>
        ))}
        {bars.map((bar, i) => {
          const middle = EDGE.left + step * (i + 0.5)
          let below = 0
          return (
            <g key={bar.start} className={active !== null && active !== i ? 'chart-dim' : ''}>
              {SERIES.filter(({ risk }) => bar.amounts[risk] > 0).map(({ risk }) => {
                const [bottom, end] = [yOf(below), yOf(below + bar.amounts[risk])]
                below += bar.amounts[risk]
                const isTop = below === bar.total
                return <rect key={risk} className={`risk-${risk}`} x={middle - thickness / 2} y={end} width={thickness} height={Math.max(bottom - end - (isTop && below === bar.amounts[risk] ? 0 : 2), 2)} rx={isTop ? 4 : 1} />
              })}
              {i % labelEvery === 0 && <text className="chart-label" x={middle} y={HEIGHT - 8} textAnchor="middle">{clockAt(bar.start, transfers[0])}</text>}
              <rect x={middle - step / 2} y={EDGE.top} width={step} height={plot.height} fill="transparent" onPointerEnter={() => setActive(bar.total > 0 ? i : null)} />
            </g>
          )
        })}
      </svg>
      {shown && (
        <div className="chart-tip" style={{ left: Math.min(Math.max(EDGE.left + step * (active! + 0.5), 110), width - 110) }}>
          <strong>{clockAt(shown.start, transfers[0])}</strong> {taka(shown.total)} in {count(shown.transfers, 'transfer')}
          {SERIES.filter(({ risk }) => shown.amounts[risk] > 0).map(({ risk, name }) => <span key={risk}><i className={`risk-${risk}`} />{name}: {taka(shown.amounts[risk])}</span>)}
        </div>
      )}
    </div>
  )
}
