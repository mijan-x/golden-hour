import { useState, type FocusEvent, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useActivity, type JudgedAccount, type Transfer } from '../lib/activity'
import { bankName, OUTCOMES, realTime, taka } from '../lib/format'
import { useRun } from '../lib/run'
import { useSession, useUser } from '../lib/session'
import type { CaseSummary } from '../lib/types'
import { Icon, type IconName } from './Icon'
import { Popover } from './Popover'
import { Crest, Flags } from './ui'

export function TopBar() {
  return (
    <header className="topbar">
      <Search />
      <RunPicker />
      <Notifications />
      <Profile />
    </header>
  )
}

interface Result {
  key: string
  icon: IconName
  title: string
  note: string
  path: string
}

const MOST_RESULTS = 7

function findAll(text: string, cases: CaseSummary[], accounts: JudgedAccount[], transfers: Transfer[]): Result[] {
  const wanted = text.trim().toLowerCase()
  if (!wanted) return []
  const has = (...fields: (string | null)[]) => fields.some((field) => field?.toLowerCase().includes(wanted))
  return [
    ...cases.filter((item) => has(item.case, item.summary, ...item.banks.map(bankName), OUTCOMES[item.outcome ?? item.status]?.label ?? null))
      .map((item): Result => ({ key: `case ${item.id}`, icon: 'cases', title: item.case ?? `#${item.id}`, note: item.summary ?? 'Being read', path: `/cases/${item.id}` })),
    ...accounts.filter((found) => has(found.account, bankName(found.bank)))
      .map((found): Result => ({ key: `account ${found.key}`, icon: 'person', title: found.account, note: `${bankName(found.bank)}, in case ${found.caseName}`, path: `/cases/${found.caseId}` })),
    ...transfers.filter((found) => has(found.ref))
      .map((found): Result => ({ key: `transfer ${found.ref}`, icon: 'transfers', title: found.ref, note: `${taka(found.amount)}, in case ${found.caseName}`, path: `/cases/${found.caseId}` })),
  ].slice(0, MOST_RESULTS)
}

function Search() {
  const { cases, accounts, transfers } = useActivity()
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const results = findAll(text, cases ?? [], accounts, transfers)

  const open = (result: Result | undefined) => {
    if (!result) return
    setText('')
    navigate(result.path)
  }
  const submit = (event: FormEvent) => { event.preventDefault(); open(results[0]) }
  const leave = (event: FocusEvent<HTMLFormElement>) => { if (!event.currentTarget.contains(event.relatedTarget)) setText('') }

  return (
    <form className="search" role="search" onSubmit={submit} onBlur={leave} onKeyDown={(event) => { if (event.key === 'Escape') setText('') }}>
      <Icon name="search" />
      <input type="search" aria-label="Search" placeholder="Search a case, account, transfer or bank" value={text} onChange={(event) => setText(event.target.value)} />
      {text.trim() && (
        <ul className="popover-panel search-results">
          {results.map((result) => (
            <li key={result.key}><button type="button" onClick={() => open(result)}><Icon name={result.icon} /><span><strong>{result.title}</strong><small>{result.note}</small></span></button></li>
          ))}
          {results.length === 0 && <li className="quiet">Nothing in this run matches “{text.trim()}”.</li>}
        </ul>
      )}
    </form>
  )
}

function RunPicker() {
  const { runs, chosen, choose } = useRun()
  if (runs.length === 0) return null
  return (
    <select className="run-picker" aria-label="Run on screen" value={chosen ?? ''} onChange={(event) => choose(event.target.value ? Number(event.target.value) : null)}>
      <option value="">Newest run ({runs[0].run})</option>
      {runs.map((run) => <option key={run.id} value={run.id}>{run.run}, {realTime(run.started)}</option>)}
    </select>
  )
}

/** Open cases that are urgent or unsure. The AI works on them by itself: this only tells people. */
function Notifications() {
  const { cases } = useActivity()
  const waiting = (cases ?? []).filter((item) => item.status !== 'CLOSED' && (item.urgent || item.unsure))
  return (
    <Popover label={`Notifications, ${waiting.length} to look at`} button={<><Icon name="bell" size={22} />{waiting.length > 0 && <b className="count">{waiting.length}</b>}</>}>
      {(close) => (
        <>
          <h2>To keep an eye on</h2>
          {waiting.length === 0 && <p className="quiet">No open case is urgent or unsure right now.</p>}
          <ul>
            {waiting.map((item) => (
              <li key={item.id}><Link to={`/cases/${item.id}`} onClick={close}><strong>{item.case ?? `#${item.id}`}</strong> <Flags urgent={item.urgent} unsure={item.unsure} /><small>{item.summary}</small></Link></li>
            ))}
          </ul>
        </>
      )}
    </Popover>
  )
}

function Profile() {
  const user = useUser()
  const { signOut } = useSession()
  return (
    <Popover className="profile" label="Your account" button={<>
      {user.bank ? <Crest bank={user.bank} size="large" /> : <span className="avatar">{user.name.charAt(0).toUpperCase()}</span>}
      <span><strong>{user.name}</strong><small>{user.bank_name ?? 'Administrator'}</small></span>
    </>}>
      {() => <><p><strong>{user.name}</strong><small>{user.email}</small></p><button className="button button-quiet" onClick={() => void signOut()}><Icon name="out" size={18} />Sign out</button></>}
    </Popover>
  )
}
