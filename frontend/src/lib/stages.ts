import type { CaseDetail } from './types'

export type StageState = 'done' | 'now' | 'later' | 'skipped'

/** The five things that the service must do with each message, and how far this case has come. */
export function stagesOf(item: CaseDetail): { name: string; state: StageState }[] {
  const has = (...kinds: string[]) => item.steps.some((step) => kinds.includes(step.kind))
  const isClosed = item.status === 'CLOSED'
  const stages = [
    { name: 'Understand', isDone: has('READ', 'OPENED') },
    { name: 'Investigate', isDone: has('LOOKUP', 'ASSESSMENT') },
    { name: 'Find the rule', isDone: item.steps.some((step) => step.detail.rule || step.detail.documents) },
    { name: 'Act', isDone: has('DECISION') },
    { name: 'Explain', isDone: isClosed },
  ]
  const next = stages.findIndex((stage) => !stage.isDone)
  return stages.map(({ name, isDone }, i) => ({
    name,
    state: isDone ? 'done' : isClosed ? 'skipped' : i === next ? 'now' : 'later',
  }))
}
