import { useEffect, useState } from 'react'
import { bankName, bankOf, cityMinute, taka, VERDICTS } from '../lib/format'
import type { Flow, MoneyMapData } from '../lib/types'
import { Icon } from './Icon'

const BOX = { width: 184, height: 100 }
const GAP = { x: 108, y: 64 }
const TOP = 72
const LANE_ABOVE_BOX = 20
const CASH = 'CASH'
const STEP_MS = 1100

interface Box {
  account: string
  column: number
  row: number
  x: number
  y: number
}

interface Line {
  path: string
  label: { x: number; y: number; besideLine?: boolean }
}

/** One column for each bank, in the order that the money reached them. */
function placeBoxes({ accounts }: MoneyMapData, flows: Flow[]) {
  const inOrder = [...new Set([...flows].sort((a, b) => a.at.localeCompare(b.at)).flatMap((flow) => [flow.from_account, flow.to_account]))]
  const columns: { bank: string; accounts: string[] }[] = []
  for (const account of inOrder) {
    const bank = accounts[account]?.bank ?? bankOf(account) ?? 'Unknown bank'
    const column = columns.find((c) => c.bank === bank)
    if (column) column.accounts.push(account)
    else columns.push({ bank, accounts: [account] })
  }

  const boxes = new Map<string, Box>()
  columns.forEach((column, c) => column.accounts.forEach((account, row) => boxes.set(account, {
    account, column: c, row, x: c * (BOX.width + GAP.x) + 4, y: TOP + row * (BOX.height + GAP.y),
  })))
  return { columns, boxes }
}

/** The line of one payment, and the place for its amount. */
function drawLine(from: Box, to: Box): Line {
  const middle = (box: Box) => box.y + BOX.height / 2
  const right = (box: Box) => box.x + BOX.width

  if (from.column === to.column && Math.abs(to.row - from.row) === 1) {
    const x = from.x + 40
    const [start, end] = to.row > from.row ? [from.y + BOX.height, to.y - 7] : [from.y, to.y + BOX.height + 7]
    return { path: `M${x},${start} L${x},${end}`, label: { x: x + 12, y: (start + end) / 2, besideLine: true } }
  }
  if (from.column === to.column) {
    const [x, start, end] = [right(from), middle(from), middle(to)]
    return { path: `M${x},${start} C${x + 60},${start} ${x + 60},${end} ${x + 7},${end}`, label: { x: x + 46, y: (start + end) / 2 } }
  }

  const way = to.column > from.column ? 1 : -1
  const start = { x: way > 0 ? right(from) : from.x, y: middle(from) }
  const end = { x: way > 0 ? to.x - 7 : right(to) + 7, y: middle(to) }
  if (Math.abs(to.column - from.column) === 1) {
    const bend = (end.x - start.x) / 2
    return {
      path: `M${start.x},${start.y} C${start.x + bend},${start.y} ${end.x - bend},${end.y} ${end.x},${end.y}`,
      label: { x: end.x - way * 44, y: end.y - (end.y - start.y) * 0.1 },
    }
  }
  // It passes other banks, so it runs in a lane above their boxes and never looks like their payment.
  const lane = to.y - LANE_ABOVE_BOX
  const [up, down] = [start.x + way * 16, end.x - way * 14]
  return {
    path: `M${start.x},${start.y} L${up},${start.y} L${up},${lane} L${down},${lane} L${down},${end.y} L${end.x},${end.y}`,
    label: { x: down - way * 48, y: lane },
  }
}

export function MoneyMap({ map }: { map: MoneyMapData }) {
  const inOrder = [...map.flows].sort((a, b) => a.at.localeCompare(b.at))
  const times = [...new Set(inOrder.map((flow) => flow.at))]
  const replay = useReplay(times.length)
  const now = times[replay.step]
  const isLive = replay.step === times.length - 1

  const flows = inOrder.filter((flow) => flow.to_account !== CASH) // cash shows on the account it left
  if (flows.length === 0) return <p className="quiet">No stolen payment has been found yet.</p>
  const { columns, boxes } = placeBoxes(map, flows)
  const rows = Math.max(...columns.map((column) => column.accounts.length))
  const width = columns.length * (BOX.width + GAP.x) - GAP.x + 8 + (rows > 2 ? 60 : 0)
  const height = TOP + rows * (BOX.height + GAP.y) - GAP.y + 4
  const lines = flows.map((flow) => ({
    flow, hasHappened: flow.at <= now, ...drawLine(boxes.get(flow.from_account)!, boxes.get(flow.to_account)!),
  }))

  return (
    <>
      <div className="money-map" tabIndex={0} aria-label="Money map. Scroll sideways to see every bank">
        <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', maxWidth: width * 1.15, minWidth: width * 0.85 }} role="img" aria-label={describe(map.flows)}>
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" /></marker>
          </defs>
          {columns.map((column, c) => (
            <text key={column.bank} className="map-bank" x={c * (BOX.width + GAP.x) + 4} y={22}>{bankName(column.bank)}</text>
          ))}
          {lines.map(({ flow, path, hasHappened }) => (
            <path key={flow.ref + flow.to_account} className={hasHappened ? 'map-flow' : 'map-flow map-later'} d={path} markerEnd="url(#arrow)" />
          ))}
          {[...boxes.values()].map((box) => <AccountBox key={box.account} box={box} map={map} now={now} isLive={isLive} />)}
          {lines.filter((line) => line.hasHappened).map(({ flow, label }) => (
            <text key={flow.ref + flow.to_account} className="map-amount" textAnchor={label.besideLine ? 'start' : 'middle'}>
              <tspan x={label.x} y={label.y - 7}>{taka(flow.amount)}</tspan>
              <tspan x={label.x} y={label.y + 17} className="map-time">{cityMinute(flow.at)}</tspan>
            </text>
          ))}
        </svg>
      </div>
      {times.length > 1 && (
        <div className="replay">
          <button className="button button-quiet" onClick={replay.toggle}><Icon name={replay.isPlaying ? 'pause' : 'play'} size={18} />{replay.isPlaying ? 'Pause' : 'Replay the theft'}</button>
          <input type="range" min={0} max={times.length - 1} value={replay.step} onChange={(event) => replay.goTo(Number(event.target.value))} aria-label="Time of the theft" aria-valuetext={cityMinute(now)} />
          <p aria-live="polite"><strong>{cityMinute(now)}</strong> {isLive ? 'Where the money is now' : happenedAt(inOrder, now)}</p>
        </div>
      )}
    </>
  )
}

