/** The shapes that the backend sends. Keep them equal to backend/app/portal. */

export type BankId = 'BCB' | 'DOEL' | 'NEON' | 'OHB' | 'SKY'
export type Access = 'READY' | 'PENDING' | 'SUSPENDED'

export interface User {
  name: string
  email: string
  role: 'ADMIN' | 'OFFICER'
  bank: BankId | null
  bank_name: string | null
  access: Access
}

export interface Run {
  id: number
  run: string
  status: string
  started: string
  ends_at: string | null
}

export interface CaseSummary {
  id: number
  case: string | null
  run_id: number
  kind: 'THEFT' | 'RELEASE'
  status: string
  outcome: string | null
  opened_at: string
  closed_at: string | null
  banks: string[]
  summary: string | null
  stolen: number
  frozen: number
  cashed_out: number
  urgent: boolean
  unsure: boolean
  llm_cost_usd: number
}

export interface Signal {
  code: string
  points: number
  reason: string
}

/** Empty fields are left out by the backend, so every field may be missing. */
export interface StepDetail {
  account?: string
  account_type?: string
  amount?: number
  score?: number
  /** From this score, the system freezes the account. It is lower for an account that the owner reported. */
  freeze_at?: number
  verdict?: Verdict
  signals?: string[]
  against_account?: Signal[]
  for_account?: Signal[]
  reason?: string
  rule?: string
  documents?: string[]
  evidence?: string[]
  rejected_options?: string[]
  unsure?: string[]
  hidden?: string
  text?: string
  error?: string
  message_to_caller?: string
  report_to_bank?: string
  [other: string]: unknown
}

export interface Step {
  id: number
  time: string | null
  kind: string
  title: string
  detail: StepDetail
}

export interface Freeze {
  freeze_id: string
  case_id: number
  case: string | null
  account: string
  bank: string
  amount: number
  kind: 'TEMPORARY' | 'PERMANENT'
  status: string
  document: string
  started_at: string | null
  expires_at: string | null
  evidence: string[]
}

export type Verdict = 'VICTIM' | 'INVOLVED' | 'UNSURE' | 'INNOCENT'

export interface MapAccount {
  bank: string
  verdict: Verdict
  score: number
  remaining: number
  frozen: number
}

export interface Flow {
  ref: string
  at: string
  amount: number
  from_account: string
  to_account: string
  to_bank: string
}

export interface MoneyMapData {
  accounts: Record<string, MapAccount>
  flows: Flow[]
  cashed_out: number
}

export interface Correction {
  id: number
  case_id: number
  bank: string
  account: string
  should_be: 'INNOCENT' | 'INVOLVED'
  reason: string
  written_by: string
  at: string
}

export interface CaseDetail extends CaseSummary {
  steps: Step[]
  freezes: Freeze[]
  map: MoneyMapData
  linked: { id: number; case: string | null; account: string; outcome: string | null }[]
  message_to_caller: string | null
  report_to_bank: string | null
  corrections: Correction[]
}

export interface AnsweredMessage {
  id: number
  message: string
  at: string
  bank: string
  text: string
  reply: string | null
  summary: string | null
  steps: Step[]
}

export interface Notice {
  id: number
  text: string
  written_by: string
  updated_at: string
}

export interface DocumentInfo {
  id: string
  issuer: string
  title: string
  effective: string | null
  replaces: string | null
  replaced: boolean
}

export interface BankDocument extends DocumentInfo {
  text: string
}

export interface BankStatus {
  id: BankId
  name: string
  status: 'NOT_JOINED' | 'PENDING' | 'APPROVED' | 'SUSPENDED'
  connected_in_latest_run: boolean
  officers: { id: number; name: string; email: string; approved: boolean }[]
}

export interface Recovery {
  time: string | null
  title: string
  seconds_away?: number
  missed_events?: number
  open_cases?: number
}

export interface RunOverview {
  run: { id: number; run: string; status: string; ends_at: string | null }
  engine_running: boolean
  events_waiting: number
  messages: number
  cases: number
  outcomes: Record<string, number>
  stolen: number
  frozen: number
  released: number
  by_bank: Record<string, number>
  llm_cost_usd: number
  llm_calls: number
  llm_by_purpose: Record<string, { calls: number; cost_usd: number; failed: number }>
  recoveries: Recovery[]
}

/** Before the first run there is nothing to count yet. */
export type Overview = RunOverview | { run: null; engine_running: boolean }

export interface Problems {
  actions: { time: string | null; case_id: number | null; title: string; error: string | null }[]
  events_waiting: { n: number; kind: string; error: string }[]
  llm_failures: { purpose: string; at: string; case_id: number | null }[]
}
