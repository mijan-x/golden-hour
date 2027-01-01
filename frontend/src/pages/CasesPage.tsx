import { useState } from 'react'
import { CaseList } from '../components/CaseList'
import { Icon, type IconName } from '../components/Icon'
import { Hero, Loaded } from '../components/ui'
import { useActivity } from '../lib/activity'
import { taka, type Tone } from '../lib/format'
import { useUser } from '../lib/session'
import type { CaseSummary } from '../lib/types'

interface Filter {
  label: string
  icon: IconName
  tone: Tone
  keep: (item: CaseSummary) => boolean
}

const FILTERS: Filter[] = [
  { label: 'All cases', icon: 'cases', tone: 'open', keep: () => true },
  { label: 'Urgent', icon: 'act', tone: 'bad', keep: (item) => item.urgent },
  { label: 'Unsure', icon: 'unsure', tone: 'warn', keep: (item) => item.unsure },
  { label: 'Still open', icon: 'clock', tone: 'calm', keep: (item) => item.status !== 'CLOSED' },
]

export function CasesPage() {
  const user = useUser()
  const { cases: data, error } = useActivity()
  const [filter, setFilter] = useState(FILTERS[0])
  const stolen = (data ?? []).reduce((sum, item) => sum + item.stolen, 0)
  const frozen = (data ?? []).reduce((sum, item) => sum + item.frozen, 0)

  return (
    <>
      <Hero title={user.bank_name ? `Fraud cases at ${user.bank_name}` : 'Fraud cases'} saved={stolen > 0 ? frozen / stolen : 0}>
        <p>{user.bank_name ? `Everything that involves ${user.bank_name}.` : 'Everything in this run.'} The AI handles each case by itself, without a click.</p>
        {stolen > 0 && <p><strong>{taka(frozen)}</strong> of {taka(stolen)} is frozen in these cases.</p>}
      </Hero>
      <Loaded data={data} error={error} empty="No cases yet. They appear here as soon as a customer reports something.">
        {(cases) => {
          const shown = cases.filter(filter.keep).sort((a, b) => Number(b.urgent) - Number(a.urgent) || b.id - a.id)
          return (
            <>
              <div className="filters" role="group" aria-label="Show">
                {FILTERS.map((option) => (
                  <button key={option.label} className={`tone-${option.tone}`} aria-pressed={option === filter} onClick={() => setFilter(option)}>
                    <Icon name={option.icon} size={24} /><strong>{cases.filter(option.keep).length}</strong>{option.label}
                  </button>
                ))}
              </div>
              {shown.length > 0 ? <CaseList cases={shown} /> : <p className="note">No case matches “{filter.label}” right now.</p>}
            </>
          )
        }}
      </Loaded>
    </>
  )
}
