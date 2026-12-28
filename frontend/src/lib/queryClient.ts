import { QueryClient } from '@tanstack/react-query'
import { ApiError } from '../services/apiError'

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        refetchOnWindowFocus: false,
        // One more try when the server was asleep: the request then waits for it to start.
        retry: (count, error) => count < 1 && error instanceof ApiError && error.isUnreachable,
        retryDelay: 1_000,
      },
    },
  })
}
