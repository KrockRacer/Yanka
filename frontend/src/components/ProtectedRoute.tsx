import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import FullPageLoader from './FullPageLoader'

export default function ProtectedRoute() {
  const { user, loading, accountDeleted } = useAuth()
  const location = useLocation()

  if (loading) return <FullPageLoader />
  if (!user || user.isAnonymous) {
    if (accountDeleted) return <Navigate to="/" replace />

    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    )
  }

  return <Outlet />
}
