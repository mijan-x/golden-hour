import { useState } from 'react'
import { Icon } from '../components/Icon'
import { Crest, Hero, Loaded, StatusTag } from '../components/ui'
import { post } from '../lib/api'
import { BANK_STATUS, count } from '../lib/format'
import type { BankStatus } from '../lib/types'
import { useLive } from '../lib/useLive'

type Change = (bank: BankStatus, action: 'approve' | 'suspend') => void

export function BanksPage() {
  const { data, error, reload } = useLive<BankStatus[]>('/admin/banks')
  const [problem, setProblem] = useState('')
  const waiting = (data ?? []).filter(needsApproval).length

  const change: Change = async (bank, action) => {
    try {
      await post(`/admin/banks/${bank.id}/${action}`)
      setProblem('')
      await reload()
    } catch (failure) {
      setProblem((failure as Error).message)
    }
  }

  return (
    <>
      <Hero title={waiting > 0 ? `${count(waiting, 'bank')} waiting for you` : 'The five banks'} saved={0.7}>
        <p>Suspending a bank closes its portal only. The AI keeps handling its customers' cases.</p>
      </Hero>
      {problem && <p className="note tone-bad" role="alert">{problem}</p>}
      <Loaded data={data} error={error}>
        {(banks) => <div className="bank-grid">{banks.map((bank) => <BankCard key={bank.id} bank={bank} change={change} />)}</div>}
      </Loaded>
    </>
  )
}

/** A new officer at an approved bank waits too, so a bank can need approval twice. */
const needsApproval = (bank: BankStatus) => bank.status === 'PENDING' || (bank.status === 'APPROVED' && bank.officers.some((officer) => !officer.approved))

function BankCard({ bank, change }: { bank: BankStatus; change: Change }) {
  const canApprove = bank.officers.length > 0 && (bank.status === 'SUSPENDED' || needsApproval(bank))
  return (
    <article className="bank-card">
      <header>
        <Crest bank={bank.id} size="large" />
        <div><h2>{bank.name}</h2><StatusTag code={bank.status} looks={BANK_STATUS} /></div>
      </header>
      <p className={bank.connected_in_latest_run ? 'engine-light engine-light-on' : 'engine-light'}><i aria-hidden />{bank.connected_in_latest_run ? 'Connected in the newest run' : 'Not connected in the newest run'}</p>
      <ul>
        {bank.officers.length === 0 && <li className="quiet">No officer has signed up yet</li>}
        {bank.officers.map((officer) => (
          <li key={officer.id}><Icon name="person" /><span><strong>{officer.name}</strong><small>{officer.email}</small></span>{!officer.approved && <span className="tag tone-warn">Waiting</span>}</li>
        ))}
      </ul>
      <div className="button-row">
        {canApprove && <button className="button" onClick={() => change(bank, 'approve')}>{bank.status === 'SUSPENDED' ? 'Open the portal again' : 'Approve'}</button>}
        {bank.status === 'APPROVED' && <button className="button button-quiet button-danger" onClick={() => change(bank, 'suspend')}>Suspend</button>}
      </div>
    </article>
  )
}
