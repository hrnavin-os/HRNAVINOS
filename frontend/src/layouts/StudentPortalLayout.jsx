import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Award,
  BookOpen,
  Compass,
  GraduationCap,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Receipt,
  UserRound,
  X,
} from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'

const STUDENT_NAV = [
  { to: '/my/student/discover', label: 'Discover', icon: Compass },
  { to: '/my/student/courses', label: 'My Courses', icon: BookOpen },
  { to: '/my/student/orders', label: 'Orders', icon: Receipt },
  { to: '/my/student/certificate', label: 'Certificate', icon: Award },
  { to: '/my/student/profile', label: 'My Profile', icon: UserRound },
]

const SIDEBAR_BG = 'bg-linear-to-b from-brand-900 to-[#172554]'

function initialsOf(user, fallback) {
  return (
    [user?.first_name, user?.last_name]
      .filter(Boolean)
      .map((part) => part[0])
      .join('')
      .toUpperCase() || fallback
  )
}

function Sidebar({ nav, portalName, collapsed, onToggle, onNavigate, onLogout, onClose }) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-14 shrink-0 items-center gap-2.5 border-b border-white/10 px-4">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white text-brand-600 shadow-md shadow-brand-900/25">
          <GraduationCap className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
        </span>
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <p className="truncate text-[15px] font-bold tracking-tight text-white">HRNAVINOS</p>
            <p className="truncate text-[11px] font-medium text-brand-100/80">{portalName}</p>
          </div>
        )}
        {onToggle && (
          <button
            type="button"
            onClick={onToggle}
            className="ml-auto hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white/70 hover:bg-white/10 hover:text-white md:flex"
            aria-label={collapsed ? 'Expand menu' : 'Collapse menu'}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4.5 w-4.5" strokeWidth={1.75} />
            ) : (
              <PanelLeftClose className="h-4.5 w-4.5" strokeWidth={1.75} />
            )}
          </button>
        )}
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="ml-auto rounded-lg p-1.5 text-white/70 hover:bg-white/10 hover:text-white"
            aria-label="Close menu"
          >
            <X className="h-5 w-5" strokeWidth={2} />
          </button>
        )}
      </div>

      <nav className={`flex-1 space-y-0.5 overflow-y-auto py-4 ${collapsed ? 'px-2' : 'px-3'}`} aria-label={portalName}>
        {nav.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              `flex h-10 items-center gap-3 rounded-lg text-sm font-medium transition-colors ${
                collapsed ? 'justify-center' : 'px-3'
              } ${isActive ? 'bg-white/15 text-white' : 'text-brand-100/80 hover:bg-white/10 hover:text-white'}`
            }
          >
            <Icon className="h-4.5 w-4.5 shrink-0" strokeWidth={2} aria-hidden="true" />
            {!collapsed && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      <div className={`border-t border-white/10 py-3 ${collapsed ? 'px-2' : 'px-3'}`}>
        <button
          type="button"
          onClick={onLogout}
          title={collapsed ? 'Logout' : undefined}
          className={`flex h-10 w-full items-center gap-3 rounded-lg text-sm font-medium text-brand-100/80 hover:bg-white/10 hover:text-white ${
            collapsed ? 'justify-center' : 'px-3'
          }`}
        >
          <LogOut className="h-4.5 w-4.5" strokeWidth={2} aria-hidden="true" />
          {!collapsed && 'Logout'}
        </button>
      </div>
    </div>
  )
}

/**
 * The frame of the Student and Teacher portals, built like the staff ERP's:
 * the blue menu on the left, a white bar with the page's name and who is
 * signed in across the top, and the page on the light ground below. Clicking
 * your name opens My Profile.
 */
export function SidebarPortalLayout({ nav, portalName, roleLabel, profilePath }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const current = nav.find((item) => (item.end ? location.pathname === item.to : location.pathname.startsWith(item.to)))
  const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || roleLabel

  async function signOut() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex h-screen bg-slate-50">
      <aside
        className={`hidden shrink-0 transition-[width] duration-200 md:block ${SIDEBAR_BG} ${collapsed ? 'w-18' : 'w-60'}`}
      >
        <Sidebar nav={nav} portalName={portalName} collapsed={collapsed} onToggle={() => setCollapsed((value) => !value)} onLogout={signOut} />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 md:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-slate-900/40"
            aria-label="Close menu"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className={`relative h-full w-64 shadow-xl ${SIDEBAR_BG}`}>
            <Sidebar
              nav={nav}
              portalName={portalName}
              collapsed={false}
              onNavigate={() => setDrawerOpen(false)}
              onLogout={signOut}
              onClose={() => setDrawerOpen(false)}
            />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              className="-ml-1.5 rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" strokeWidth={2} />
            </button>
            <h1 className="truncate text-sm font-semibold text-slate-900">{current?.label ?? portalName}</h1>
          </div>
          <Link
            to={profilePath}
            className="flex items-center gap-3 rounded-lg px-2 py-1 hover:bg-slate-50"
            title="My Profile"
          >
            <div className="hidden text-right sm:block">
              <p className="text-sm font-medium leading-tight text-slate-900">{name}</p>
              <p className="text-xs leading-tight text-slate-500">{roleLabel}</p>
            </div>
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700 ring-1 ring-brand-100">
              {initialsOf(user, roleLabel[0])}
            </span>
          </Link>
        </header>

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}

export function StudentPortalLayout() {
  return (
    <SidebarPortalLayout
      nav={STUDENT_NAV}
      portalName="Student Portal"
      roleLabel="Student"
      profilePath="/my/student/profile"
    />
  )
}
