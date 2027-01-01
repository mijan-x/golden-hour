import { Alerts, RiskAnalysis } from '../components/RiskPanels'
import { Hero, Loaded, Panel } from '../components/ui'
import { useActivity } from '../lib/activity'

export function RiskPage() {
  const { cases, error, accounts } = useActivity()
  return (
    <>
      <Hero title="Risk analysis"><p>High means that the evidence says an account is involved. Medium means that the AI is unsure, and low that the account looks innocent.</p></Hero>
      <Loaded data={cases} error={error} empty="No account has been judged yet.">
        {() => (accounts.length === 0 ? <p className="note">No account has been judged in this run yet.</p> : (
          <div className="halves">
            <Panel title="Judged accounts" icon="person"><Alerts accounts={accounts} /></Panel>
            <Panel title="What the AI's view rests on" icon="risk"><RiskAnalysis accounts={accounts} most={12} /></Panel>
          </div>
        ))}
      </Loaded>
    </>
  )
}
