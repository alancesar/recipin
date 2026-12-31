import { useQuery, type QueryClient } from '@tanstack/react-query'
import { createContext, useContext } from 'react'
import { ApiError, api } from '../api/client'
import type { Me } from '../api/types'

/** Who is using the app. `expired` is a session that ended while the app was open. */
export type Session = Me | 'signed-out' | 'expired'

export const SESSION_KEY = ['me']

const isUnauthenticated = (error: unknown) => error instanceof ApiError && error.code === 'unauthenticated'

export function useSession() {
  return useQuery<Session>({
    queryKey: SESSION_KEY,
    queryFn: () =>
      api.getMe().catch((error: unknown) => {
        if (isUnauthenticated(error)) return 'signed-out' as const
        throw error
      }),
    staleTime: Infinity,
    // The page is blank until this answers: show the error soon
    retry: 1,
  })
}

/** Any request can find out that the session ended: the app then goes back to the login page. */
export function expireSession(queryClient: QueryClient, error: unknown) {
  if (!isUnauthenticated(error)) return
  queryClient.setQueryData<Session>(SESSION_KEY, (session) => (typeof session === 'object' ? 'expired' : session))
}

export const MeContext = createContext<Me | null>(null)

/** The current user. Only for components inside the app itself, past login and onboarding. */
export function useMe(): Me {
  const me = useContext(MeContext)
  if (!me) throw new Error('useMe outside MeContext')
  return me
}
