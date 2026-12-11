import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import {
  CourseBanner,
  CourseStatusBadge,
  PLAN_LABELS,
  ProgressBar,
  SearchBox,
} from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

const OUTLINE_LINK =
  'inline-flex h-10 flex-1 items-center justify-center rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50'

/** The courses this student has bought. */
export function MyCoursesPage() {
  const query = useMyStudent()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [paying, setPaying] = useState(false)

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  if (!page.my_courses.length) {
    return (
      <div className="flex flex-col items-center py-16 text-center">
        <p className="text-base font-semibold text-slate-900">You haven&rsquo;t bought a course yet</p>
        <p className="mt-1 text-sm text-slate-500">Browse the courses on offer and pay in full, in 2 shots or on EMI.</p>
        <Button className="mt-5" onClick={() => navigate('/my/student/discover')}>
          Discover courses
        </Button>
      </div>
    )
  }

  const needle = search.trim().toLowerCase()
  const courses = page.my_courses.filter(
    (course) => !needle || [course.title, course.program_name].some((text) => text?.toLowerCase().includes(needle)),
  )
  const index = (code) => Math.max(0, page.courses.findIndex((course) => course.code === code))

  return (
    <div>
      <SearchBox value={search} onChange={setSearch} />
      <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
        {courses.map((course) => (
          <article
            key={course.course_code ?? course.title}
            className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
          >
            <CourseBanner title={course.title} subtitle={course.batch_name} index={index(course.course_code)} />
            <div className="flex flex-1 flex-col p-4">
              <p className="text-xs text-slate-500">A Course by {course.teacher_name ?? 'HRNAVINOS'}</p>
              <h2 className="mt-1 text-lg font-semibold text-slate-900">{course.program_name ?? course.title}</h2>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <CourseStatusBadge status={course.approval_status} />
                {course.payment_plan && (
                  <span className="text-xs text-slate-500">{PLAN_LABELS[course.payment_plan]}</span>
                )}
                {course.classes_total > 0 && (
                  <span className="text-xs text-slate-500">
                    {course.classes_held} of {course.classes_total} classes
                  </span>
                )}
              </div>
              {course.approval_status === 'awaiting_approval' && (
                <p className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  Your payment is with the Finance team and the HR Coordinator. Your course opens once both approve it.
                </p>
              )}
              {course.approval_status === 'payment_due' && (
                <p className="mt-3 rounded-md bg-red-50 px-3 py-2 text-xs text-red-700">
                  Complete your payment to send it for approval.
                </p>
              )}
              <div className="mt-4">
                <ProgressBar value={course.progress} label="Course progress" />
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Fee paid and verified: {Number(Number(course.paid_percent).toFixed(2))}%
              </p>
              <div className="mt-auto flex gap-3 pt-5">
                <Link to="/my/student/orders" className={OUTLINE_LINK}>
                  View Orders
                </Link>
                {page.next_payment && (
                  <Button className="h-10 flex-1" onClick={() => setPaying(true)}>
                    Pay {formatExactCurrency(page.next_payment.total)}
                  </Button>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>
      {!courses.length && <p className="py-12 text-center text-sm text-slate-500">No courses match your search.</p>}
      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
