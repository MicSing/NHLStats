import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { ThemeProvider } from './context/ThemeContext'
import { ToastProvider } from './context/ToastContext'
import BackendHealthGate from './components/BackendHealthGate'
import ErrorBoundary from './components/ErrorBoundary'
import ReleaseNotesGate from './components/releaseNotes/ReleaseNotesGate'
import { AdminProtectedRoute } from './components/ProtectedRoute'
import PublicLayout from './components/PublicLayout'
import AdminLayout from './components/AdminLayout'
import LoginPage from './pages/LoginPage'
import ProfilePage from './pages/ProfilePage'
import UsersPage from './pages/admin/UsersPage'
import SeasonManagementPage from './pages/admin/SeasonManagementPage'
import PointReasonsPage from './pages/admin/PointReasonsPage'
import AdminFinancePage from './pages/admin/FinancePage'
import TeamsPage from './pages/admin/TeamsPage'
import ApiKeysPage from './pages/admin/ApiKeysPage'
import SeasonPage from './pages/SeasonPage'
import MatchPage from './pages/MatchPage'
import DashboardPage from './pages/DashboardPage'
import FinancePage from './pages/FinancePage'
import UserStatsPage from './pages/UserStatsPage'
import TeamStatsPage from './pages/TeamStatsPage'
import RulesPage from './pages/RulesPage'
import BettingPage from './pages/BettingPage'

function TeamStatsRoute() {
  const location = useLocation()
  return <TeamStatsPage key={location.search} />
}

function App() {
  return (
    <ThemeProvider>
      <BackendHealthGate>
        <AuthProvider>
          <ToastProvider>
            <ErrorBoundary>
              <ReleaseNotesGate />
              <BrowserRouter>
                <Routes>
                  {/* Public routes — top navigation bar */}
                  <Route element={<PublicLayout />}>
                    <Route path="/login" element={<LoginPage />} />
                    <Route path="/change-password" element={<Navigate to="/profile?tab=settings" replace />} />
                    <Route path="/profile" element={<ProfilePage />} />
                    <Route path="/dashboard" element={<DashboardPage />} />
                    <Route path="/earnings" element={<FinancePage />} />
                    <Route path="/betting" element={<BettingPage />} />
                    <Route path="/seasons" element={<SeasonPage />} />
                    <Route path="/seasons/:seasonId" element={<SeasonPage />} />
                    <Route path="/seasons/:seasonId/matches/:matchId" element={<AdminProtectedRoute redirectTo="/seasons"><MatchPage /></AdminProtectedRoute>} />
                    <Route path="/user-stats" element={<UserStatsPage />} />
                    <Route path="/team-stats" element={<TeamStatsRoute />} />
                    <Route path="/rules" element={<RulesPage />} />
                  </Route>

                  {/* Admin routes — sidebar layout, auth-gated at the parent */}
                  <Route
                    path="/admin"
                    element={<AdminProtectedRoute><AdminLayout /></AdminProtectedRoute>}
                  >
                    <Route index element={<Navigate to="users" replace />} />
                    <Route path="logins" element={<Navigate to="/admin/users" replace />} />
                    <Route path="users" element={<UsersPage />} />
                    <Route path="seasons" element={<SeasonManagementPage />} />
                    <Route path="roster" element={<Navigate to="/admin/seasons" replace />} />
                    <Route path="point-reasons" element={<PointReasonsPage />} />
                    <Route path="finance" element={<AdminFinancePage />} />
                    <Route path="money-config" element={<Navigate to="/admin/finance" replace />} />
                    <Route path="expenses" element={<Navigate to="/admin/finance" replace />} />
                    <Route path="matches" element={<Navigate to="/admin/seasons" replace />} />
                    <Route path="payouts" element={<Navigate to="/admin/finance" replace />} />
                    <Route path="aggregated-points" element={<Navigate to="/admin/seasons" replace />} />
                    <Route path="teams" element={<TeamsPage />} />
                    <Route path="api-keys" element={<ApiKeysPage />} />
                    <Route path="points" element={<Navigate to="/admin/finance" replace />} />
                  </Route>

                  <Route path="*" element={<Navigate to="/seasons" replace />} />
                </Routes>
              </BrowserRouter>
            </ErrorBoundary>
          </ToastProvider>
        </AuthProvider>
      </BackendHealthGate>
    </ThemeProvider>
  )
}

export default App
