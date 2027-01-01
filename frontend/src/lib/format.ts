import type { BankId, User } from './types'

export const BANKS: Record<BankId, { name: string; prefix: string }> = {
  BCB: { name: 'Byte City Bank', prefix: 'BC-' },
  DOEL: { name: 'Doel Wallet', prefix: 'DW-' },
  NEON: { name: 'Neon Bank', prefix: 'NB-' },
  OHB: { name: 'Old Harbour Bank', prefix: 'OH-' },
  SKY: { name: 'Skyline Bank', prefix: 'SK-' },
}

export const bankName = (id: string) => BANKS[id as BankId]?.name ?? id

/** An account or a document starts with the letters of its bank. */
export const bankOf = (id: string) => Object.keys(BANKS).find((bank) => id.startsWith(BANKS[bank as BankId].prefix)) ?? null

export const taka = (amount: number) => `${amount.toLocaleString('en-US')} Tk`

export const count = (amount: number, thing: string) => `${amount} ${thing}${amount === 1 ? '' : 's'}`

export const dollars = (amount: number) => `$${amount.toFixed(amount !== 0 && amount < 0.01 ? 5 : 3)}`

/** City times already carry the city's own clock, so we show them as they are. */
export const cityTime = (at: string | null) => at?.slice(11, 19) ?? ''
export const cityMinute = (at: string | null) => at?.slice(11, 16) ?? ''

/** Real times come in UTC, sometimes without saying so. */
export function realTime(at: string) {
  const hasZone = /(Z|[+-]\d\d:\d\d)$/.test(at)
  return new Date(hasZone ? at : `${at}Z`).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export const words = (code: string) => {
  const text = code.replaceAll('_', ' ').toLowerCase()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** A bank reads its own documents and the city's. The server checks this too. */
export const mayRead = (documentId: string, user: User) => {
  const bank = bankOf(documentId)
  return user.role === 'ADMIN' || bank === null || bank === user.bank
}

export type Tone = 'good' | 'warn' | 'bad' | 'calm' | 'open' | 'ice'

export interface Look {
  label: string
  tone: Tone
}

export const OUTCOMES: Record<string, Look> = {
  INVESTIGATING: { label: 'Investigating', tone: 'open' },
  RECOVERED: { label: 'Money frozen', tone: 'ice' },
  PARTIAL: { label: 'Partly frozen', tone: 'warn' },
  LOST: { label: 'Money gone', tone: 'bad' },
  REJECTED: { label: 'Not proven as theft', tone: 'calm' },
  DUPLICATE: { label: 'Duplicate', tone: 'calm' },
  RELEASED: { label: 'Freeze lifted', tone: 'good' },
  RELEASE_REFUSED: { label: 'Freeze kept', tone: 'calm' },
}

export const FREEZE_STATUS: Record<string, Look> = {
  STARTING: { label: 'Starting', tone: 'open' },
  ACTIVE: { label: 'Active', tone: 'ice' },
  UNDER_REVIEW: { label: 'Must be confirmed again', tone: 'warn' },
  RELEASED: { label: 'Lifted', tone: 'calm' },
  LAPSED: { label: 'Ended by itself', tone: 'bad' },
}

export const BANK_STATUS: Record<string, Look> = {
  NOT_JOINED: { label: 'Not signed up', tone: 'calm' },
  PENDING: { label: 'Waiting for approval', tone: 'warn' },
  APPROVED: { label: 'Approved', tone: 'good' },
  SUSPENDED: { label: 'Suspended', tone: 'bad' },
}

export const VERDICTS: Record<string, Look> = {
  VICTIM: { label: 'Victim', tone: 'open' },
  INVOLVED: { label: 'Involved', tone: 'bad' },
  UNSURE: { label: 'Unsure', tone: 'warn' },
  INNOCENT: { label: 'Innocent', tone: 'good' },
}

export const RISKS: Record<string, Look> = {
  high: { label: 'High', tone: 'bad' },
  medium: { label: 'Medium', tone: 'warn' },
  low: { label: 'Low', tone: 'good' },
  unknown: { label: 'Not judged', tone: 'calm' },
}
