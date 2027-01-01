import { taka } from '../lib/format'

/** Where the stolen money is now: held, taken out as cash, or still able to move. */
export function MoneyBar({ stolen, frozen, cashedOut }: { stolen: number; frozen: number; cashedOut: number }) {
  if (stolen <= 0) return null
  const held = Math.min(frozen, stolen)
  const gone = Math.min(cashedOut, stolen - held)
  const parts = [
    { name: 'Frozen', amount: held, look: 'held' },
    { name: 'Taken out as cash', amount: gone, look: 'gone' },
    { name: 'Not frozen', amount: stolen - held - gone, look: 'loose' },
  ].filter((part) => part.amount > 0)
  return (
    <div className="money-bar">
      <div className="money-bar-track" aria-hidden>
        {parts.map((part) => <span key={part.look} className={`money-${part.look}`} style={{ flexGrow: part.amount }} />)}
      </div>
      <ul>
        {parts.map((part) => <li key={part.look}><i className={`money-${part.look}`} aria-hidden />{part.name} <strong>{taka(part.amount)}</strong></li>)}
      </ul>
    </div>
  )
}
