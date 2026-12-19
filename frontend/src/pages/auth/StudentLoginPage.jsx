import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  BookOpenCheck,
  CalendarCheck,
  GraduationCap,
  Lock,
  Mail,
  ShieldCheck,
  Wallet,
} from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/services/apiClient'
import { Input, FIELD_LABEL } from '@/components/ui/Input'
import { PasswordInput } from '@/components/ui/PasswordInput'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'

const PORTAL_HOME = '/my/student'

const PERKS = [
  { icon: CalendarCheck, title: 'Classes & attendance', text: 'Your timetable and every session you have attended.' },
  { icon: BookOpenCheck, title: 'Lessons & recordings', text: 'Course material and class recordings in one place.' },
  { icon: Wallet, title: 'Payments & invoices', text: 'What you have paid, what is due, and your receipts.' },
]

// Taller fields than the ERP's 36px, with room on the left for an icon.
const FIELD_INPUT = 'h-11! pl-10! text-[15px]'

// A field's leading icon, centred on the 44px control (not on the control
// plus its error line, which would push it down when an error appears).
function FieldIcon({ icon: Icon }) {
  return (
    <span className="pointer-events-none absolute left-3.5 top-0 flex h-11 items-center text-slate-400">
      <Icon className="h-4 w-4" aria-hidden="true" />
    </span>
  )
}

function Brand({ light = false }) {
  return (
    <div className="flex items-center gap-3">
      <span
        className={`flex h-11 w-11 items-center justify-center rounded-2xl ${
          light ? 'bg-white/15 ring-1 ring-white/25 backdrop-blur' : 'bg-brand-600 text-white shadow-lg shadow-brand-600/30'
        }`}
      >
        <GraduationCap className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
      </span>
      <span className="leading-none">
        <span className={`font-display block text-lg font-extrabold ${light ? 'text-white' : 'text-slate-900'}`}>
          HRNAVINOS
        </span>
        <span
          className={`mt-1 block text-[11px] font-semibold uppercase tracking-[0.16em] ${
            light ? 'text-white/70' : 'text-slate-400'
          }`}
        >
          Learn · Grow · Get placed
        </span>
      </span>
    </div>
  )
}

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
    <div className="student-theme flex min-h-screen bg-white">
      {/* The welcome side: half the screen on a laptop, gone on a phone. */}
      <aside className="relative hidden w-[52%] overflow-hidden bg-brand-700 text-white lg:flex">
        {/* Depth: a gradient, two soft glows and a faint dot grid. */}
        <div className="absolute inset-0 bg-linear-to-br from-brand-600 via-brand-700 to-indigo-900" aria-hidden="true" />
        <div
          className="absolute -left-24 -top-24 h-96 w-96 rounded-full bg-sky-400/30 blur-3xl"
          aria-hidden="true"
        />
        <div
          className="absolute -bottom-32 -right-20 h-[28rem] w-[28rem] rounded-full bg-indigo-400/30 blur-3xl"
          aria-hidden="true"
        />
        <div
          className="absolute inset-0 opacity-[0.12] [background-image:radial-gradient(white_1px,transparent_1px)] [background-size:22px_22px]"
          aria-hidden="true"
        />

        <div className="relative flex w-full flex-col justify-between p-12 xl:p-16">
          <Brand light />

          <div className="max-w-lg">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-white/90 ring-1 ring-white/20">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" aria-hidden="true" />
              Student Portal
            </span>
            <h2 className="font-display mt-5 text-4xl font-extrabold leading-[1.1] xl:text-5xl">
              Everything for your course, in one place.
            </h2>
            <p className="mt-4 text-base text-white/75">
              Follow your classes, catch up on lessons and keep track of your fees - from any device.
            </p>

            <ul className="mt-10 space-y-3">
              {PERKS.map((perk) => (
                <li
                  key={perk.title}
                  className="flex items-start gap-4 rounded-2xl bg-white/[0.07] p-4 ring-1 ring-white/15 backdrop-blur-sm"
                >
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/15">
                    <perk.icon className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
                  </span>
                  <span>
                    <span className="block text-sm font-semibold">{perk.title}</span>
                    <span className="mt-0.5 block text-[13px] text-white/70">{perk.text}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <p className="text-xs text-white/55">© {new Date().getFullYear()} HRNAVINOS</p>
        </div>
      </aside>

      {/* The form side. */}
      <main className="flex flex-1 flex-col bg-[var(--student-ground)] lg:bg-white">
        {/* A brand band for a phone, where the welcome side is hidden. */}
        <div className="relative overflow-hidden bg-linear-to-br from-brand-600 to-indigo-800 px-6 pb-16 pt-8 lg:hidden">
          <div
            className="absolute -right-16 -top-16 h-56 w-56 rounded-full bg-sky-400/30 blur-3xl"
            aria-hidden="true"
          />
          <div className="relative">
            <Brand light />
          </div>
        </div>

        <div className="-mt-10 flex flex-1 items-start justify-center px-4 pb-10 lg:mt-0 lg:items-center lg:px-10">
          <div className="w-full max-w-md rounded-3xl bg-white p-7 shadow-xl shadow-slate-900/5 ring-1 ring-slate-200 sm:p-9 lg:rounded-none lg:p-0 lg:shadow-none lg:ring-0">
            <p className="text-sm font-semibold text-brand-600">Welcome back 👋</p>
            <h1 className="font-display mt-1 text-3xl font-extrabold text-slate-900">Sign in to your portal</h1>
            <p className="mt-2 text-sm text-slate-500">Use the email and password the institute sent you.</p>

            <form className="mt-8 space-y-5" onSubmit={handleSubmit(onSubmit)} noValidate>
              <ErrorMessage message={loginError} />

              <div>
                <label htmlFor="student-email" className={FIELD_LABEL}>
                  Email
                </label>
                <div className="relative">
                  <FieldIcon icon={Mail} />
                  <Input
                    id="student-email"
                    type="email"
                    autoComplete="email"
                    placeholder="you@example.com"
                    className={FIELD_INPUT}
                    error={errors.email?.message}
                    {...register('email', { required: 'Email is required' })}
                  />
                </div>
              </div>

              <div>
                <label htmlFor="student-password" className={FIELD_LABEL}>
                  Password
                </label>
                <div className="relative">
                  <FieldIcon icon={Lock} />
                  <PasswordInput
                    id="student-password"
                    autoComplete="current-password"
                    inputMode="text"
                    placeholder="Your mobile number"
                    className={FIELD_INPUT}
                    error={errors.password?.message}
                    {...register('password', { required: 'Password is required' })}
                  />
                </div>
                <p className="mt-2 rounded-lg bg-brand-50 px-3 py-2 text-xs text-brand-800">
                  First time here? Your password is your 10-digit mobile number, unless you have set one of your own.
                </p>
              </div>

              <Button type="submit" className="group h-11! w-full text-[15px]! font-semibold!" disabled={isSubmitting}>
                {isSubmitting ? (
                  'Signing in…'
                ) : (
                  <>
                    Sign in
                    <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                  </>
                )}
              </Button>
            </form>

            <div className="mt-8 flex items-center gap-3 text-xs text-slate-400">
              <span className="h-px flex-1 bg-slate-200" />
              <span className="inline-flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Need help signing in? Contact the institute.
              </span>
              <span className="h-px flex-1 bg-slate-200" />
            </div>

            <p className="mt-6 text-center text-sm text-slate-500">
              Staff member?{' '}
              <Link to="/login" className="font-semibold text-brand-600 hover:text-brand-700 hover:underline">
                Sign in here
              </Link>
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
