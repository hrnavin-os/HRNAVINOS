import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { NewPasswordPage } from '@/pages/auth/NewPasswordPage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'

export function ProtectedRoute({ permission, blockScoped, roles }) {
  const { isAuthenticated, isLoading, hasPermission, user } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LoadingSpinner />
      </div>
    )
  }

  if (!isAuthenticated) {
    // A student's pages send a signed-out visitor to the Student login.
    const signIn = roles?.includes('Student') ? '/studentlogin' : '/login'
    return <Navigate to={signIn} state={{ from: location }} replace />
  }

  if (user?.must_change_password) return <NewPasswordPage />

  if (permission && !hasPermission(permission)) {
    return <Navigate to="/unauthorized" replace />
  }

  // The Student and Teacher portals are for those roles' own logins only.
  if (roles && !roles.includes(user?.role)) {
    return <Navigate to="/unauthorized" replace />
  }

  // Section Admins are scoped to their own section's leads and shouldn't
  // reach section-agnostic pages like Form Collection, even via direct URL.
  if (blockScoped && user?.scoped_section) {
    return <Navigate to="/unauthorized" replace />
  }

  return <Outlet />
}
