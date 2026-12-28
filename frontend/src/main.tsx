import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'
import { I18nProvider } from './i18n/I18nProvider'
import './index.css'
import { createQueryClient } from './lib/queryClient'
import { createRouter } from './router'

const rootElement = document.getElementById('root')
if (!rootElement) throw new Error('Root element #root not found in index.html')

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={createQueryClient()}>
      <I18nProvider>
        <RouterProvider router={createRouter()} />
      </I18nProvider>
    </QueryClientProvider>
  </StrictMode>,
)
