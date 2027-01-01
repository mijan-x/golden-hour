import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { get, type ApiError } from './api'
import { useRun } from './run'
import type { CaseDetail, CaseSummary, Signal, Verdict } from './types'
import { useLive } from './useLive'

/** What we think of the account that money reached: high is involved, medium is unsure, low is innocent. */
export type Risk = 'high' | 'medium' | 'low' | 'unknown'

export interface Transfer {
  ref: string
  at: string
  amount: number
  from: string
  to: string
  risk: Risk
  caseId: number
  caseName: string
}

export interface JudgedAccount {
  key: string
  account: string
  bank: string
  score: number
  risk: Risk
  frozen: number
  signals: Signal[]
  caseId: number
  caseName: string
}

interface Activity {
  cases?: CaseSummary[]
  error?: ApiError
  transfers: Transfer[]
  accounts: JudgedAccount[]
}

const RISK_OF: Partial<Record<Verdict, Risk>> = { INVOLVED: 'high', UNSURE: 'medium', INNOCENT: 'low' }
const ORDER: Record<Risk, number> = { high: 3, medium: 2, low: 1, unknown: 0 }
export const CASH = 'CASH'

const nameOf = (item: CaseSummary) => item.case ?? `#${item.id}`

/** A hidden account number, such as NB-••71, can stand for two accounts, so it only counts inside its case. */
const keyOf = (account: string, item: CaseSummary) => (account.includes('•') ? `${account} in ${item.id}` : account)

function transfersOf(cases: CaseDetail[]): Transfer[] {
  const found = new Map<string, Transfer>()
  for (const item of cases) {
    for (const flow of item.map.flows) {
      const judged = item.map.accounts[flow.to_account === CASH ? flow.from_account : flow.to_account]
      const risk = (judged && RISK_OF[judged.verdict]) ?? 'unknown'
      const known = found.get(flow.ref) // linked cases follow the same payment
      if (known && ORDER[known.risk] >= ORDER[risk]) continue
      found.set(flow.ref, {
        ref: flow.ref, at: flow.at, amount: flow.amount, from: flow.from_account, to: flow.to_account, risk, caseId: item.id, caseName: nameOf(item),
      })
    }
  }
  return [...found.values()].sort((a, b) => b.at.localeCompare(a.at))
}

function accountsOf(cases: CaseDetail[]): JudgedAccount[] {
  const found = new Map<string, JudgedAccount>()
  for (const item of cases) {
    for (const [account, info] of Object.entries(item.map.accounts)) {
      const risk = RISK_OF[info.verdict]
      if (!risk) continue // the victim isn't judged
      const newest = item.steps.findLast((step) => step.detail.account === account && step.detail.signals)?.detail
      const key = keyOf(account, item)
      const known = found.get(key)
      if (known && known.score >= info.score) continue
      found.set(key, {
        key, account, bank: info.bank, score: info.score, risk, frozen: info.frozen,
        signals: [...(newest?.against_account ?? []), ...(newest?.for_account ?? [])], caseId: item.id, caseName: nameOf(item),
      })
    }
  }
  return [...found.values()].sort((a, b) => ORDER[b.risk] - ORDER[a.risk] || b.score - a.score)
}

/** Loads the details of every case once, and again only while a case can still change. */
function useDetails(cases: CaseSummary[] | undefined) {
  const [details, setDetails] = useState<Record<number, CaseDetail>>({})
  const isBusy = useRef(false)
  useEffect(() => {
    const old = (cases ?? []).filter((item) => {
      const known = details[item.id]
      return !known || item.status !== 'CLOSED' || known.status !== item.status || known.frozen !== item.frozen
    })
    if (old.length === 0 || isBusy.current) return
    isBusy.current = true
    void Promise.allSettled(old.map((item) => get<CaseDetail>(`/cases/${item.id}`))).then((answers) => {
      const fresh = answers.flatMap((answer) => (answer.status === 'fulfilled' ? [[answer.value.id, answer.value] as const] : []))
      isBusy.current = false
      setDetails((known) => ({ ...known, ...Object.fromEntries(fresh) }))
    })
    // `cases` is a new list after every refresh, which is when we look again.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [cases])
  return useMemo(() => (cases ?? []).flatMap((item) => details[item.id] ?? []), [cases, details])
}

const ActivityContext = createContext<Activity | null>(null)

/** One shared, live picture of the run, for the dashboard, the search and the notifications. */
export function ActivityProvider({ children }: { children: ReactNode }) {
  const { query } = useRun()
  const { data: cases, error } = useLive<CaseSummary[]>(`/cases${query}`)
  const details = useDetails(cases)
  const activity = useMemo(() => ({ cases, error, transfers: transfersOf(details), accounts: accountsOf(details) }), [cases, error, details])
  return <ActivityContext value={activity}>{children}</ActivityContext>
}

export function useActivity() {
  const activity = useContext(ActivityContext)
  if (!activity) throw new Error('useActivity needs an ActivityProvider')
  return activity
}
