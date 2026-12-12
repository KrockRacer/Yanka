import { lazy, Suspense, useEffect } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import PublicOnlyRoute from './components/PublicOnlyRoute'
import AppLayout from './layouts/AppLayout'
import AuthLayout from './layouts/AuthLayout'
import PublicLayout from './layouts/PublicLayout'
import FullPageLoader from './components/FullPageLoader'
import LandingPage from './pages/LandingPage'
import NotFoundPage from './pages/NotFoundPage'
import './App.css'
import './PublicPages.css'

const PrivacyPage = lazy(() => import('./pages/PrivacyPage'))
const AboutPage = lazy(() => import('./pages/AboutPage'))
const ChatPage = lazy(() => import('./pages/ChatPage'))
const ForgotPasswordPage = lazy(() => import('./pages/ForgotPasswordPage'))
const HistoryPage = lazy(() => import('./pages/HistoryPage'))
const LoginPage = lazy(() => import('./pages/LoginPage'))
const RegisterPage = lazy(() => import('./pages/RegisterPage'))
const loadSettingsPage = () => import('./pages/SettingsPage')
const SettingsPage = lazy(loadSettingsPage)
const SettingsAppearance = lazy(async () => ({ default: (await loadSettingsPage()).SettingsAppearance }))
const SettingsChat = lazy(async () => ({ default: (await loadSettingsPage()).SettingsChat }))
const SettingsProfile = lazy(async () => ({ default: (await loadSettingsPage()).SettingsProfile }))
const SettingsRedirect = lazy(async () => ({ default: (await loadSettingsPage()).SettingsRedirect }))
const SettingsSecurity = lazy(async () => ({ default: (await loadSettingsPage()).SettingsSecurity }))

function ScrollToTop() {
  const location = useLocation()

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [location.pathname])

  return null
}

export default function App() {
  return (
    <Suspense fallback={<FullPageLoader />}>
      <ScrollToTop />
      <Routes>
        <Route element={<PublicLayout />}>
          <Route path="/" element={<LandingPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/about" element={<AboutPage />} />
        </Route>

        <Route element={<AuthLayout />}>
          <Route
            path="/login"
            element={<PublicOnlyRoute><LoginPage /></PublicOnlyRoute>}
          />
          <Route
            path="/register"
            element={<PublicOnlyRoute><RegisterPage /></PublicOnlyRoute>}
          />
          <Route
            path="/forgot-password"
            element={<PublicOnlyRoute><ForgotPasswordPage /></PublicOnlyRoute>}
          />
        </Route>

        <Route element={<AppLayout />}>
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/chat/:id" element={<ChatPage />} />
          <Route path="/profile" element={<Navigate to="/settings/profile" replace />} />
          <Route path="/settings" element={<SettingsPage />}>
            <Route index element={<SettingsRedirect />} />
            <Route path="appearance" element={<SettingsAppearance />} />
            <Route path="chat" element={<SettingsChat />} />
            <Route element={<ProtectedRoute />}>
              <Route path="profile" element={<SettingsProfile />} />
              <Route path="security" element={<SettingsSecurity />} />
            </Route>
          </Route>
          <Route element={<ProtectedRoute />}>
            <Route path="/history" element={<HistoryPage />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  )
}
