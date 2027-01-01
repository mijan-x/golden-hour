import { count } from '../lib/format'
import type { Overview } from '../lib/types'
import { Icon } from './Icon'

/** Shows that nothing is lost when the backend stops: events wait, then it catches up. */
export function EngineStatus({ overview }: { overview: Overview }) {
  const waiting = overview.run ? overview.events_waiting : 0
  const last = overview.run ? overview.recoveries.at(-1) : undefined
  return (
    <>
      {!overview.engine_running && (
        <p className="engine engine-off" role="alert">
          <Icon name="failed" size={28} />
          <span><strong>The AI engine is stopped.</strong> Saved and waiting for it: {count(waiting, 'event')}. Nothing is lost.</span>
        </p>
      )}
      {last && (
        <p className="engine engine-back">
          <Icon name="recover" size={28} />
          <span><strong>Recovered after a restart.</strong> The engine was away for {count(last.seconds_away ?? 0, 'second')}, caught up on {count(last.missed_events ?? 0, 'missed event')} and continued {count(last.open_cases ?? 0, 'open case')}.</span>
        </p>
      )}
    </>
  )
}

export function EngineLight({ overview }: { overview: Overview }) {
  const waiting = overview.run ? overview.events_waiting : 0
  return (
    <p className={`engine-light ${overview.engine_running ? 'engine-light-on' : ''}`}>
      <i aria-hidden />{overview.engine_running ? 'AI engine running' : 'AI engine stopped'}{waiting > 0 && `, ${count(waiting, 'event')} waiting`}
    </p>
  )
}
