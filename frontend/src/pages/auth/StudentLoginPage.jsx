import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { BookOpenCheck, CalendarCheck, GraduationCap, Wallet } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/services/apiClient'
import { Input } from '@/components/ui/Input'
import { PasswordInput } from '@/components/ui/PasswordInput'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'

const PORTAL_HOME = '/my/student'

const PERKS = [
  { icon: CalendarCheck, text: 'Your classes and attendance' },
  { icon: BookOpenCheck, text: 'Course lessons and recordings' },
  { icon: Wallet, text: 'Payments and invoices' },
]

// The Student Portal's own sign-in, at /studentlogin: the address staff send
// students from the lead's Credentials tab. Students only - the backend
// refuses a staff login sent with portal "student" - and dressed as the
// portal is, so a student knows they are in the right place.
export function StudentLoginPage() {
  const { login, isAuthenticated, isLoading, user } = useAuth()
  const navigate = useNavigate()
  const [loginError, setLoginError] = useState(null)

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({ defaultValues: { email: '', password: '' } })

  // Already signed in as a student: straight to the portal.
  if (!isLoading && isAuthenticated && user?.role === 'Student') {
    return <Navigate to={PORTAL_HOME} replace />
  }

  async function onSubmit(values) {
    setLoginError(null)
    try {
      await login(values.email.trim(), values.password.trim(), { portal: 'student' })
      navigate(PORTAL_HOME, { replace: true })
    } catch (error) {
      setLoginError(getApiErrorMessage(error))
    }
  }

  return (
    <div className="student-theme flex min-h-screen items-center justify-center bg-[var(--student-ground)] px-4 py-10">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl shadow-slate-200/60 md:grid-cols-2">
        {/* The welcome side. Hidden on a phone, where the form is all there is room for. */}
        <div className="hidden flex-col justify-between bg-linear-to-br from-brand-600 to-brand-800 p-10 text-white md:flex">
          <div className="flex items-center gap-2.5">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/15">
              <GraduationCap className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
            </span>
            <span className="leading-none">
              <span className="font-display block text-lg font-extrabold">HRNAVINOS</span>
              <span className="mt-1 block text-[11px] font-semibold uppercase tracking-[0.14em] text-white/70">
                Learn · Grow · Get placed
              </span>
            </span>
          </div>
          <div>
            <h2 className="font-display text-3xl font-extrabold leading-tight">Welcome to your Student Portal</h2>
            <ul className="mt-6 space-y-3">
              {PERKS.map((perk) => (
                <li key={perk.text} className="flex items-center gap-3 text-sm text-white/90">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/15">
                    <perk.icon className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
                  </span>
                  {perk.text}
                </li>
              ))}
            </ul>
          </div>
          <p className="text-xs text-white/60">Need help signing in? Contact the institute.</p>
        </div>

        <div className="p-8 sm:p-10">
          {/* The brand again for a phone, where the welcome side is hidden. */}
          <div className="mb-8 flex items-center gap-2.5 md:hidden">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-600 text-white">
              <GraduationCap className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
            </span>
            <span className="font-display text-[17px] font-extrabold text-slate-900">HRNAVINOS</span>
          </div>

          <h1 className="font-display text-2xl font-extrabold text-slate-900">Student Login</h1>
          <p className="mt-1.5 text-sm text-slate-500">Sign in with the details the institute sent you.</p>

          <form className="mt-7 space-y-4" onSubmit={handleSubmit(onSubmit)}>
            <ErrorMessage message={loginError} />
            <Input
              label="Email"
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              error={errors.email?.message}
              {...register('email', { required: 'Email is required' })}
            />
            <div>
              <PasswordInput
                label="Password"
                autoComplete="current-password"
                inputMode="text"
                placeholder="Your mobile number"
                error={errors.password?.message}
                {...register('password', { required: 'Password is required' })}
              />
              <p className="mt-1 text-xs text-slate-500">
                Your 10-digit mobile number, unless you have set a password of your own.
              </p>
            </div>
            <Button type="submit" className="h-10 w-full" disabled={isSubmitting}>
              {isSubmitting ? 'Signing in…' : 'Sign in'}
            </Button>
          </form>

          <p className="mt-8 text-center text-xs text-slate-400">
            Staff member?{' '}
            <Link to="/login" className="font-medium text-brand-600 hover:underline">
              Sign in here
            </Link>
          </p>
        </div>
      </div>
    </div>
  )
}
