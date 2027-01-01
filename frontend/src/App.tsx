import { lazy, type ReactElement, Suspense } from 'react'
import { Link, Navigate, Route, Routes } from 'react-router-dom'

import { Sidebar } from './components/layout/Sidebar'
import { TopBar } from './components/layout/TopBar'
import { Disclaimer } from './components/ui/Disclaimer'
import { Skeleton } from './components/ui/States'
import { PlaceholderPage } from './pages/PlaceholderPage'
import { APP, PAGES } from './pages/registry'

// Each workspace loads on first visit, so the charts libraries are not in the first download.
const named = <K extends string>(load: () => Promise<Record<K, () => ReactElement>>, name: K) =>
  lazy(() => load().then((m) => ({ default: m[name] })))
const Landing = named(() => import('./pages/landing/Landing'), 'Landing')
const Overview = named(() => import('./pages/Overview'), 'Overview')
const Scanner = named(() => import('./pages/Scanner'), 'Scanner')
const AssetAnalysis = named(() => import('./pages/AssetAnalysis'), 'AssetAnalysis')
const Indices = named(() => import('./pages/Indices'), 'Indices')
const Surveillance = named(() => import('./pages/Surveillance'), 'Surveillance')
const PredictiveResearch = named(() => import('./pages/PredictiveResearch'), 'PredictiveResearch')
const ForecastDiary = named(() => import('./pages/ForecastDiary'), 'ForecastDiary')
const DecisionIntelligence = named(() => import('./pages/DecisionIntelligence'), 'DecisionIntelligence')
const RiskExposure = named(() => import('./pages/RiskExposure'), 'RiskExposure')
const Backtesting = named(() => import('./pages/Backtesting'), 'Backtesting')

const BUILT: Record<string, ReactElement> = {
  [APP]: <Overview />,
  [`${APP}/scanner`]: <Scanner />,
  [`${APP}/indices/:symbol?`]: <Indices />,
  [`${APP}/assets/:symbol`]: <AssetAnalysis />,
  [`${APP}/surveillance/:symbol?`]: <Surveillance />,
  [`${APP}/predictions/:symbol?`]: <PredictiveResearch />,
  [`${APP}/diary`]: <ForecastDiary />,
  [`${APP}/decisions/:symbol?`]: <DecisionIntelligence />,
  [`${APP}/risk/:symbol?`]: <RiskExposure />,
  [`${APP}/backtesting/:id?`]: <Backtesting />,
}

function NotFound() {
  return (
    <div className="p-6 text-sm text-text-muted">
      Page not found. <Link to={APP} className="text-accent hover:underline">Go to the Overview</Link>.
    </div>
  )
}

const Loading = () => <div className="p-5"><Skeleton className="h-64" /></div>

/** The research application frame: sidebar, top bar, workspace and the status footer. */
function Shell({ children }: { children: ReactElement }) {
  return (
    <div className="flex h-full">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 overflow-auto">
          <Suspense fallback={<Loading />}>{children}</Suspense>
        </main>
        <Disclaimer />
      </div>
    </div>
  )
}

/** The workspaces, relative to /app. */
function AppRoutes() {
  return (
    <Shell>
      <Routes>
              <Route path="assets" element={<Navigate to={`${APP}/assets/SPY`} replace />} />
              {PAGES.map((p) => (
                <Route key={p.route} path={p.route.slice(APP.length + 1) || undefined} index={p.route === APP}
                  element={BUILT[p.route] ?? <PlaceholderPage page={p} />} />
              ))}
              <Route path="*" element={<NotFound />} />
            </Routes>
    </Shell>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Suspense fallback={<Loading />}><Landing /></Suspense>} />
      <Route path={`${APP}/*`} element={<AppRoutes />} />
      <Route path="*" element={<Shell><NotFound /></Shell>} />
    </Routes>
  )
}
