import { stagesOf, type StageState } from '../lib/stages'
import type { CaseDetail } from '../lib/types'
import { Icon, type IconName } from './Icon'

const ICONS: IconName[] = ['message', 'search', 'rule', 'act', 'answers']
const WORDS: Record<StageState, string> = { done: 'Done', now: 'Working on it', later: 'Not yet', skipped: 'Not needed' }

/** How far the case has come through the five things the service must do. */
export function Stages({ item }: { item: CaseDetail }) {
  return (
    <ol className="stages">
      {stagesOf(item).map((stage, i) => (
        <li key={stage.name} className={`stage-${stage.state}`}>
          <span><Icon name={stage.state === 'done' ? 'check' : ICONS[i]} /></span>
          <p><strong>{stage.name}</strong><small>{WORDS[stage.state]}</small></p>
        </li>
      ))}
    </ol>
  )
}