/** Plays the payments one after another. At the last step, the map shows the newest state. */
function useReplay(length: number) {
  const [chosen, setChosen] = useState<number | null>(null)
  const [isPlaying, setIsPlaying] = useState(false)
  const last = length - 1
  const step = Math.min(chosen ?? last, last)

  useEffect(() => {
    if (!isPlaying) return
    const timer = setTimeout(() => {
      if (step + 1 >= last) {
        setChosen(null)
        setIsPlaying(false)
      } else setChosen(step + 1)
    }, STEP_MS)
    return () => clearTimeout(timer)
  }, [isPlaying, step, last])

  return {
    step,
    isPlaying,
    goTo: (next: number) => { setIsPlaying(false); setChosen(next === last ? null : next) },
    toggle: () => { if (!isPlaying && step === last) setChosen(0); setIsPlaying(!isPlaying) },
  }
}

function happenedAt(flows: Flow[], now: string) {
  return flows.filter((flow) => flow.at === now)
    .map((flow) => (flow.to_account === CASH ? `${taka(flow.amount)} leaves ${flow.from_account} as cash` : `${taka(flow.amount)} reaches ${flow.to_account}`)).join(', ')
}

function AccountBox({ box, map, now, isLive }: { box: Box; map: MoneyMapData; now: string; isLive: boolean }) {
  const info = map.accounts[box.account]
  const verdict = info ? VERDICTS[info.verdict] : undefined
  const past = map.flows.filter((flow) => flow.at <= now)
  const isReached = info?.verdict === 'VICTIM' || past.some((flow) => flow.to_account === box.account || flow.from_account === box.account)
  const lines = isLive ? linesNow(box.account, map) : linesThen(box.account, past)
  const isFrozen = isLive && Boolean(info?.frozen)
  return (
    <g transform={`translate(${box.x},${box.y})`} className={`map-box tone-${verdict?.tone ?? 'calm'} ${isReached ? '' : 'map-later'} ${isFrozen ? 'map-box-frozen' : ''}`}>
      <rect width={BOX.width} height={BOX.height} rx="10" />
      <text x="16" y="28" className="map-account">{box.account}</text>
      <text x="16" y="48" className="map-verdict">{verdict?.label ?? 'Not judged'}</text>
      {lines.map((line, i) => <text key={line.text} x="16" y={70 + i * 19} className={line.look}>{line.text}</text>)}
    </g>
  )
}

function linesNow(account: string, map: MoneyMapData) {
  const info = map.accounts[account]
  const cash = map.flows.filter((flow) => flow.from_account === account && flow.to_account === CASH).reduce((sum, flow) => sum + flow.amount, 0)
  const loose = Math.max((info?.remaining ?? 0) - (info?.frozen ?? 0), 0)
  const lines = [
    info?.verdict === 'VICTIM' && { text: 'Money taken from here', look: 'map-plain' },
    info?.frozen && { text: `${taka(info.frozen)} frozen`, look: 'map-frozen' },
    cash > 0 && { text: `${taka(cash)} taken as cash`, look: 'map-gone' },
    loose > 0 && { text: `${taka(loose)} not frozen`, look: 'map-plain' },
  ].filter((line) => typeof line === 'object')
  return lines.length > 0 ? lines.slice(0, 2) : [{ text: 'All of it moved on', look: 'map-plain' }]
}

/** Earlier in the replay we only know what had arrived, so we show nothing else. */
function linesThen(account: string, past: Flow[]) {
  const arrived = past.filter((flow) => flow.to_account === account).reduce((sum, flow) => sum + flow.amount, 0)
  return arrived > 0 ? [{ text: `${taka(arrived)} arrived`, look: 'map-plain' }] : []
}

const describe = (flows: Flow[]) =>
  'Path of the stolen money. ' + flows.map((f) => `${cityMinute(f.at)}: ${taka(f.amount)} from ${f.from_account} to ${f.to_account}`).join('. ')
