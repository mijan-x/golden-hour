import { cityTime, words, type Tone } from '../lib/format'
import type { Signal, Step } from '../lib/types'
import { Icon, type IconName } from './Icon'
import { Chips, DocumentLinks } from './ui'

/** How each kind of step is named, drawn and coloured. */
const KINDS: Record<string, { name: string; icon: IconName; tone?: Tone }> = {
  READ: { name: 'Read', icon: 'message' },
  OPENED: { name: 'Opened', icon: 'cases' },
  MESSAGE: { name: 'Message', icon: 'message' },
  LOOKUP: { name: 'Looked up', icon: 'search' },
  STATEMENT: { name: 'Statement', icon: 'answers' },
  CHECK: { name: 'Checked', icon: 'check' },
  ASSESSMENT: { name: 'Judged', icon: 'rule' },
  WAITING: { name: 'Waiting', icon: 'clock', tone: 'warn' },
  LIMIT: { name: 'Limit', icon: 'lock' },
  DECISION: { name: 'Decided', icon: 'act', tone: 'open' },
  ACTION: { name: 'Asked', icon: 'out' },
  RESULT: { name: 'Result', icon: 'check', tone: 'ice' },
  SEEN: { name: 'Seen', icon: 'eye' },
  LAPSED: { name: 'Freeze ended', icon: 'clock', tone: 'bad' },
  RULE_CHANGE: { name: 'Rule changed', icon: 'documents', tone: 'warn' },
  LINKED: { name: 'Linked', icon: 'link' },
  PROBLEM: { name: 'Problem', icon: 'failed', tone: 'bad' },
  RECOVERY: { name: 'Recovered', icon: 'recover', tone: 'good' },
  CLOSED: { name: 'Closed', icon: 'check', tone: 'good' },
  ENDED: { name: 'Run ended', icon: 'clock' },
  REPLIED: { name: 'Replied', icon: 'answers', tone: 'good' },
}

/** Every step in order, with its city time. A step opens to show what is behind it. */
export function Timeline({ steps }: { steps: Step[] }) {
  return (
    <ol className="timeline">
      {steps.map((step) => {
        const kind = KINDS[step.kind] ?? { name: words(step.kind), icon: 'check' }
        const line = (
          <>
            <span className="step-icon"><Icon name={kind.icon} size={17} /></span>
            <span className="step-words"><small><b>{kind.name}</b> <time>{cityTime(step.time)}</time></small>{step.title}</span>
          </>
        )
        return (
          <li key={step.id} className={`tone-${kind.tone ?? 'calm'}`}>
            {Object.keys(step.detail).length > 0
              ? <details><summary>{line}</summary><StepDetails step={step} /></details>
              : <div className="step-plain">{line}</div>}
          </li>
        )
      })}
    </ol>
  )
}

/** Fields with a name that an officer understands. The rest of a step is shown by its own name. */
const NAMES: Record<string, string> = {
  text: 'Words of the caller', translation: 'In English', freeze_at: 'We freeze from', unsure: 'Unsure about', rejected_options: 'What we rejected', against_account: 'Points to theft',
  for_account: 'Points to innocence', message_to_caller: 'Message to the caller', report_to_bank: 'Report to the bank',
  hidden: 'Hidden', error: 'Error from the bank', request: 'What we sent', still_there: 'Still there (Tk)',
  stolen_money_received: 'Stolen money received (Tk)', amount: 'Amount (Tk)',
}

function StepDetails({ step }: { step: Step }) {
  const fields = Object.entries(step.detail).filter(([name]) => name !== 'signals')
  return (
    <dl className="facts step-details">
      {fields.map(([name, value]) => (
        <div key={name}>
          <dt>{NAMES[name] ?? words(name)}</dt>
          <dd><Value name={name} value={value} /></dd>
        </div>
      ))}
    </dl>
  )
}

function Value({ name, value }: { name: string; value: unknown }) {
  if (name === 'documents') return <DocumentLinks ids={value as string[]} />
  if (name === 'against_account' || name === 'for_account') {
    return <ul>{(value as Signal[]).map((s) => <li key={s.code + s.reason}>{s.reason} ({Math.abs(s.points)} points)</li>)}</ul>
  }
  if (Array.isArray(value)) {
    const items = value.map((item) => (typeof item === 'object' ? JSON.stringify(item) : String(item)))
    return items.some((item) => item.length > 24) ? <ul>{items.map((item) => <li key={item}>{item}</li>)}</ul> : <Chips items={items} />
  }
  if (value !== null && typeof value === 'object') {
    const filled = Object.entries(value).filter(([, item]) => item !== null && item !== '' && !(Array.isArray(item) && item.length === 0))
    return <ul className="pairs">{filled.map(([key, item]) => <li key={key}><span>{words(key)}</span> {typeof item === 'object' ? JSON.stringify(item) : String(item)}</li>)}</ul>
  }
  if (name === 'verdict') return words(String(value))
  return <span className="long-text">{typeof value === 'number' ? value.toLocaleString('en-US') : String(value)}</span>
}
