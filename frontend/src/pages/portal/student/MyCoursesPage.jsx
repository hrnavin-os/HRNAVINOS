import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BookOpen, CalendarCheck, Check, CreditCard, GraduationCap, ShieldCheck, Wallet } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import {
  CourseIcon,
  CourseStatusBadge,
  EmptyState,
  PLAN_LABELS,
  ProgressRing,
  SearchBox,
  courseLook,
} from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

const OUTLINE_LINK =
  'inline-flex h-11 items-center justify-center rounded-md border border-slate-300 bg-white px-5 text-sm font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700'

// The road from buying a course to the course opening.
const JOURNEY = [
  { key: 'bought', label: 'Course chosen', icon: BookOpen },
  { key: 'pay', label: 'Pay & upload screenshot', icon: CreditCard },
  { key: 'approval', label: 'Finance & Operation Coordinator approve', icon: ShieldCheck },
  { key: 'open', label: 'Start learning', icon: GraduationCap },
]

function Journey({ status }) {
  const reached = status === 'payment_due' ? 1 : status === 'awaiting_approval' ? 2 : 3
  return (
    <ol className="grid gap-4 sm:grid-cols-4 sm:gap-2">
      {JOURNEY.map(({ key, label, icon: Icon }, step) => {
        const done = step < reached
        const current = step === reached
        return (
          <li key={key} className="relative flex items-center gap-3 sm:flex-col sm:text-center">
            {step > 0 && (
              <span
                aria-hidden="true"
                className={`absolute left-[calc(-50%+1.75rem)] right-[calc(50%+1.75rem)] top-[22px] hidden h-1 rounded-full sm:block ${
                  done || current ? 'bg-brand-400' : 'bg-slate-200'
                }`}
              />
            )}
            <span
              className={`relative flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${
                done
                  ? 'bg-brand-500 text-white'
                  : current
                    ? 'bg-white text-brand-600 ring-2 ring-brand-500 ring-offset-2 ring-offset-white'
                    : 'bg-slate-50 text-slate-400'
              }`}
            >
              {done ? <Check className="h-5 w-5" strokeWidth={3} /> : <Icon className="h-5 w-5" strokeWidth={2} />}
            </span>
            <span className={`text-sm font-semibold ${current ? 'text-brand-700' : done ? 'text-slate-800' : 'text-slate-400'}`}>
              {label}
              {current && <span className="block text-xs font-medium text-slate-500">You are here</span>}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function Stat({ icon: Icon, label, value }) {
  return (
    <div className="flex items-center gap-2.5 rounded-2xl bg-slate-50/70 px-3.5 py-2.5">
      <Icon className="h-4 w-4 shrink-0 text-brand-500" aria-hidden="true" />
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
        <p className="truncate text-sm font-bold text-slate-800">{value}</p>
      </div>
    </div>
  )
}

/** The courses this student has bought. */
export function MyCoursesPage() {
  const query = useMyStudent()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [paying, setPaying] = useState(false)

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  // A bought course opens here once Finance and the Operation Coordinator have both
  // approved a payment; until then it is shown as waiting.
  const enrolled = page.my_courses.filter((course) => course.approval_status === 'approved')
  const waiting = page.my_courses.filter((course) => course.approval_status !== 'approved')
  const payModal = paying && <PaymentModal page={page} onClose={() => setPaying(false)} />
  const index = (code) => Math.max(0, page.courses.findIndex((course) => course.code === code))

  if (!enrolled.length) {
    if (waiting.length) {
      const course = waiting[0]
      const due = course.approval_status === 'payment_due'
      return (
        <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <div className="flex flex-wrap items-start gap-4">
            <CourseIcon index={index(course.course_code)} size="h-14 w-14" />
            <div className="min-w-0 flex-1">
              <CourseStatusBadge status={course.approval_status} />
              <h2 className="font-display mt-2 text-xl font-extrabold text-slate-900">
                {course.program_name ?? course.title}
              </h2>
              <p className="mt-1 max-w-xl text-sm text-slate-500">
                {due
                  ? 'Complete your payment and upload the screenshot to send it for approval.'
                  : 'Your payment is with the Finance team and the Operation Coordinator. Your course opens here once both approve it.'}
              </p>
            </div>
          </div>
          <div className="mt-8 rounded-3xl bg-slate-50/50 p-5 sm:p-6">
            <Journey status={course.approval_status} />
          </div>
          <div className="mt-6 flex flex-wrap gap-3">
            {due && page.next_payment && (
              <Button className="h-11 px-6" onClick={() => setPaying(true)}>
                Pay {formatExactCurrency(page.next_payment.total)}
              </Button>
            )}
            <Link to="/my/student/orders" className={OUTLINE_LINK}>
              View orders
            </Link>
          </div>
          {payModal}
        </section>
      )
    }
    return (
      <EmptyState
        icon={BookOpen}
        title="You haven’t bought a course yet"
        actions={
          <Button className="h-11 px-6" onClick={() => navigate('/my/student/discover')}>
            Discover courses
          </Button>
        }
      >
        Browse the courses on offer and pay in full, in 2 shots or on EMI.
      </EmptyState>
    )
  }

  const needle = search.trim().toLowerCase()
  const courses = enrolled.filter(
    (course) => !needle || [course.title, course.program_name].some((text) => text?.toLowerCase().includes(needle)),
  )

  return (
    <div>
      {enrolled.length > 2 && <SearchBox value={search} onChange={setSearch} />}
      <div className="space-y-5">
        {courses.map((course) => {
          const look = courseLook(index(course.course_code))
          return (
            <article
              key={course.course_code ?? course.title}
              className="flex flex-col overflow-hidden rounded-[28px] border border-slate-200 bg-white shadow-sm md:flex-row"
            >
              <div
                className={`flex items-center justify-between gap-4 bg-linear-to-br p-6 md:w-60 md:flex-col md:justify-center ${look.wash}`}
              >
                <CourseIcon index={index(course.course_code)} size="h-14 w-14" />
                <div className="rounded-full bg-white/70 p-1.5">
                  <ProgressRing value={course.progress} label="Course progress" />
                </div>
              </div>
              <div className="flex flex-1 flex-col p-6">
                <div className="flex flex-wrap items-center gap-2">
                  <CourseStatusBadge status={course.approval_status} />
                  {course.batch_name && <span className="text-xs font-semibold text-slate-400">{course.batch_name}</span>}
                </div>
                <h2 className="font-display mt-2 text-xl font-extrabold text-slate-900">
                  {course.program_name ?? course.title}
                </h2>
                <p className="mt-0.5 text-sm text-slate-500">with {course.teacher_name ?? 'HRNAVINOS'}</p>

                <div className="mt-5 grid gap-2.5 sm:grid-cols-3">
                  <Stat
                    icon={CalendarCheck}
                    label="Classes"
                    value={course.classes_total > 0 ? `${course.classes_held} of ${course.classes_total}` : 'Starting soon'}
                  />
                  <Stat icon={Wallet} label="Plan" value={PLAN_LABELS[course.payment_plan] ?? '—'} />
                  <Stat icon={ShieldCheck} label="Fee verified" value={`${Number(Number(course.paid_percent).toFixed(2))}%`} />
                </div>

                <div className="mt-auto flex flex-wrap gap-3 pt-6">
                  {page.next_payment && (
                    <Button className="h-11 px-6" onClick={() => setPaying(true)}>
                      Pay {formatExactCurrency(page.next_payment.total)}
                    </Button>
                  )}
                  <Link to="/my/student/orders" className={OUTLINE_LINK}>
                    View orders
                  </Link>
                </div>
              </div>
            </article>
          )
        })}
      </div>
      {!courses.length && <p className="py-12 text-center text-sm text-slate-500">No courses match your search.</p>}
      {payModal}
    </div>
  )
}
