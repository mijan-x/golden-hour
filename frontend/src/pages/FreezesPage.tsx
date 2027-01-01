import { FreezeCard, isHolding } from '../components/FreezeCard'
import { Hero, Loaded, Tile } from '../components/ui'
import { count, taka } from '../lib/format'
import { useRun } from '../lib/run'
import type { Freeze } from '../lib/types'
import { useLive } from '../lib/useLive'

const total = (freezes: Freeze[]) => freezes.reduce((sum, freeze) => sum + freeze.amount, 0)

export function FreezesPage() {
  const { query } = useRun()
  const { data, error } = useLive<Freeze[]>(`/freezes${query}`)
  const holding = (data ?? []).filter(isHolding)
  const permanent = holding.filter((freeze) => freeze.kind === 'PERMANENT' && freeze.status !== 'UNDER_REVIEW')
  const notSafeYet = holding.filter((freeze) => !permanent.includes(freeze))
  return (
    <>
      <Hero title={`${taka(total(holding))} on ice`} saved={holding.length > 0 ? 1 : 0}>
        <p>Each freeze names the official document that allows it, and the evidence that it asks for.</p>
      </Hero>
      <Loaded data={data} error={error} empty="No freezes in this run yet.">
        {(freezes) => (
          <>
            <div className="tiles">
              <Tile icon="freeze" label="Held permanently" value={taka(total(permanent))} note={count(permanent.length, 'freeze')} tone="ice" />
              <Tile icon="clock" label="Still to confirm" value={taka(total(notSafeYet))} note="temporary, or under a changed rule" tone="warn" />
              <Tile icon="recover" label="Lifted or ended" value={freezes.length - holding.length} note="no longer holding money" />
            </div>
            <div className="freeze-grid">{freezes.map((freeze) => <FreezeCard key={freeze.freeze_id} freeze={freeze} showCase />)}</div>
          </>
        )}
      </Loaded>
    </>
  )
}
