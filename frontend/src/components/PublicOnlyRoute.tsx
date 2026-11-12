import { Navigate, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuth } from '../contexts/AuthContext'
import FullPageLoader from './FullPageLoader'

export default function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  const state = location.state as { from?: string } | null

  if (loading) return <FullPageLoader />
  if (user && !user.isAnonymous) return <Navigate to={state?.from ?? '/chat'} replace />

  return children
}
