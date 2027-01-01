import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { ApiError } from '../lib/api'
import { bankName, mayRead, type Look, type Tone } from '../lib/format'
import { useUser } from '../lib/session'
import { CityScene } from './CityScene'
import { Icon, type IconName } from './Icon'

/** The top of a page: its title and the most important fact, with a hint of the city at sunset. */
export function Hero({ title, saved, children, aside }: { title: string; saved?: number; children?: ReactNode; aside?: ReactNode }) {
  return (
    <header className="hero">
      <CityScene saved={saved} />
      <div className="hero-words">
        <h1>{title}</h1>
        {children}
      </div>
      {aside && <div className="hero-aside">{aside}</div>}
    </header>
  )
}

export function Panel({ title, icon, aside, children, className = '' }: {
  title?: string
  icon?: IconName
  aside?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`panel ${className}`}>
      {title && <header className="panel-head"><h2>{icon && <Icon name={icon} />}{title}</h2>{aside}</header>}
      {children}
    </section>
  )
}

export function Tile({ icon, label, value, note, tone = 'calm' }: { icon: IconName; label: string; value: ReactNode; note?: ReactNode; tone?: Tone }) {
  return (
    <div className={`tile tone-${tone}`}>
      <span className="tile-icon"><Icon name={icon} size={24} /></span>
      <div><p>{label}</p><strong>{value}</strong>{note && <small>{note}</small>}</div>
    </div>
  )
}

/** Looks up a status code, and still shows one that we don't know yet. */
export function StatusTag({ code, looks }: { code: string; looks: Record<string, Look> }) {
  const look = looks[code] ?? { label: code, tone: 'calm' }
  return <span className={`tag tone-${look.tone}`}>{look.label}</span>
}

/** Urgent and unsure use a symbol as well as a colour, so they work on any projector. */
export function Flags({ urgent, unsure }: { urgent: boolean; unsure: boolean }) {
  return (
    <>
      {urgent && <span className="flag tone-bad"><Icon name="act" size={16} />Urgent</span>}
      {unsure && <span className="flag tone-warn"><Icon name="unsure" size={16} />Unsure</span>}
    </>
  )
}

/** A bank's badge. Its colour only helps the eye: the name is always beside it or in its label. */
export function Crest({ bank, size = 'small' }: { bank: string; size?: 'small' | 'large' }) {
  return <span className={`crest crest-${bank} crest-${size}`} title={bankName(bank)}>{size === 'large' ? bankName(bank).split(' ').map((word) => word[0]).join('').slice(0, 3) : bank}</span>
}

/** One place for the loading, error and empty states of every list and page. */
export function Loaded<T>({ data, error, empty, children }: {
  data: T | undefined
  error?: ApiError
  empty?: string
  children: (data: T) => ReactNode
}) {
  if (data === undefined) return error ? <p className="note tone-bad" role="alert">{error.message}</p> : <p className="note">Loading…</p>
  const isEmpty = Array.isArray(data) && data.length === 0
  return (
    <>
      {error && <p className="note tone-warn" role="status">Connection lost. This is the last data we received. Trying again…</p>}
      {isEmpty && empty ? <p className="note">{empty}</p> : children(data)}
    </>
  )
}

export function DocumentLinks({ ids }: { ids: string[] }) {
  const user = useUser()
  return (
    <span className="chips">
      {ids.map((id) => mayRead(id, user)
        ? <Link key={id} className="chip" to={`/documents/${id}`}><Icon name="documents" size={15} />{id}</Link>
        : <span key={id} className="chip">{id}</span>)}
    </span>
  )
}

export function Chips({ items }: { items: string[] }) {
  return <span className="chips">{items.map((item) => <span key={item} className="chip">{item}</span>)}</span>
}

/** Simple bars that compare a few amounts. */
export function Bars({ rows }: { rows: { name: ReactNode; key: string; amount: number; shown: string; tone?: Tone }[] }) {
  const most = Math.max(...rows.map((row) => row.amount), Number.EPSILON)
  return (
    <ul className="bars">
      {rows.map((row) => (
        <li key={row.key} className={`tone-${row.tone ?? 'open'}`}>
          <span>{row.name}</span><strong>{row.shown}</strong>
          <i><b style={{ width: `${(row.amount / most) * 100}%` }} /></i>
        </li>
      ))}
    </ul>
  )
}
