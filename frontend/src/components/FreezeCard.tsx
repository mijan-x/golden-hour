import { Link } from 'react-router-dom'
import { bankName, cityMinute, FREEZE_STATUS, taka } from '../lib/format'
import type { Freeze } from '../lib/types'
import { Icon } from './Icon'
import { Chips, Crest, DocumentLinks, StatusTag } from './ui'

export const isHolding = (freeze: Freeze) => ['ACTIVE', 'STARTING', 'UNDER_REVIEW'].includes(freeze.status)

export function FreezeCard({ freeze, showCase = false }: { freeze: Freeze; showCase?: boolean }) {
  return (
    <article className={isHolding(freeze) ? 'freeze' : 'freeze freeze-over'}>
      <header>
        <span className="freeze-icon"><Icon name="freeze" size={26} /></span>
        <p><strong>{taka(freeze.amount)}</strong><span>in {freeze.account}</span></p>
        <StatusTag code={freeze.status} looks={FREEZE_STATUS} />
      </header>
      <dl>
        <div><dt>Bank</dt><dd><Crest bank={freeze.bank} /> {bankName(freeze.bank)}</dd></div>
        <div><dt>Lasts</dt><dd>{freeze.kind === 'PERMANENT' ? 'Permanently' : `Until ${cityMinute(freeze.expires_at)}, unless we confirm it`}</dd></div>
        <div><dt>Allowed by</dt><dd><DocumentLinks ids={[freeze.document]} /></dd></div>
        <div><dt>Evidence</dt><dd><Chips items={freeze.evidence} /></dd></div>
      </dl>
      {showCase && <Link to={`/cases/${freeze.case_id}`}>Open case {freeze.case ?? `#${freeze.case_id}`}</Link>}
    </article>
  )
}
