import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, Info, SearchX, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { BuyModal } from '@/components/studentAccount/BuyModal'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseIcon, CourseStatusBadge, EmptyState, SearchBox } from '@/components/studentAccount/CourseCardParts'
import { useAuth } from '@/hooks/useAuth'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

// The course picked out as Most popular: the full program, Recruitment +
// Generalist + Internship. Matched by its pricing category's code, which
// stays put when the admins rename or reprice it.
const FEATURED_COURSE = 'generalist_internship'

const normalized = (text) => text.replace(/\bHR\s+/gi, '').replace(/\s+/g, ' ').trim().toLowerCase()

/** One card per program. A pricing category teaching two programs, such as
 * "HR Recruitment + Internship (OR) HR Recruitment + HR Generalist", is two
 * courses to the student, so it becomes two cards at the same prices. Each
 * takes its own half of the category's title when the title names it. */
function courseCards(courses) {
  return courses.flatMap((course, index) => {
    if (course.programs.length <= 1) return [{ ...course, key: course.code, index }]
    const parts = course.title.split(/\s*\(OR\)\s*/i)
    return course.programs.map((program) => ({
      ...course,
      key: `${course.code}:${program.value}`,
      index,
      title: parts.find((part) => normalized(part) === normalized(program.name)) ?? program.name,
      programs: [program],
      shared: true,
    }))
  })
}

/** The student's bought course, on the card for its program. */
function ownedCourse(card, myCourses) {
  return myCourses.find(
    (mine) =>
      mine.course_code === card.code && (!card.shared || mine.program_name === card.programs[0].name),
  )
}

function matches(course, search) {
  const needle = search.trim().toLowerCase()
  if (!needle) return true
  return [course.title, ...course.programs.map((p) => p.name)].some((text) => text.toLowerCase().includes(needle))
}

/** The ways a course can be paid for, as the card's switch shows them. */
function payOptions(course) {
  const options = []
  if (course.full) {
    options.push({
      key: 'full',
      chip: 'Full',
      price: formatExactCurrency(course.full.total),
      unit: 'one time',
      note: 'Pay once and you are done',
      afterPlacement: course.full.after_placement,
    })
  }
  if (course.two_shot) {
    const parts = course.two_shot.installments
    options.push({
      key: 'two_shot',
      chip: '2 Shot',
      price: formatExactCurrency(parts[0]),
      unit: `× ${parts.length}`,
      note: `Half now, half a month later · ${formatExactCurrency(course.two_shot.total)} in all`,
      afterPlacement: course.two_shot.after_placement,
    })
  }
  if (course.emi) {
    const parts = course.emi.installments
    options.push({
      key: 'emi',
      chip: 'EMI',
      price: formatExactCurrency(parts[0]),
      unit: '/ week',
      note: `${parts.length} weekly payments · ${formatExactCurrency(course.emi.total)} in all`,
      afterPlacement: course.emi.after_placement,
    })
  }
  return options
}

