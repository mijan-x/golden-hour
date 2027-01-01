import { Link } from 'react-router-dom'
import type { JudgedAccount, Risk } from '../lib/activity'
import { bankName, count, RISKS, taka } from '../lib/format'
import { signalName } from '../lib/signals'
import { Icon, type IconName } from './Icon'
import { Bars, StatusTag } from './ui'

const ICONS: Record<Risk, IconName> = { high: 'failed', medium: 'unsure', low: 'check', unknown: 'clock' }

/** One line for each judged account: its risk, its score, and what was done. */
export function Alerts({ accounts }: { accounts: JudgedAccount[] }) {
  return (
    <ul className="alerts">
      {accounts.map((found) => (
        <li key={found.key}>
          <Link to={`/cases/${found.caseId}`}>
            <span className={`alert-icon tone-${RISKS[found.risk].tone}`}><Icon name={ICONS[found.risk]} /></span>
            <span className="alert-words"><strong>{found.account}</strong><small>{bankName(found.bank)}, case {found.caseName}</small>
              <small>{found.frozen > 0 ? `${taka(found.frozen)} frozen` : strongest(found)}</small></span>
            <span className="alert-risk"><StatusTag code={found.risk} looks={RISKS} /><small>{found.score} of 100</small></span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

function strongest(found: JudgedAccount) {
  const sign = found.risk === 'low' ? -1 : 1
  const main = [...found.signals].sort((a, b) => sign * (b.points - a.points))[0]
  return main ? signalName(main.code) : 'No reason recorded'
}

const LEVELS: Risk[] = ['high', 'medium', 'low']

/** How many accounts are at each level, and which facts the AI's view rests on. */
export function RiskAnalysis({ accounts, most = 5 }: { accounts: JudgedAccount[]; most?: number }) {
  const at = (risk: Risk) => accounts.filter((found) => found.risk === risk).length
  return (
    <div className="risk">
      <div className="risk-bar" role="img" aria-label={LEVELS.map((risk) => `${at(risk)} ${RISKS[risk].label}`).join(', ')}>
        {LEVELS.filter((risk) => at(risk) > 0).map((risk) => <i key={risk} className={`risk-${risk}`} style={{ flexGrow: at(risk) }} />)}
      </div>
      <ul className="risk-levels">{LEVELS.map((risk) => <li key={risk}><i className={`risk-${risk}`} /><strong>{at(risk)}</strong> {RISKS[risk].label.toLowerCase()}</li>)}</ul>
      <Facts title="What raised suspicion" accounts={accounts} raises most={most} />
      <Facts title="What cleared accounts" accounts={accounts} raises={false} most={most} />
    </div>
  )
}

function Facts({ title, accounts, raises, most }: { title: string; accounts: JudgedAccount[]; raises: boolean; most: number }) {
  const found = new Map<string, number>()
  for (const signal of accounts.flatMap((account) => account.signals)) {
    if (raises ? signal.points > 0 : signal.points < 0) found.set(signal.code, (found.get(signal.code) ?? 0) + 1)
  }
  if (found.size === 0) return null
  const rows = [...found].sort((a, b) => b[1] - a[1]).slice(0, most)
  return (
    <section>
      <h3>{title}</h3>
      <Bars rows={rows.map(([code, amount]) => ({ key: code, name: signalName(code), amount, shown: count(amount, 'account'), tone: raises ? 'open' : 'good' }))} />
    </section>
  )
}
