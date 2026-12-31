import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ChevronDown, GraduationCap, House, KeyRound, LogOut, UserRound } from 'lucide-react'
import { MEDIA_BASE_URL } from '@/constants/config'
import { useAuth } from '@/hooks/useAuth'
import { useMyStudent } from '@/hooks/useMyStudent'
import { STUDENT_SECTIONS } from '@/constants/studentSections'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { AccountSecurityModal } from '@/components/account/AccountSecurityModal'
import { ProgramChoiceGate } from '@/components/studentPortal/ProgramChoiceGate'

const HOME = '/my/student/home'

// The menu bar: Home, then the five sections.
const MENU = [{ to: HOME, label: 'Home', icon: House }, ...STUDENT_SECTIONS]

function initialsOf(user, fallback) {
  return (
    [user?.first_name, user?.last_name]
      .filter(Boolean)
      .map((part) => part[0])
      .join('')
      .toUpperCase() || fallback
  )
}

function Brand() {
  return (
    <Link to={HOME} className="flex shrink-0 items-center gap-2.5">
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white shadow-[0_6px_16px_-6px] shadow-brand-600">
        <GraduationCap className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
      </span>
      <span className="leading-none">
        <span className="font-display block text-[17px] font-extrabold text-slate-900">HRNAVINOS</span>
        <span className="mt-0.5 block text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-600">
          Learn · Grow · Get placed
        </span>
      </span>
    </Link>
  )
}

function ProfileMenu({ user, name, photoUrl, onChangePassword, onLogout }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    function close(event) {
      if (event.type === 'keydown' ? event.key === 'Escape' : !box.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex items-center gap-2 rounded-full border border-slate-200 bg-white py-1 pl-1 pr-2.5 hover:border-brand-200"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        {photoUrl ? (
          <img src={`${MEDIA_BASE_URL}${photoUrl}`} alt="" className="h-8 w-8 rounded-full object-cover" />
        ) : (
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-linear-to-br from-brand-600 to-brand-400 text-xs font-bold text-white">
            {initialsOf(user, 'S')}
          </span>
        )}
        <span className="hidden max-w-36 truncate text-sm font-semibold text-slate-800 sm:block">{name}</span>
        <ChevronDown className="h-4 w-4 text-slate-400" aria-hidden="true" />
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 z-40 mt-2 w-56 overflow-hidden rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl"
        >
          <div className="px-3 py-2">
            <p className="truncate text-sm font-semibold text-slate-900">{name}</p>
            <p className="truncate text-xs text-slate-500">{user?.email ?? 'Student'}</p>
          </div>
          <Link
            to="/my/student/profile"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-slate-700 hover:bg-brand-50 hover:text-brand-700"
          >
            <UserRound className="h-4 w-4" aria-hidden="true" />
            My profile
          </Link>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false)
              onChangePassword()
            }}
            className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-slate-700 hover:bg-brand-50 hover:text-brand-700"
          >
            <KeyRound className="h-4 w-4" aria-hidden="true" />
            Change password
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={onLogout}
            className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-slate-700 hover:bg-red-50 hover:text-red-700"
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Log out
          </button>
        </div>
      )}
    </div>
  )
}

/**
 * The Student portal's frame. Unlike the staff ERP and the Teacher portal it
 * has no side menu: a slim bar on top with the logo and the profile menu, and
 * a floating pill-shaped menu bar along the bottom on every screen size. Home
 * is a dashboard of the student's course, fees and classes. The `student-theme` class sets the
 * portal's radii, type and ground (see styles/index.css), so the pages and
 * their modals take the portal's look.
 */
export function StudentPortalLayout() {
  const { user, logout } = useAuth()
  // The same page every section reads, so a new photo shows here at once.
  const student = useMyStudent()
  const navigate = useNavigate()
  const [changingPassword, setChangingPassword] = useState(false)
  const location = useLocation()

  const current = STUDENT_SECTIONS.find((item) => location.pathname.startsWith(item.to))
  const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'Student'
  // A course that comes with a Certification Course or a Value-Added Program
  // of the student's choice: until they pick, the choice is the whole portal.
  const choice = student.data?.program_choice
  const gated = Boolean(choice?.pending)

  async function signOut() {
    await logout()
    navigate('/studentlogin', { replace: true })
  }

  return (
    <div className="student-theme min-h-screen text-slate-800">
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-[var(--student-ground)]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-6 px-4 sm:px-6">
          <Brand />
          <ProfileMenu
            user={user}
            name={name}
            photoUrl={student.data?.photo_url}
            onChangePassword={() => setChangingPassword(true)}
            onLogout={signOut}
          />
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-40 pt-8 sm:px-6">
        {/* Held until the page has loaded, so a student who still has to
            choose doesn't see the portal flash up first. */}
        {student.isLoading ? (
          <LoadingSpinner />
        ) : gated ? (
          <ProgramChoiceGate choice={choice} />
        ) : (
          <>
            {/* A section's own page only: a page inside it, such as one course,
                has a heading of its own. */}
            {current?.title && location.pathname.replace(/\/$/, '') === current.to && (
              <div className="mb-7">
                <h1 className="font-display text-2xl font-extrabold text-slate-900 sm:text-3xl">{current.title}</h1>
                <p className="mt-1.5 max-w-2xl text-sm text-slate-500">{current.subtitle}</p>
              </div>
            )}
            <Outlet />
          </>
        )}
      </main>

      {changingPassword && <AccountSecurityModal passwordOnly onClose={() => setChangingPassword(false)} />}

      {/* The menu: a floating brand pill, each section's icon over its name.
          Below it the page fades out, so nothing reads as cut off behind it. */}
      {!gated && (
        <nav
          className="pointer-events-none fixed inset-x-0 bottom-0 z-30 bg-linear-to-t from-[var(--student-ground)] via-[var(--student-ground)]/90 to-transparent px-3 pt-6 pb-[max(1rem,env(safe-area-inset-bottom))]"
          aria-label="Student portal"
        >
          <div className="pointer-events-auto mx-auto flex h-16 max-w-lg items-center justify-around rounded-full bg-brand-600 px-2 shadow-[0_16px_36px_-12px] shadow-brand-700/60">
            {MENU.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `flex h-14 min-w-0 flex-1 flex-col items-center justify-center gap-1 rounded-full transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/70 ${
                    isActive ? 'bg-white/15 text-white' : 'text-white/80 hover:text-white'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon className="h-[22px] w-[22px]" strokeWidth={isActive ? 2.5 : 2} aria-hidden="true" />
                    <span className="max-w-full truncate text-[11px] font-semibold leading-none">{label}</span>
                  </>
                )}
              </NavLink>
            ))}
          </div>
        </nav>
      )}
    </div>
  )
}