function PlanCard({ course, index, featured, mine, page, onBuy, onPay }) {
  const navigate = useNavigate()
  const options = payOptions(course)
  const [choice, setChoice] = useState(options[0]?.key)
  const selected = options.find((option) => option.key === choice) ?? options[0]
  const afterPlacement = selected?.afterPlacement ?? course.after_placement_fee

  return (
    <article
      className={`relative flex flex-col rounded-[28px] p-6 sm:p-7 xl:p-6 ${
        featured
          ? 'bg-slate-900 text-white shadow-[0_30px_60px_-30px_rgba(37,99,235,.45)] ring-2 ring-brand-500 xl:-mt-4 xl:mb-4'
          : 'border border-slate-200 bg-white shadow-sm'
      }`}
    >
      {featured && (
        <span className="absolute -top-3.5 left-1/2 inline-flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-brand-500 px-3.5 py-1 text-xs font-bold text-white shadow-md">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          Most popular
        </span>
      )}

      <div className="flex items-center justify-between gap-3">
        <CourseIcon index={index} />
        {mine && <CourseStatusBadge status={mine.approval_status} />}
      </div>
      <h2 className={`font-display mt-5 text-xl font-extrabold leading-snug ${featured ? 'text-white' : 'text-slate-900'}`}>
        {course.title}
      </h2>
      <p className={`mt-1 text-xs font-medium ${featured ? 'text-slate-400' : 'text-slate-500'}`}>A course by HRNAVINOS</p>

      {selected && (
        <>
          <div className="mt-6 flex flex-wrap items-end gap-x-1.5">
            <span className={`font-display text-4xl font-extrabold tabular-nums xl:text-3xl ${featured ? 'text-white' : 'text-slate-900'}`}>
              {selected.price}
            </span>
            <span className={`mb-1.5 text-sm font-semibold ${featured ? 'text-slate-400' : 'text-slate-500'}`}>
              {selected.unit}
            </span>
          </div>
          <p className={`mt-1 min-h-10 text-xs ${featured ? 'text-slate-400' : 'text-slate-500'}`}>{selected.note}</p>

          {options.length > 1 && (
            <div
              className={`mt-4 grid gap-1 rounded-full p-1 ${featured ? 'bg-white/10' : 'bg-slate-100'}`}
              style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}
              role="radiogroup"
              aria-label="How to pay"
            >
              {options.map((option) => {
                const active = option.key === selected.key
                return (
                  <button
                    key={option.key}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    onClick={() => setChoice(option.key)}
                    className={`h-8 rounded-full text-xs font-bold transition-colors ${
                      active
                        ? 'bg-brand-500 text-white shadow-sm'
                        : featured
                          ? 'text-slate-300 hover:text-white'
                          : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {option.chip}
                  </button>
                )
              })}
            </div>
          )}
        </>
      )}

      <div className={`my-6 h-px ${featured ? 'bg-white/10' : 'bg-slate-200'}`} />

      <p className={`text-xs font-bold uppercase tracking-wider ${featured ? 'text-brand-300' : 'text-brand-600'}`}>
        What you get:
      </p>
      <ul className="mt-3 space-y-2.5 text-sm">
        {course.programs.map((program) => (
          <li key={program.value} className="flex gap-2.5">
            <Check className={`mt-0.5 h-4 w-4 shrink-0 ${featured ? 'text-brand-300' : 'text-brand-500'}`} strokeWidth={3} />
            <span className={featured ? 'text-slate-200' : 'text-slate-700'}>{program.name}</span>
          </li>
        ))}
        <li className="flex gap-2.5">
          <Check className={`mt-0.5 h-4 w-4 shrink-0 ${featured ? 'text-brand-300' : 'text-brand-500'}`} strokeWidth={3} />
          <span className={featured ? 'text-slate-200' : 'text-slate-700'}>
            After placement fee: <strong className="font-bold">{afterPlacement || 'NIL'}</strong>
          </span>
        </li>
      </ul>

      <div className="mt-auto pt-7">
        {mine ? (
          mine.approval_status === 'approved' ? (
            <Button className="h-12 w-full" onClick={() => navigate('/my/student/courses')}>
              Go to course
            </Button>
          ) : mine.approval_status === 'payment_due' && page.next_payment ? (
            <Button className="h-12 w-full" onClick={onPay}>
              Pay {formatExactCurrency(page.next_payment.total)}
            </Button>
          ) : (
            <Button variant="secondary" className="h-12 w-full" onClick={() => navigate('/my/student/orders')}>
              View order
            </Button>
          )
        ) : (
          <Button
            className="h-12 w-full"
            variant={page.can_buy ? 'primary' : 'secondary'}
            disabled={!page.can_buy}
            onClick={() => onBuy(selected?.key)}
          >
            Buy now
          </Button>
        )}
      </div>
    </article>
  )
}

/** Every course on offer, laid out like pricing plans, to buy Full, in 2
 * Shots or on EMI. */
export function DiscoverPage() {
  const query = useMyStudent()
  const { user } = useAuth()
  const [search, setSearch] = useState('')
  const [buying, setBuying] = useState(null)
  const [paying, setPaying] = useState(false)

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const courses = courseCards(page.courses).filter((course) => matches(course, search))

  return (
    <div>
      <section className="relative mb-10 overflow-hidden rounded-[32px] bg-linear-to-br from-brand-800 via-brand-700 to-brand-500 px-6 py-8 text-white sm:px-10 sm:py-10">
        <div aria-hidden="true" className="absolute -right-16 -top-20 h-64 w-64 rounded-full bg-white/15" />
        <div aria-hidden="true" className="absolute -bottom-24 right-32 h-52 w-52 rounded-full bg-sky-300/20" />
        <div className="relative max-w-xl">
          <p className="text-sm font-semibold text-white/85">Hi {user?.first_name || 'there'},</p>
          <p className="font-display mt-1 text-2xl font-extrabold leading-tight sm:text-3xl">
            Your HR career starts with the right course.
          </p>
          <SearchBox value={search} onChange={setSearch} className="mt-6" />
        </div>
      </section>

      {!page.can_buy && (
        <p className="mb-8 flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          You have bought a course. You can buy another once it is complete.
        </p>
      )}

      {courses.length ? (
        <div className="grid items-start gap-6 pt-2 md:grid-cols-2 xl:grid-cols-4 xl:gap-5">
          {courses.map((course) => (
            <PlanCard
              key={course.key}
              course={course}
              index={course.index}
              featured={course.code === FEATURED_COURSE}
              mine={ownedCourse(course, page.my_courses)}
              page={page}
              onBuy={(option) => setBuying({ course, option })}
              onPay={() => setPaying(true)}
            />
          ))}
        </div>
      ) : (
        <EmptyState icon={SearchX} title="No courses match your search">
          Try a shorter word, such as &ldquo;Recruitment&rdquo; or &ldquo;Generalist&rdquo;.
        </EmptyState>
      )}

      <p className="mt-8 text-center text-xs text-slate-400">18% GST is added to every payment.</p>

      {buying && (
        <BuyModal
          course={buying.course}
          page={page}
          initialOption={buying.option}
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
