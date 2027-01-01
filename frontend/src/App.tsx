import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ActivityProvider } from './lib/activity'
import { RunProvider } from './lib/run'
import { useSession } from './lib/session'
import { AnswersPage } from './pages/AnswersPage'
import { BanksPage } from './pages/BanksPage'
import { CasePage } from './pages/CasePage'
import { CasesPage } from './pages/CasesPage'
import { DocumentsPage } from './pages/DocumentsPage'
import { FreezesPage } from './pages/FreezesPage'
import { NoticesPage } from './pages/NoticesPage'
import { OverviewPage } from './pages/OverviewPage'
import { ProblemsPage } from './pages/ProblemsPage'
import { RiskPage } from './pages/RiskPage'
import { SignInPage } from './pages/SignInPage'
import { SignUpPage } from './pages/SignUpPage'
import { TransactionsPage } from './pages/TransactionsPage'
import { WaitingPage } from './pages/WaitingPage'

export function App() {
  const { user, isLoading, isOffline, refresh } = useSession()

  if (isLoading) return <p className="full-page-note">Loading…</p>
  if (!user && isOffline) {
    return (
      <div className="full-page-note">
        <p>Can't reach the server. Check that the backend is running.</p>
        <button className="button" onClick={() => void refresh()}>Try again</button>
      </div>
    )
  }
  if (!user) {
    return (
      <Routes>
        <Route path="/sign-up" element={<SignUpPage />} />
        <Route path="*" element={<SignInPage />} />
      </Routes>
    )
  }
  if (user.access !== 'READY') return <WaitingPage />

  const isAdmin = user.role === 'ADMIN'
  const home = isAdmin ? '/overview' : '/cases'
  return (
    <RunProvider>
      <ActivityProvider>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/cases" element={<CasesPage />} />
            <Route path="/transactions" element={<TransactionsPage />} />
            <Route path="/risk" element={<RiskPage />} />
            <Route path="/cases/:id" element={<CasePage />} />
            <Route path="/freezes" element={<FreezesPage />} />
            <Route path="/answers" element={<AnswersPage />} />
            <Route path="/documents/:id?" element={<DocumentsPage />} />
            {isAdmin && <Route path="/overview" element={<OverviewPage />} />}
            {isAdmin && <Route path="/banks" element={<BanksPage />} />}
            {isAdmin && <Route path="/problems" element={<ProblemsPage />} />}
            {!isAdmin && <Route path="/notices" element={<NoticesPage />} />}
            <Route path="*" element={<Navigate to={home} replace />} />
          </Route>
        </Routes>
      </ActivityProvider>
    </RunProvider>
  )
}
