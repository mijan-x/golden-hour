import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Icon, type IconName } from '../components/Icon'
import { Hero, Loaded, Panel } from '../components/ui'
import { cityTime, count, realTime, words } from '../lib/format'
import { useRun } from '../lib/run'
import type { Problems } from '../lib/types'
import { useLive } from '../lib/useLive'

export function ProblemsPage() {
  const { query } = useRun()
  const { data, error } = useLive<Problems>(`/admin/problems${query}`)
  const total = data ? data.actions.length + data.events_waiting.length + data.llm_failures.length : 0
  return (
    <>
      <Hero title={data && total === 0 ? 'Nothing failed' : count(total, 'problem')} saved={total === 0 ? 1 : 0.35}>
        <p>Banks go quiet and AI calls fail. This is what the system met in this run, and what it still has to try again.</p>
      </Hero>
      <Loaded data={data} error={error}>
        {(problems) => (
          <div className="thirds">
            <Group title="Requests to banks" icon="banks" none="Every bank answered" rows={problems.actions.map((p, i) => (
              <li key={i}><time>{cityTime(p.time)}</time>{p.title}. {p.error && <span className="chip">{words(p.error)}</span>} {p.case_id && <Link to={`/cases/${p.case_id}`}>Open the case</Link>}</li>
            ))} />
            <Group title="Events still to handle" icon="clock" none="No event is stuck" rows={problems.events_waiting.map((p) => (
              <li key={p.n}><time>Event {p.n}</time>{words(p.kind)}: {p.error}</li>
            ))} />
            <Group title="AI calls that failed" icon="act" none="Every AI call worked" rows={problems.llm_failures.map((p, i) => (
              <li key={i}><time>{realTime(p.at)}</time>{words(p.purpose)}. The system used simple checks instead. {p.case_id && <Link to={`/cases/${p.case_id}`}>Open the case</Link>}</li>
            ))} />
          </div>
        )}
      </Loaded>
    </>
  )
}

function Group({ title, icon, none, rows }: { title: string; icon: IconName; none: string; rows: ReactNode[] }) {
  return (
    <Panel title={title} icon={icon} aside={<span className={`tag ${rows.length > 0 ? 'tone-bad' : 'tone-good'}`}>{rows.length}</span>}>
      {rows.length > 0 ? <ul className="problem-list">{rows}</ul> : <p className="all-good"><Icon name="check" size={30} />{none}</p>}
    </Panel>
  )
}
