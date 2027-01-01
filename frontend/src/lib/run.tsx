import { createContext, useContext, useState, type ReactNode } from 'react'
import { useLive } from './useLive'
import type { Run } from './types'

interface RunChoice {
  runs: Run[]
  /** null means "always the newest run". */
  chosen: number | null
  choose: (id: number | null) => void
  /** Add this to a path so that it asks about the chosen run. */
  query: string
}

const RunContext = createContext<RunChoice | null>(null)

export function RunProvider({ children }: { children: ReactNode }) {
  const { data } = useLive<Run[]>('/runs')
  const [chosen, choose] = useState<number | null>(null)
  const query = chosen === null ? '' : `?run_id=${chosen}`
  return <RunContext value={{ runs: data ?? [], chosen, choose, query }}>{children}</RunContext>
}

export function useRun() {
  const run = useContext(RunContext)
  if (!run) throw new Error('useRun needs a RunProvider')
  return run
}
