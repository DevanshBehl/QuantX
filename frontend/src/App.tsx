import { Route, Routes } from 'react-router-dom'

import { Sidebar } from './components/layout/Sidebar'
import { TopBar } from './components/layout/TopBar'
import { Disclaimer } from './components/ui/Disclaimer'
import { PAGES } from './pages/registry'
import { PlaceholderPage } from './pages/PlaceholderPage'

export default function App() {
  return (
    <div className="flex h-full">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="flex-1 overflow-auto">
          <Routes>
            {PAGES.map((p) => (
              <Route key={p.route} path={p.route} element={<PlaceholderPage page={p} />} />
            ))}
            <Route path="*" element={<p className="p-6 text-text-muted">Page not found.</p>} />
          </Routes>
        </main>
        <Disclaimer />
      </div>
    </div>
  )
}
