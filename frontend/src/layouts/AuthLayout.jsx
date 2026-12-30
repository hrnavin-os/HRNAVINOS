import { Outlet } from 'react-router-dom'
import { GraduationCap } from 'lucide-react'

// The sign-in screen: a brand panel beside the form from lg up. Below that the
// panel would push the form off a phone's screen, so only the name stays.
export function AuthLayout() {
  return (
    <div className="flex min-h-screen bg-white">
      <div className="relative hidden w-[42%] shrink-0 flex-col justify-between overflow-hidden bg-brand-800 p-12 text-white lg:flex">
        <GraduationCap
          className="absolute -right-24 -bottom-20 h-112 w-112 text-white/5"
          strokeWidth={1}
          aria-hidden="true"
        />
        <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-white text-brand-700">
          <GraduationCap className="h-6 w-6" strokeWidth={2} aria-hidden="true" />
        </span>
        <div className="relative">
          <p className="text-4xl font-semibold tracking-tight">HRNAVINOS ERP</p>
          <p className="mt-3 max-w-sm text-base text-brand-100">Admissions, payments, classes and attendance.</p>
        </div>
      </div>
      <div className="flex flex-1 items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-10 flex items-center gap-2.5 lg:hidden">
            <span className="flex h-9 w-9 items-center justify-center rounded-md bg-brand-600 text-white">
              <GraduationCap className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
            </span>
            <span className="text-lg font-semibold tracking-tight text-slate-900">HRNAVINOS ERP</span>
          </div>
          <Outlet />
        </div>
      </div>
    </div>
  )
}
