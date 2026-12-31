import { useNavigate } from 'react-router-dom'
import { KeyRound } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { ChangePasswordForm } from '@/components/account/ChangePasswordForm'

/**
 * Stands in for every page until somebody signed in with a password others
 * know - a student's mobile number, one staff typed or generated, one that
 * was shared - has chosen their own. The API refuses everything else until
 * then, so there is nothing to show behind it. See ProtectedRoute.
 */
export function NewPasswordPage() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const isStudent = user?.role === 'Student'

  async function signOut() {
    await logout()
    navigate(isStudent ? '/studentlogin' : '/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
          <KeyRound className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
        </span>
        <h1 className="mt-4 text-xl font-semibold tracking-tight text-slate-900">Choose a new password</h1>
        <p className="mt-1.5 mb-6 text-sm text-slate-500">
          {isStudent
            ? 'Your mobile number is known to others, so set a password only you know. You will use it from now on.'
            : 'The password you signed in with is known to others. Set one only you know to continue.'}
        </p>
        <ChangePasswordForm currentLabel="Password you just signed in with" submitLabel="Save and continue" />
        <button
          type="button"
          onClick={signOut}
          className="mt-4 w-full text-center text-sm font-medium text-slate-500 hover:text-slate-700"
        >
          Log out
        </button>
      </div>
    </div>
  )
}
