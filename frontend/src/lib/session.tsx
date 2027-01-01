import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { ApiError, get, onAccessProblem, post } from './api'
import type { User } from './types'

interface Session {
  user: User | null
  isLoading: boolean
  isOffline: boolean
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  refresh: () => Promise<void>
}

const SessionContext = createContext<Session | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isOffline, setIsOffline] = useState(false)

  const refresh = useCallback(async () => {
    try {
      setUser(await get<User>('/auth/me'))
      setIsOffline(false)
    } catch (error) {
      const isSignedOut = error instanceof ApiError && error.status === 401
      if (isSignedOut) setUser(null)
      setIsOffline(!isSignedOut)
    }
    setIsLoading(false)
  }, [])

  useEffect(() => {
    // 401: the sign-in ended. 403: the bank may have been suspended, so ask who we are again.
    onAccessProblem((status) => (status === 401 ? setUser(null) : void refresh()))
    void refresh()
  }, [refresh])

  const signIn = async (email: string, password: string) => {
    setUser(await post<User>('/auth/sign-in', { email, password }))
    setIsOffline(false)
  }

  const signOut = async () => {
    await post('/auth/sign-out')
    setUser(null)
  }

  return <SessionContext value={{ user, isLoading, isOffline, signIn, signOut, refresh }}>{children}</SessionContext>
}

export function useSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession needs a SessionProvider')
  return session
}

/** For pages that only a signed-in person can open. */
export function useUser(): User {
  const { user } = useSession()
  if (!user) throw new Error('This page needs a signed-in user')
  return user
}
