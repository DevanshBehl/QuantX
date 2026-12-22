import type { ReactElement } from 'react'
import { Link, Navigate, Route, Routes } from 'react-router-dom'

import { Sidebar } from './components/layout/Sidebar'
import { TopBar } from './components/layout/TopBar'
import { Disclaimer } from './components/ui/Disclaimer'
import { AssetAnalysis } from './pages/AssetAnalysis'
import { DecisionIntelligence } from './pages/DecisionIntelligence'
import { PlaceholderPage } from './pages/PlaceholderPage'
import { PredictiveResearch } from './pages/PredictiveResearch'
import { APP, PAGES } from './pages/registry'
import { Scanner } from './pages/Scanner'
import { Surveillance } from './pages/Surveillance'

/** Workspaces that are built; the rest show their placeholder until their week. */
const BUILT: Record<string, ReactElement> = {
  [`${APP}/scanner`]: <Scanner />,
  [`${APP}/assets/:symbol`]: <AssetAnalysis />,
  [`${APP}/surveillance/:symbol?`]: <Surveillance />,
  [`${APP}/predictions/:symbol?`]: <PredictiveResearch />,
  [`${APP}/decisions/:symbol?`]: <DecisionIntelligence />,
}

function NotFound() {
  return (
    <div className="p-6 text-sm text-text-muted">
      Page not found. <Link to={APP} className="text-accent hover:underline">Go to the Overview</Link>.
    </div>
  )
}

function AppShell({ children }: { children: ReactElement }) {
  return (
    <div className="flex h-full">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 overflow-auto">{children}</main>
        <Disclaimer />
      </div>
    </div>
  )
}

export default function App() {
  return (
    <AppShell>
      <Routes>
        {/* The public landing page takes "/" in Week 12; until then it opens the workspace. */}
        <Route path="/" element={<Navigate to={APP} replace />} />
        <Route path={`${APP}/assets`} element={<Navigate to={`${APP}/assets/SPY`} replace />} />
        {PAGES.map((p) => (
          <Route key={p.route} path={p.route} element={BUILT[p.route] ?? <PlaceholderPage page={p} />} />
        ))}
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AppShell>
  )
}
