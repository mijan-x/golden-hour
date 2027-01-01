import { Link } from 'react-router-dom'
import { ActivityChart } from '../components/ActivityChart'
import { CaseList } from '../components/CaseList'
import { EngineLight, EngineStatus } from '../components/EngineStatus'
import { MoneyBar } from '../components/MoneyBar'
import { Alerts, RiskAnalysis } from '../components/RiskPanels'
import { TransferTable } from '../components/TransferTable'
import { Bars, Hero, Loaded, Panel, Tile } from '../components/ui'
import { useActivity, type Transfer } from '../lib/activity'
import { bankName, count, dollars, taka, words } from '../lib/format'
import { useRun } from '../lib/run'
import type { Overview, RunOverview } from '../lib/types'
import { useLive } from '../lib/useLive'

export function OverviewPage() {
  const { query } = useRun()
  const { data, error } = useLive<Overview>(`/admin/overview${query}`)
  return (
    <Loaded data={data} error={error}>
      {(overview) => (overview.run ? <Dashboard data={overview} /> : (
        <Hero title="Dashboard" saved={0} aside={<EngineLight overview={overview} />}><p>No run yet. Press Start in the Test Runner, and the cases appear here.</p></Hero>
      ))}
    </Loaded>
  )
}

function Dashboard({ data }: { data: RunOverview }) {
  const { cases, error, transfers, accounts } = useActivity()
  const cash = (cases ?? []).reduce((sum, item) => sum + item.cashed_out, 0)
  return (
    <>
      <Hero title={`${taka(data.frozen)} saved of ${taka(data.stolen)} reported stolen`} saved={data.stolen > 0 ? data.frozen / data.stolen : 0} aside={<EngineLight overview={data} />}>
        <MoneyBar stolen={data.stolen} frozen={data.frozen} cashedOut={cash} />
      </Hero>
      <EngineStatus overview={data} />
      <KeyNumbers data={data} transfers={transfers} />

      <div className="wide-and-narrow">
        <Panel title="Transaction activity" icon="transfers" aside={<span className="quiet">Taka moved, by city time</span>}>
          {transfers.length > 0 ? <ActivityChart transfers={transfers} /> : <p className="quiet">No transfer has been followed yet.</p>}
        </Panel>
        <Panel title="Fraud alerts" icon="bell" aside={<Link to="/risk">See all</Link>}>
          {accounts.length > 0 ? <Alerts accounts={accounts.slice(0, 5)} /> : <p className="quiet">No account has been judged yet.</p>}
        </Panel>
      </div>

      <div className="wide-and-narrow">
        <Panel title="Live transaction monitoring" icon="eye" aside={<Link to="/transactions">See all {transfers.length}</Link>}>
          {transfers.length > 0 ? <TransferTable transfers={transfers.slice(0, 9)} /> : <p className="quiet">No transfer has been followed yet.</p>}
        </Panel>
        <Panel title="AI risk analysis" icon="risk" aside={<Link to="/risk">Details</Link>}>
          {accounts.length > 0 ? <RiskAnalysis accounts={accounts} /> : <p className="quiet">No account has been judged yet.</p>}
        </Panel>
      </div>

      <Panel title="Cases and their AI cost" icon="cases" aside={<Link to="/cases">See all</Link>}>
        <Loaded data={cases} error={error} empty="No cases yet. They appear here as soon as a customer reports something.">{(found) => <CaseList cases={found.slice(0, 6)} />}</Loaded>
      </Panel>

      <div className="halves">
        <Panel title="AI cost" icon="cost"><AiCost data={data} /></Panel>
        <Panel title="Frozen at each bank" icon="freeze">
          {Object.keys(data.by_bank).length === 0 ? <p className="quiet">Nothing is frozen right now.</p> : (
            <Bars rows={Object.entries(data.by_bank).map(([bank, amount]) => ({ key: bank, name: bankName(bank), amount, shown: taka(amount), tone: 'ice' }))} />
          )}
        </Panel>
      </div>
    </>
  )
}

const total = (transfers: Transfer[]) => transfers.reduce((sum, transfer) => sum + transfer.amount, 0)

function KeyNumbers({ data, transfers }: { data: RunOverview; transfers: Transfer[] }) {
  const fraud = transfers.filter((transfer) => transfer.risk === 'high')
  const honest = transfers.filter((transfer) => transfer.risk === 'low')
  const others = transfers.length - fraud.length - honest.length
  const saved = data.stolen > 0 ? `${Math.round((data.frozen / data.stolen) * 100)}%` : 'None yet'
  return (
    <div className="tiles">
      <Tile icon="transfers" label="Total transactions" value={transfers.length} note={`followed in ${count(data.cases, 'case')}, ${taka(total(transfers))}`} tone="open" />
      <Tile icon="failed" label="Fraudulent" value={fraud.length} note={`${taka(total(fraud))} to involved accounts`} tone="bad" />
      <Tile icon="shield" label="Legitimate" value={honest.length} note={others > 0 ? `to innocent accounts, ${others} still unclear` : 'to innocent accounts'} tone="good" />
      <Tile icon="sun" label="Stolen money saved" value={saved} note={`${taka(data.frozen)} is frozen`} tone="warn" />
    </div>
  )
}

function AiCost({ data }: { data: RunOverview }) {
  return (
    <>
      <p className="big-number">{dollars(data.llm_cost_usd)}<small>{count(data.llm_calls, 'call')} in this run</small></p>
      {data.llm_calls > 0 && (
        <Bars rows={Object.entries(data.llm_by_purpose).sort((a, b) => b[1].cost_usd - a[1].cost_usd).map(([purpose, use]) => ({
          key: purpose, name: `${words(purpose)}${use.failed > 0 ? `, ${use.failed} failed` : ''}`, amount: use.cost_usd, shown: dollars(use.cost_usd), tone: 'warn',
        }))} />
      )}
    </>
  )
}
