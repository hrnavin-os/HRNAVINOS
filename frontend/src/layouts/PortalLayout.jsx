import { useState } from 'react'
import { Link, Outlet, useNavigate } from 'react-router-dom'
import { GraduationCap, LogOut } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { AccountSecurityModal } from '@/components/account/AccountSecurityModal'
import { Button } from '@/components/ui/Button'
import { PERMISSIONS } from '@/constants/permissions'

const PORTAL_NAMES = { Student: 'Student Portal', Tutor: 'Teacher Portal' }

// The frame of the Student and Teacher portals: the institute's name, who is
// signed in, and Sign out. No staff sidebar - these logins have one page each.
export function PortalLayout() {
  const { user, logout, hasPermission } = useAuth()
  const navigate = useNavigate()
  const [accountOpen, setAccountOpen] = useState(false)

  async function signOut() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-brand-800 text-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/15 ring-1 ring-white/25">
              <GraduationCap className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <p className="text-base font-bold tracking-tight">HRNAVINOS</p>
              <p className="truncate text-xs text-white/80">{PORTAL_NAMES[user?.role] ?? 'Portal'}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {/* A teacher still marks the classroom register on the staff page
                they had before this portal became their home. */}
            {user?.role === 'Tutor' && hasPermission(PERMISSIONS.ATTENDANCE_VIEW) && (
              <Link to="/attendance" className="text-sm font-medium text-white underline-offset-4 hover:underline">
                Attendance register
              </Link>
            )}
            <button
              type="button"
              onClick={() => setAccountOpen(true)}
              title="Change password and two-step sign-in"
              className="text-sm font-medium text-white underline-offset-4 hover:underline"
            >
              {[user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'Your login'}
            </button>
            <Button variant="secondary" onClick={signOut}>
              <LogOut className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Outlet />
      </main>
      {accountOpen && <AccountSecurityModal onClose={() => setAccountOpen(false)} />}
    </div>
  )
}
