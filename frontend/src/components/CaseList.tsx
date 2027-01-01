import { Link } from 'react-router-dom'
import { cityMinute, dollars, OUTCOMES, taka } from '../lib/format'
import type { CaseSummary } from '../lib/types'
import { Crest, Flags, StatusTag } from './ui'

/** One row for each case. The ring shows how much of the stolen money is frozen. */
export function CaseList({ cases }: { cases: CaseSummary[] }) {
  return (
    <ul className="case-list">
      {cases.map((item) => (
        <li key={item.id}>
          <Link to={`/cases/${item.id}`} className={item.urgent ? 'case-row case-row-urgent' : 'case-row'}>
            <SavedRing item={item} />
            <div className="case-what">
              <p><strong>{item.case ?? `#${item.id}`}</strong><StatusTag code={item.outcome ?? item.status} looks={OUTCOMES} /><Flags urgent={item.urgent} unsure={item.unsure} /></p>
              <p className="case-summary">{item.summary ?? 'Being read'}</p>
            </div>
            <div className="case-money"><Money item={item} /></div>
            <div className="case-banks">{item.banks.map((bank) => <Crest key={bank} bank={bank} />)}</div>
            <div className="case-time"><strong>{cityMinute(item.opened_at)}</strong><small>AI {dollars(item.llm_cost_usd)}</small></div>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function Money({ item }: { item: CaseSummary }) {
  if (item.stolen > 0) return <><strong>{taka(item.frozen)}</strong><small>frozen of {taka(item.stolen)}</small></>
  if (item.kind === 'RELEASE') return <><strong>Release</strong><small>asks to lift a freeze</small></>
  if (item.status === 'CLOSED') return <><strong>No theft</strong><small>nothing to freeze</small></>
  return <><strong>No amount yet</strong><small>looking for the payment</small></>
}

const ROUND = 2 * Math.PI * 20

function SavedRing({ item }: { item: CaseSummary }) {
  const share = item.stolen > 0 ? Math.min(item.frozen / item.stolen, 1) : 0
  return (
    <svg className="ring" viewBox="0 0 52 52" role="img" aria-label={item.stolen > 0 ? `${Math.round(share * 100)}% is frozen` : 'No stolen amount'}>
      <circle cx="26" cy="26" r="20" className="ring-back" />
      {share > 0 && <circle cx="26" cy="26" r="20" className="ring-front" strokeDasharray={`${share * ROUND} ${ROUND}`} transform="rotate(-90 26 26)" />}
      <text x="26" y="31">{item.stolen > 0 ? `${Math.round(share * 100)}%` : '–'}</text>
    </svg>
  )
}
