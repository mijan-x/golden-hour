import { Link, useParams } from 'react-router-dom'
import { FreezeCard } from '../components/FreezeCard'
import { Icon } from '../components/Icon'
import { MoneyBar } from '../components/MoneyBar'
import { MoneyMap } from '../components/MoneyMap'
import { Doubts, Receipt } from '../components/Receipt'
import { Stages } from '../components/Stages'
import { Timeline } from '../components/Timeline'
import { Crest, Flags, Hero, Loaded, Panel, StatusTag } from '../components/ui'
import { bankOf, cityMinute, dollars, OUTCOMES, realTime, taka, words } from '../lib/format'
import { useUser } from '../lib/session'
import type { CaseDetail, Step, User } from '../lib/types'
import { useLive } from '../lib/useLive'

export function CasePage() {
  const { id } = useParams()
  const { data, error, reload } = useLive<CaseDetail>(`/cases/${id}`)
  return (
    <>
      <p className="back"><Link to="/cases">All cases</Link></p>
      <Loaded data={data} error={error}>{(found) => <CaseView item={found} reload={reload} />}</Loaded>
    </>
  )
}

function CaseView({ item, reload }: { item: CaseDetail; reload: () => void }) {
  const user = useUser()
  const decisions = keyDecisions(item.steps)
  const doubts = [...new Set(item.steps.flatMap((step) => step.detail.unsure ?? []))]
  return (
    <>
      <CaseHero item={item} />
      <Stages item={item} />
      {item.banks.length > 1 && user.bank && <WhyVisible item={item} user={user} />}
      {doubts.length > 0 && <Doubts doubts={doubts} />}
      {item.kind === 'THEFT' && <Panel title="Where the money went" icon="search"><MoneyMap map={item.map} /></Panel>}

      <div className="case-columns">
        <div>
          <Panel title="Why the system decided this" icon="rule" className="panel-plain">
            {decisions.map((step) => (
              <Receipt key={step.id} step={step} caseId={item.id} onCorrected={reload} mayCorrect={mayCorrect(step, user)} />
            ))}
            {decisions.length === 0 && <p className="note">No decision yet. The system is still collecting facts.</p>}
          </Panel>
          <CaseResults item={item} />
        </div>
        <Panel title={`Every step (${item.steps.length})`} icon="clock"><Timeline steps={item.steps} /></Panel>
      </div>
    </>
  )
}

function CaseHero({ item }: { item: CaseDetail }) {
  const isTheft = item.kind === 'THEFT'
  return (
    <Hero
      title={`${item.case ?? `Case ${item.id}`}: ${isTheft ? headline(item) : 'request to lift a freeze'}`}
      saved={isTheft && item.stolen > 0 ? item.frozen / item.stolen : undefined}
      aside={(
        <dl className="hero-numbers">
          <div><dt>Opened</dt><dd>{cityMinute(item.opened_at)}</dd></div>
          <div><dt>Closed</dt><dd>{item.closed_at ? cityMinute(item.closed_at) : 'Still open'}</dd></div>
          <div><dt>AI cost</dt><dd>{dollars(item.llm_cost_usd)}</dd></div>
        </dl>
      )}
    >
      <p>{item.summary}</p>
      <p className="hero-tags"><StatusTag code={item.outcome ?? item.status} looks={OUTCOMES} /><Flags urgent={item.urgent} unsure={item.unsure} />{item.banks.map((bank) => <Crest key={bank} bank={bank} />)}</p>
      {isTheft && <MoneyBar stolen={item.stolen} frozen={item.frozen} cashedOut={item.cashed_out} />}
    </Hero>
  )
}

/** What came out of the case: freezes, links to other victims, and what we wrote to people. */
function CaseResults({ item }: { item: CaseDetail }) {
  return (
    <>
      {item.freezes.length > 0 && (
        <Panel title="Freezes in this case" icon="freeze" className="panel-plain">
          <div className="freeze-grid">{item.freezes.map((freeze) => <FreezeCard key={freeze.freeze_id} freeze={freeze} />)}</div>
        </Panel>
      )}
      {item.linked.length > 0 && (
        <Panel title="Linked cases" icon="link">
          <ul className="plain-list">
            {item.linked.map((link) => (
              <li key={`${link.id}-${link.account}`}>
                <Link to={`/cases/${link.id}`}>{link.case ?? `#${link.id}`}</Link> sent money to the same account, {link.account}.{' '}
                {link.outcome && <StatusTag code={link.outcome} looks={OUTCOMES} />}
              </li>
            ))}
          </ul>
        </Panel>
      )}
      {item.message_to_caller && <Panel title="What we told the caller" icon="message"><p className="speech">{item.message_to_caller}</p></Panel>}
      {item.report_to_bank && <Panel title="Report to the bank" icon="documents"><p className="long-text">{item.report_to_bank}</p></Panel>}
      {item.corrections.length > 0 && (
        <Panel title="Officer corrections" icon="person">
          <ul className="plain-list">
            {item.corrections.map((fix) => (
              <li key={fix.id}><strong>{fix.account} should be {words(fix.should_be).toLowerCase()}.</strong> {fix.reason} <span className="quiet block">{fix.written_by}, {realTime(fix.at)}</span></li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  )
}

/** Explains a case that crosses banks: what this bank has to do with it, and what stays hidden. */
function WhyVisible({ item, user }: { item: CaseDetail; user: User }) {
  const own = Object.entries(item.map.accounts).filter(([, info]) => info.bank === user.bank)
  const victims = own.filter(([, info]) => info.verdict === 'VICTIM').map(([account]) => account)
  const reached = own.filter(([, info]) => info.verdict !== 'VICTIM').map(([account]) => account)
  const reasons = [
    victims.length > 0 && `money was taken from your account ${victims.join(', ')}`,
    reached.length > 0 && `the money reached your account ${reached.join(', ')}`,
  ].filter(Boolean)
  return (
    <p className="why-visible">
      <Icon name="eye" size={24} />
      <span><strong>Why you can see this:</strong> {reasons.length > 0 ? reasons.join(', and ') : 'your bank is involved in this case'}.
      {' '}Other banks' account numbers, customers' words and reasons stay hidden. You see only what you need to follow the money.</span>
    </p>
  )
}

function headline(item: CaseDetail) {
  if (item.stolen === 0) return 'looking for the payment'
  if (item.frozen >= item.stolen) return `all ${taka(item.stolen)} is frozen`
  return `${taka(item.frozen)} of ${taka(item.stolen)} is frozen`
}

/** All decisions, plus the newest judgement of each account that no decision covers. */
function keyDecisions(steps: Step[]): Step[] {
  const decisions = steps.filter((step) => step.kind === 'DECISION')
  const decided = new Set(decisions.map((step) => step.detail.account))
  const newest = new Map<string | undefined, Step>()
  for (const step of steps) {
    if (step.kind === 'ASSESSMENT' && !decided.has(step.detail.account)) newest.set(step.detail.account, step)
  }
  return [...decisions, ...newest.values()]
}

/** The server accepts a correction only for the officer's own bank, and only after a judgement. */
const mayCorrect = (step: Step, user: User) =>
  user.role === 'OFFICER' && Boolean(step.detail.signals && step.detail.account) && bankOf(step.detail.account!) === user.bank
