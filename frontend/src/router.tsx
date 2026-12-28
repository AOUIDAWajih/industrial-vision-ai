import { createBrowserRouter } from 'react-router'
import { AppLayout } from './layouts/AppLayout'
import { HistoryPage } from './pages/HistoryPage'
import { InspectionPage } from './pages/InspectionPage'
import { InspectPage } from './pages/InspectPage'
import { ModelPage } from './pages/ModelPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { OverviewPage } from './pages/OverviewPage'
import { TolerancesPage } from './pages/TolerancesPage'

export const routes = [
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <OverviewPage /> },
      { path: 'inspect', element: <InspectPage /> },
      { path: 'inspections/:id', element: <InspectionPage /> },
      { path: 'history', element: <HistoryPage /> },
      { path: 'tolerances', element: <TolerancesPage /> },
      { path: 'model', element: <ModelPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]

export const createRouter = () => createBrowserRouter(routes)
