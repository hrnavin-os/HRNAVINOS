import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { Award, BookOpen, ChevronDown, Compass, GraduationCap, LogOut, Receipt, UserRound } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'

const STUDENT_NAV = [
  {
    to: '/my/student/discover',
    label: 'Discover',
    icon: Compass,
    // Discover opens with a banner of its own instead of a page title.
  },
  {
    to: '/my/student/courses',
    label: 'My Courses',
    icon: BookOpen,
    title: 'My learning',
    subtitle: 'Your courses, your classes and how far you have got.',
  },
  {
    to: '/my/student/orders',
    label: 'Orders',
    icon: Receipt,
    title: 'Orders & payments',
    subtitle: 'Every payment, its approvals and its invoice.',
  },
  {
    to: '/my/student/certificate',
    label: 'Certificate',
    icon: Award,
    title: 'Certificates',
    subtitle: 'Finish your course to earn your HRNAVINOS certificate.',
  },
  {
    to: '/my/student/profile',
    label: 'Profile',
    icon: UserRound,
    title: 'My profile',
    subtitle: 'Keep your details, documents and links up to date for placement.',
  },
]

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
    <Link to="/my/student/discover" className="flex shrink-0 items-center gap-2.5">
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

function ProfileMenu({ user, name, onLogout }) {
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
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-linear-to-br from-brand-500 to-indigo-500 text-xs font-bold text-white">
          {initialsOf(user, 'S')}
        </span>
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
 * has no side menu: a light bar across the top with the sections as tabs (a
 * tab bar along the bottom on phones), on a warm cream ground. The
 * `student-theme` class re-points the brand colours, radii and type (see
 * styles/index.css), so the pages and their modals take the portal's look.
 */
export function StudentPortalLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const current = STUDENT_NAV.find((item) => location.pathname.startsWith(item.to))
  const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'Student'

  async function signOut() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="student-theme min-h-screen text-slate-800">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
          <Brand />
          <nav className="hidden flex-1 items-center justify-center gap-1 md:flex" aria-label="Student portal">
            {STUDENT_NAV.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `inline-flex h-9 items-center gap-2 rounded-full px-4 text-sm font-semibold transition-colors ${
                    isActive ? 'bg-brand-600 text-white shadow-sm' : 'text-slate-600 hover:bg-white hover:text-slate-900'
                  }`
                }
              >
                <Icon className="h-4 w-4" strokeWidth={2.25} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto md:ml-0">
            <ProfileMenu user={user} name={name} onLogout={signOut} />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-28 pt-8 sm:px-6 md:pb-16">
        {current?.title && (
          <div className="mb-7">
            <h1 className="font-display text-2xl font-extrabold text-slate-900 sm:text-3xl">{current.title}</h1>
            <p className="mt-1.5 max-w-2xl text-sm text-slate-500">{current.subtitle}</p>
          </div>
        )}
        <Outlet />
      </main>

      {/* Phones: the sections as an app-style tab bar. */}
      <nav
        className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 px-2 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
        aria-label="Student portal"
      >
        <div className="grid grid-cols-5">
          {STUDENT_NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex flex-col items-center gap-1 py-2.5 text-[11px] font-semibold ${
                  isActive ? 'text-brand-600' : 'text-slate-500'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span
                    className={`flex h-7 w-12 items-center justify-center rounded-full transition-colors ${
                      isActive ? 'bg-brand-100' : ''
                    }`}
                  >
                    <Icon className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
                  </span>
                  {label}
                </>
              )}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  )
}
