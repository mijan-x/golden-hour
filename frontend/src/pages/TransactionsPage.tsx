import { useState } from 'react'
import { ActivityChart } from '../components/ActivityChart'
import { TransferTable } from '../components/TransferTable'
import { Hero, Loaded, Panel } from '../components/ui'
import { useActivity, type Risk } from '../lib/activity'
import { RISKS } from '../lib/format'

const LEVELS: (Risk | 'all')[] = ['all', 'high', 'medium', 'low']

export function TransactionsPage() {
  const { cases, error, transfers } = useActivity()
  const [level, setLevel] = useState<Risk | 'all'>('all')
  const shown = transfers.filter((transfer) => level === 'all' || transfer.risk === level)
  return (
    <>
      <Hero title="Transaction monitoring"><p>Every transfer that the AI followed in a case. Risk is its view of the account that received the money.</p></Hero>
      <Loaded data={cases} error={error} empty="No transfers yet. They appear here as soon as the AI follows one.">
        {() => (transfers.length === 0 ? <p className="note">The AI hasn't followed a transfer in this run yet.</p> : (
          <>
            <Panel title="Money moved over time" icon="transfers"><ActivityChart transfers={transfers} /></Panel>
            <Panel title="Transfers" icon="eye" aside={(
              <div className="segments" role="group" aria-label="Risk">
                {LEVELS.map((one) => <button key={one} aria-pressed={one === level} onClick={() => setLevel(one)}>{one === 'all' ? 'All' : RISKS[one].label}</button>)}
              </div>
            )}>
              {shown.length > 0 ? <TransferTable transfers={shown} /> : <p className="quiet">No transfer at this level.</p>}
            </Panel>
          </>
        ))}
      </Loaded>
    </>
  )
}
