import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseBanner, ProgressBar, SearchBox } from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

const OUTLINE_LINK =
  'inline-flex h-11 flex-1 items-center justify-center rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50'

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
        <p className="mt-1 text-sm text-slate-500">Browse the courses on offer and pay in full or on EMI.</p>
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
            className="flex flex-col overflow-hidden rounded-2xl border border-slate-200"
          >
            <CourseBanner title={course.title} subtitle={course.batch_name} index={index(course.course_code)} />
            <div className="flex flex-1 flex-col p-4">
              <p className="text-xs text-slate-500">A Course by {course.teacher_name ?? 'HRNAVINOS'}</p>
              <h2 className="mt-1 text-lg font-semibold text-slate-900">{course.program_name ?? course.title}</h2>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {course.confirmed ? (
                  <Badge tone="green">Enrolled</Badge>
                ) : (
                  <Badge tone="amber">Payment awaiting approval</Badge>
                )}
                {course.classes_total > 0 && (
                  <span className="text-xs text-slate-500">
                    {course.classes_held} of {course.classes_total} classes
                  </span>
                )}
              </div>
              <div className="mt-4">
                <ProgressBar value={course.progress} label="Course progress" />
              </div>
              <p className="mt-2 text-xs text-slate-500">
                Fee paid and verified: {Number(Number(course.paid_percent).toFixed(2))}%
              </p>
              <div className="mt-auto flex gap-3 pt-5">
                <Link to="/my/student/community" className={OUTLINE_LINK}>
                  View Community
                </Link>
                {page.next_payment ? (
                  <Button className="h-11 flex-1" onClick={() => setPaying(true)}>
                    Pay {formatExactCurrency(page.next_payment.total)}
                  </Button>
                ) : (
                  <Button className="h-11 flex-1" onClick={() => navigate('/my/student/orders')}>
                    View Orders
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
