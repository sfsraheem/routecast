import './index.css'

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import App from './App'
import { ErrorBoundary } from './components/ErrorBoundary'

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false } },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ErrorBoundary
        fallback={() => (
          <div role="alert" className="grid h-full place-items-center p-6 text-center">
            <div className="space-y-2">
              <p className="font-semibold">Something went wrong.</p>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-semibold text-white"
              >
                Reload Routecast
              </button>
            </div>
          </div>
        )}
      >
        <App />
      </ErrorBoundary>
    </QueryClientProvider>
  </StrictMode>,
)
