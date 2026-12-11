import { useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Award,
  BookOpen,
  ChevronLeft,
  Compass,
  GraduationCap,
  LogOut,
  Menu,
  MessagesSquare,
  Receipt,
  Users,
  X,
} from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'

const STUDENT_NAV = [
  { to: '/my/student/discover', label: 'Discover', icon: Compass },
  { to: '/my/student/courses', label: 'My Courses', icon: BookOpen },
  { to: '/my/student/community', label: 'Community', icon: Users },
  { to: '/my/student/certificate', label: 'Certificate', icon: Award },
  { to: '/my/student/orders', label: 'Orders', icon: Receipt },
]

function Brand({ collapsed }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white text-brand-600 shadow-md shadow-brand-900/25">
        <GraduationCap className="h-6 w-6" strokeWidth={2} aria-hidden="true" />
      </span>
      {!collapsed && (
        <div className="min-w-0 leading-tight">
          <p className="text-lg font-bold text-white">HRNAVINOS</p>
          <p className="text-[11px] font-bold tracking-[0.18em] text-brand-200">STUDENT</p>
        </div>
      )}
    </div>
  )
}

function SidebarBody({ collapsed, onNavigate, onLogout, onCollapse }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-2 px-5 py-6">
        <Brand collapsed={collapsed} />
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            className="hidden rounded-md border border-white/15 p-1.5 text-white/60 hover:text-white lg:block"
            aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}
          >
            <ChevronLeft className={`h-4 w-4 transition ${collapsed ? 'rotate-180' : ''}`} strokeWidth={2} />
          </button>
        )}
      </div>

      <nav className="flex-1 px-3" aria-label="Student portal">
        {!collapsed && <p className="mb-2 px-3 text-xs font-semibold tracking-wider text-brand-100/80">GENERAL</p>}
        <ul className="space-y-1">
          {STUDENT_NAV.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <NavLink
                to={to}
                onClick={onNavigate}
                title={collapsed ? label : undefined}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-3 text-[15px] transition ${
                    isActive ? 'bg-white/15 font-bold text-white' : 'text-white/75 hover:bg-white/5 hover:text-white'
                  } ${collapsed ? 'justify-center' : ''}`
                }
              >
                <Icon className="h-5 w-5 shrink-0" strokeWidth={2} aria-hidden="true" />
                {!collapsed && label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <div className="border-t border-white/10 px-3 py-5">
        <button
          type="button"
          onClick={onLogout}
          className={`flex w-full items-center gap-3 rounded-lg px-3 py-3 text-[15px] font-medium text-red-300 hover:bg-white/5 ${
            collapsed ? 'justify-center' : ''
          }`}
        >
          <LogOut className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
          {!collapsed && 'Logout'}
        </button>
      </div>
    </div>
  )
}

/**
 * The Student portal's frame: a dark menu on the left, the page on a white
 * panel beside it, and who is signed in at the top. In the ERP's own blue,
 * matching the staff sidebar.
 */
export function StudentPortalLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const current = STUDENT_NAV.find((item) => location.pathname.startsWith(item.to))
  const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ')
  const initials = [user?.first_name, user?.last_name]
    .filter(Boolean)
    .map((part) => part[0])
    .join('')
    .toUpperCase()

  async function signOut() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen bg-linear-to-b from-brand-900 to-[#172554]">
      {/* Desktop menu. */}
      <aside className={`sticky top-0 hidden h-screen shrink-0 lg:block ${collapsed ? 'w-24' : 'w-72'}`}>
        <SidebarBody collapsed={collapsed} onLogout={signOut} onCollapse={() => setCollapsed((value) => !value)} />
      </aside>

      {/* Phone menu, as a drawer. */}
      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-black/60"
            aria-label="Close menu"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="relative h-full w-72 bg-linear-to-b from-brand-900 to-[#172554]">
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              className="absolute right-3 top-3 rounded-md p-1.5 text-white/70 hover:text-white"
              aria-label="Close menu"
            >
              <X className="h-5 w-5" strokeWidth={2} />
            </button>
            <SidebarBody collapsed={false} onNavigate={() => setDrawerOpen(false)} onLogout={signOut} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col p-2 sm:p-4 lg:py-6 lg:pl-0 lg:pr-4">
        <div className="flex items-center justify-between px-2 pb-3 lg:hidden">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="rounded-md p-2 text-white/80 hover:text-white"
            aria-label="Open menu"
          >
            <Menu className="h-6 w-6" strokeWidth={2} />
          </button>
          <Brand collapsed={false} />
          <span className="w-10" />
        </div>

        <div className="relative flex-1 rounded-3xl bg-white p-4 sm:p-8">
          <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <h1 className="text-2xl font-bold text-slate-900">{current?.label ?? 'Student Portal'}</h1>
            <div className="flex items-center gap-3 rounded-xl border border-slate-200 px-3 py-2">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-800">
                {initials || 'S'}
              </span>
              <div className="leading-tight">
                <p className="text-sm font-bold text-slate-900">{name || 'Student'}</p>
                <p className="text-xs text-slate-500">Student</p>
              </div>
            </div>
          </header>
          <Outlet />

          {location.pathname !== '/my/student/community' && (
            <NavLink
              to="/my/student/community"
              className="fixed bottom-6 right-6 z-30 inline-flex items-center gap-2 rounded-full bg-brand-500 px-5 py-3 text-sm font-bold text-white shadow-lg hover:bg-brand-600"
            >
              <MessagesSquare className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
              Community
            </NavLink>
          )}
        </div>
      </div>
    </div>
  )
}
