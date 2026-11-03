import { useEffect } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import PublicOnlyRoute from './components/PublicOnlyRoute'
import AppLayout from './layouts/AppLayout'
import AuthLayout from './layouts/AuthLayout'
import PublicLayout from './layouts/PublicLayout'
import AboutPage from './pages/AboutPage'
import ChatPage from './pages/ChatPage'
import ForgotPasswordPage from './pages/ForgotPasswordPage'
import HistoryPage from './pages/HistoryPage'
import LandingPage from './pages/LandingPage'
import LoginPage from './pages/LoginPage'
import NotFoundPage from './pages/NotFoundPage'
import RegisterPage from './pages/RegisterPage'
import SettingsPage, {
  SettingsAppearance,
  SettingsChat,
  SettingsProfile,
  SettingsRedirect,
  SettingsSecurity,
} from './pages/SettingsPage'
import './App.css'
import './PublicPages.css'

function ScrollToTop() {
  const location = useLocation()

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [location.pathname])

  return null
}

export default function App() {
  return (
    <>
      <ScrollToTop />
      <Routes>
        <Route element={<PublicLayout />}>
          <Route path="/" element={<LandingPage />} />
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
    </>
  )
}
