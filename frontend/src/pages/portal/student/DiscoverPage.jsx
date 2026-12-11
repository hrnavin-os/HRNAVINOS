import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { BuyModal } from '@/components/studentAccount/BuyModal'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseBanner, CourseStatusBadge, SearchBox } from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

function matches(course, search) {
  const needle = search.trim().toLowerCase()
  if (!needle) return true
  return [course.title, ...course.programs.map((p) => p.name)].some((text) => text.toLowerCase().includes(needle))
}

/** Every course on offer, to buy Full, in 2 Shots or on EMI. */
export function DiscoverPage() {
  const query = useMyStudent()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [buying, setBuying] = useState(null)
  const [paying, setPaying] = useState(false)

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const owned = new Map(page.my_courses.map((course) => [course.course_code, course]))
  const courses = page.courses.filter((course) => matches(course, search))

  return (
    <div>
      <SearchBox value={search} onChange={setSearch} />
      {!page.can_buy && (
        <p className="mb-4 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2 text-sm text-brand-800">
          You have bought a course. You can buy another once it is complete.
        </p>
      )}
      {courses.length ? (
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {courses.map((course, index) => {
            const mine = owned.get(course.code)
            return (
              <article key={course.code} className="flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
                <CourseBanner title={course.title} subtitle={course.programs.map((p) => p.name).join(' · ')} index={index} />
                <div className="flex flex-1 flex-col p-4">
                  <p className="text-xs text-slate-500">A Course by HRNAVINOS</p>
                  <h2 className="mt-1 text-lg font-semibold text-slate-900">{course.title}</h2>
                  <dl className="mt-3 space-y-1 text-sm">
                    {course.full && (
                      <div className="flex justify-between">
                        <dt className="text-slate-600">Full Payment</dt>
                        <dd className="font-semibold tabular-nums">{formatExactCurrency(course.full.total)}</dd>
                      </div>
                    )}
                    {course.two_shot && (
                      <div className="flex justify-between">
                        <dt className="text-slate-600">2 Shot (half &amp; half)</dt>
                        <dd className="font-semibold tabular-nums">
                          {formatExactCurrency(course.two_shot.installments[0])} × {course.two_shot.installments.length}
                        </dd>
                      </div>
                    )}
                    {course.emi && (
                      <div className="flex justify-between">
                        <dt className="text-slate-600">EMI ({course.emi.installments.length} weeks)</dt>
                        <dd className="font-semibold tabular-nums">
                          {formatExactCurrency(course.emi.installments[0])}/week
                        </dd>
                      </div>
                    )}
                    <div className="flex justify-between text-xs text-slate-500">
                      <dt>After placement</dt>
                      <dd>{course.after_placement_fee}</dd>
                    </div>
                  </dl>
                  <div className="mt-auto flex items-center gap-3 pt-5">
                    {mine ? (
                      <>
                        <CourseStatusBadge status={mine.approval_status} />
                        {mine.approval_status === 'approved' ? (
                          <Button className="flex-1" onClick={() => navigate('/my/student/courses')}>
                            View Course
                          </Button>
                        ) : mine.approval_status === 'payment_due' && page.next_payment ? (
                          <Button className="flex-1" onClick={() => setPaying(true)}>
                            Pay Now
                          </Button>
                        ) : (
                          <Button variant="secondary" className="flex-1" onClick={() => navigate('/my/student/orders')}>
                            View Order
                          </Button>
                        )}
                      </>
                    ) : (
                      <Button
                        className="h-10 flex-1"
                        variant={page.can_buy ? 'primary' : 'secondary'}
                        disabled={!page.can_buy}
                        onClick={() => setBuying(course)}
                      >
                        Buy Now
                      </Button>
                    )}
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      ) : (
        <p className="py-12 text-center text-sm text-slate-500">No courses match your search.</p>
      )}

      {buying && (
        <BuyModal
          course={buying}
          onClose={() => setBuying(null)}
          onBought={(updated) => {
            setBuying(null)
            if (updated.next_payment) setPaying(true)
          }}
        />
      )}
      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
