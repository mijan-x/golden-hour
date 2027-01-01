import { useCallback, useEffect, useState } from 'react'
import { ApiError, get } from './api'

const EVERY_MS = 3000

/**
 * Loads a path and asks again every 3 seconds. If a request fails, the last
 * good data stays on screen, so a backend restart never empties a page.
 */
export function useLive<T>(path: string) {
  const [state, setState] = useState<{ path: string; data?: T; error?: ApiError }>({ path })

  const load = useCallback(async () => {
    try {
      const data = await get<T>(path)
      setState({ path, data })
    } catch (error) {
      setState((old) => ({ path, data: old.path === path ? old.data : undefined, error: error as ApiError }))
    }
  }, [path])

  useEffect(() => {
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    const tick = async () => {
      await load()
      if (!stopped) timer = setTimeout(tick, EVERY_MS)
    }
    tick()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [load])

  const current = state.path === path ? state : { path }
  return { data: current.data, error: current.error, reload: load }
}
