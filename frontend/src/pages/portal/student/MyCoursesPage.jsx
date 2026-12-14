import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, BookOpen, CalendarCheck, Check, CreditCard, GraduationCap, ShieldCheck, Wallet } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import {
  CourseIcon,
  CourseStatusBadge,
  CourseThumbnail,
  EmptyState,
  ProgressBar,
  SearchBox,
} from '@/components/studentAccount/CourseCardParts'
import { coursePath } from '@/constants/courseVideo'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

const OUTLINE_LINK =
  'inline-flex h-11 items-center justify-center rounded-md border border-slate-300 bg-white px-5 text-sm font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700'

// The road from buying a course to the course opening.
const JOURNEY = [
  { key: 'bought', label: 'Course chosen', icon: BookOpen },
  { key: 'pay', label: 'Pay & upload screenshot', icon: CreditCard },
  { key: 'approval', label: 'Finance & HR Coordinator approve', icon: ShieldCheck },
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

/** The courses this student has bought. */
export function MyCoursesPage() {
  const query = useMyStudent()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [paying, setPaying] = useState(false)

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  // A bought course opens here once Finance and the HR Coordinator have both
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
                  : 'Your payment is with the Finance team and the HR Coordinator. Your course opens here once both approve it.'}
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
      {page.next_payment && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-amber-200 bg-amber-50/70 px-5 py-4">
          <div className="flex items-center gap-3">
            <Wallet className="h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
            <p className="text-sm text-amber-900">
              <span className="font-semibold">{page.next_payment.label}</span> is due:{' '}
              {formatExactCurrency(page.next_payment.total)}
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Button className="h-10 px-5" onClick={() => setPaying(true)}>
              Pay now
            </Button>
            <Link to="/my/student/orders" className={`${OUTLINE_LINK} h-10`}>
              View orders
            </Link>
          </div>
        </div>
      )}
      {enrolled.length > 2 && <SearchBox value={search} onChange={setSearch} />}
      <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {courses.map((course) => (
          <Link
            key={course.course_code ?? course.title}
            to={coursePath(course)}
            className="group flex flex-col overflow-hidden rounded-[28px] border border-slate-200 bg-white shadow-sm transition hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-xl hover:shadow-brand-900/5 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-200"
          >
            <CourseThumbnail index={index(course.course_code)} />
            <div className="flex flex-1 flex-col p-5">
              <div className="flex flex-wrap items-center gap-2">
                <CourseStatusBadge status={course.approval_status} />
                {course.batch_name && <span className="text-xs font-semibold text-slate-400">{course.batch_name}</span>}
              </div>
              <h2 className="font-display mt-2 text-lg font-extrabold leading-snug text-slate-900 group-hover:text-brand-700">
                {course.program_name ?? course.title}
              </h2>
              <p className="mt-0.5 text-sm text-slate-500">with {course.teacher_name ?? 'HRNAVINOS'}</p>
              <div className="mt-4">
                <ProgressBar value={course.progress} label="Course progress" />
                <p className="mt-1.5 flex items-center gap-1.5 text-xs text-slate-500">
                  <CalendarCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  {course.classes_total > 0
                    ? `${course.classes_held} of ${course.classes_total} classes held`
                    : 'Classes starting soon'}
                </p>
              </div>
              <span className="mt-auto inline-flex items-center gap-1.5 pt-5 text-sm font-bold text-brand-600 group-hover:text-brand-700">
                {Number(course.progress) > 0 ? 'Continue learning' : 'Start learning'}
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" aria-hidden="true" />
              </span>
            </div>
          </Link>
        ))}
      </div>
      {!courses.length && <p className="py-12 text-center text-sm text-slate-500">No courses match your search.</p>}
      {payModal}
    </div>
  )
}
