import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BookOpenCheck,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Compass,
  Hourglass,
  IndianRupee,
  PlayCircle,
  TrendingUp,
  Video,
  Wallet,
} from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseStatusBadge, ProgressBar, ProgressRing } from '@/components/studentAccount/CourseCardParts'
import { coursePath } from '@/constants/courseVideo'
import { useAuth } from '@/hooks/useAuth'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatExactCurrency } from '@/utils/formatters'

const CARD = 'rounded-[28px] border border-slate-200/80 bg-white p-5 shadow-sm sm:p-6'

function greeting(hour) {
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

// Today as the server writes dates (YYYY-MM-DD), in the student's own time zone.
function todayIso() {
  const now = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

function classDay(iso, today) {
  if (iso === today) return 'Today'
  const date = new Date(`${iso}T00:00:00`)
  return new Intl.DateTimeFormat('en-IN', { weekday: 'short', day: 'numeric', month: 'short' }).format(date)
}

// "14:30" as "2:30 PM".
function classTime(time) {
  if (!time) return null
  const [h, m] = time.split(':').map(Number)
  return new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit' }).format(new Date(2000, 0, 1, h, m))
}

function SectionTitle({ children, link }) {
  return (
    <div className="mb-4 flex items-center justify-between gap-3">
      <h2 className="font-display text-lg font-extrabold text-slate-900">{children}</h2>
      {link && (
        <Link to={link.to} className="text-sm font-bold text-brand-600 hover:text-brand-700">
          {link.label}
        </Link>
      )}
    </div>
  )
}

/** The student's line art for the banner: a cap on a stack of books, a
 * certificate and a few sparkles. Drawn here so it needs no image file. */
function BannerArt() {
  return (
    <svg viewBox="0 0 260 180" className="h-full w-full" aria-hidden="true">
      <circle cx="150" cy="96" r="78" fill="white" fillOpacity="0.12" />
      <circle cx="150" cy="96" r="54" fill="white" fillOpacity="0.1" />
      {/* Books */}
      <rect x="86" y="128" width="128" height="20" rx="6" fill="#fbbf24" />
      <rect x="86" y="128" width="16" height="20" rx="4" fill="#f59e0b" />
      <rect x="96" y="108" width="112" height="20" rx="6" fill="#f472b6" />
      <rect x="192" y="108" width="16" height="20" rx="4" fill="#ec4899" />
      <rect x="90" y="88" width="120" height="20" rx="6" fill="white" />
      <rect x="90" y="88" width="16" height="20" rx="4" fill="#c7d2fe" />
      {/* Cap */}
      <path d="M150 34 L210 58 L150 82 L90 58 Z" fill="#1e293b" />
      <path d="M118 70 V84 C118 92 182 92 182 84 V70 L150 82 Z" fill="#334155" />
      <path d="M204 60 V84" stroke="#fbbf24" strokeWidth="3" strokeLinecap="round" />
      <circle cx="204" cy="88" r="5" fill="#fbbf24" />
      {/* Certificate */}
      <g transform="rotate(-12 48 112)">
        <rect x="22" y="92" width="56" height="40" rx="6" fill="white" />
        <rect x="30" y="101" width="32" height="4" rx="2" fill="#c7d2fe" />
        <rect x="30" y="110" width="40" height="4" rx="2" fill="#e2e8f0" />
        <circle cx="66" cy="124" r="6" fill="#fbbf24" />
      </g>
      {/* Sparkles */}
      <path d="M232 26 l4 10 10 4 -10 4 -4 10 -4 -10 -10 -4 10 -4z" fill="white" />
      <path d="M58 34 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3z" fill="#fde68a" />
      <circle cx="236" cy="128" r="5" fill="#a5f3fc" />
      <circle cx="40" cy="160" r="4" fill="white" fillOpacity="0.7" />
    </svg>
  )
}

function WelcomeBanner({ name, page }) {
  const today = new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(
    new Date(),
  )
  return (
    <section className="relative overflow-hidden rounded-[32px] bg-linear-to-br from-brand-700 via-brand-600 to-indigo-500 px-6 py-7 text-white shadow-[0_24px_48px_-28px] shadow-brand-700 sm:px-9 sm:py-9">
      <span aria-hidden="true" className="absolute -left-16 -top-20 h-56 w-56 rounded-full bg-white/10" />
      <span aria-hidden="true" className="absolute -bottom-24 right-1/3 h-52 w-52 rounded-full bg-indigo-300/20" />
      <div className="relative flex items-center gap-6">
        <div className="min-w-0 flex-1">
          <p className="flex items-center gap-2 text-sm font-medium text-white/80">
            <CalendarDays className="h-4 w-4" aria-hidden="true" />
            {today}
          </p>
          <h1 className="font-display mt-3 text-2xl font-extrabold leading-tight sm:text-4xl">
            {greeting(new Date().getHours())}, {name}!
          </h1>
          <p className="mt-2 max-w-md text-sm text-white/85 sm:text-base">
            Always stay updated in your student portal: your course, your classes and your fees, all in one place.
          </p>
          <div className="mt-5 flex flex-wrap gap-2">
            {page.student_code && (
              <span className="rounded-full bg-white/15 px-3 py-1 text-xs font-semibold ring-1 ring-inset ring-white/25">
                ID {page.student_code}
              </span>
            )}
            {page.batch_name && (
              <span className="rounded-full bg-white/15 px-3 py-1 text-xs font-semibold ring-1 ring-inset ring-white/25">
                {page.batch_name}
              </span>
            )}
          </div>
        </div>
        <div className="hidden h-44 w-64 shrink-0 sm:block">
          <BannerArt />
        </div>
      </div>
    </section>
  )
}

function StatTile({ icon: Icon, tone, label, value, hint }) {
  return (
    <div className="rounded-3xl border border-slate-200/80 bg-white p-4 shadow-sm sm:p-5">
      <span className={`flex h-11 w-11 items-center justify-center rounded-2xl ${tone}`}>
        <Icon className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
      </span>
      <p className="font-display mt-4 text-2xl font-extrabold tabular-nums text-slate-900">{value}</p>
      <p className="mt-0.5 text-sm font-semibold text-slate-700">{label}</p>
      {hint && <p className="mt-0.5 text-xs text-slate-400">{hint}</p>}
    </div>
  )
}

/** Course tracking: the ring, the lessons and classes, and where to go next. */
function CourseTracker({ course, content, onPay, canPay }) {
  if (!course) {
    return (
      <section className={`${CARD} flex flex-col items-center py-10 text-center`}>
        <span className="flex h-16 w-16 items-center justify-center rounded-3xl bg-brand-100 text-brand-600">
          <Compass className="h-8 w-8" strokeWidth={1.75} aria-hidden="true" />
        </span>
        <p className="font-display mt-4 text-lg font-bold text-slate-900">Start your learning journey</p>
        <p className="mt-1 max-w-sm text-sm text-slate-500">
          Pick a course and pay in full, in 2 shots or on EMI. Your progress shows up here.
        </p>
        <Link
          to="/my/student/discover"
          className="mt-5 inline-flex h-11 items-center gap-2 rounded-md bg-brand-600 px-6 text-sm font-semibold text-white hover:bg-brand-700"
        >
          Discover courses
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </section>
    )
  }

  const approved = course.approval_status === 'approved'
  const lessonsTotal = content?.lessons_total ?? 0
  const lessonsDone = content?.lessons_completed ?? 0
  const classesPercent = course.classes_total ? (course.classes_held / course.classes_total) * 100 : 0

  return (
    <section className={CARD}>
      <SectionTitle link={approved ? { to: coursePath(course), label: 'Open course' } : null}>
        Course tracking
      </SectionTitle>
      <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
        <ProgressRing value={approved ? course.progress : 0} size={132} label="Course progress" />
        <div className="min-w-0 flex-1">
          <CourseStatusBadge status={course.approval_status} />
          <h3 className="font-display mt-2 text-xl font-extrabold leading-snug text-slate-900">
            {course.program_name ?? course.title}
          </h3>
          <p className="mt-0.5 text-sm text-slate-500">
            with {course.teacher_name ?? 'HRNAVINOS'}
            {course.batch_name ? ` · ${course.batch_name}` : ''}
          </p>

          {approved ? (
            <div className="mt-5 space-y-4">
              <div>
                <p className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Lessons completed</span>
                  <span className="tabular-nums">
                    {lessonsDone} / {lessonsTotal}
                  </span>
                </p>
                <ProgressBar value={lessonsTotal ? (lessonsDone / lessonsTotal) * 100 : 0} label="Lessons completed" />
              </div>
              <div>
                <p className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Classes held</span>
                  <span className="tabular-nums">
                    {course.classes_held} / {course.classes_total}
                  </span>
                </p>
                <ProgressBar value={classesPercent} label="Classes held" />
              </div>
            </div>
          ) : (
            <p className="mt-4 rounded-2xl bg-amber-50 px-4 py-3 text-sm text-amber-900">
              {course.approval_status === 'payment_due'
                ? 'Complete your payment and upload the screenshot. Your course opens once Finance and the HR Coordinator approve it.'
                : 'Your payment is with Finance and the HR Coordinator. Your course opens here once both approve it.'}
            </p>
          )}
        </div>
      </div>
      <div className="mt-6 flex flex-wrap gap-3">
        {approved ? (
          <Link
            to={coursePath(course)}
            className="inline-flex h-11 items-center gap-2 rounded-md bg-brand-600 px-6 text-sm font-semibold text-white hover:bg-brand-700"
          >
            <PlayCircle className="h-4 w-4" aria-hidden="true" />
            {Number(course.progress) > 0 ? 'Continue learning' : 'Start learning'}
          </Link>
        ) : (
          canPay && (
            <Button className="h-11 px-6" onClick={onPay}>
              Pay now
            </Button>
          )
        )}
      </div>
    </section>
  )
}

function FinanceCard({ icon: Icon, label, value, tone, highlight = false }) {
  return (
    <div
      className={`flex flex-col items-center rounded-3xl px-3 py-5 text-center ${
        highlight ? 'bg-brand-50 ring-2 ring-brand-500' : 'bg-slate-50 ring-1 ring-slate-200/80'
      }`}
    >
      <span className={`flex h-12 w-12 items-center justify-center rounded-2xl ${tone}`}>
        <Icon className="h-6 w-6" strokeWidth={2} aria-hidden="true" />
      </span>
      <p className="font-display mt-3 text-base font-extrabold tabular-nums text-slate-900 sm:text-lg">{value}</p>
      <p className="text-xs font-semibold text-slate-500">{label}</p>
    </div>
  )
}

function Finance({ payments, nextPayment, onPay }) {
  if (!payments) return null
  return (
    <section className={CARD}>
      <SectionTitle link={{ to: '/my/student/orders', label: 'See all' }}>Finance</SectionTitle>
      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <FinanceCard icon={IndianRupee} label="Total payable" value={formatExactCurrency(payments.fee)} tone="bg-indigo-100 text-indigo-600" />
        <FinanceCard
          icon={CheckCircle2}
          label="Total paid"
          value={formatExactCurrency(payments.approved_amount)}
          tone="bg-brand-600 text-white"
          highlight
        />
        <FinanceCard icon={Hourglass} label="Pending" value={formatExactCurrency(payments.pending_amount)} tone="bg-amber-100 text-amber-600" />
      </div>
      {Number(payments.awaiting_amount) > 0 && (
        <p className="mt-4 flex items-center gap-2 text-xs text-slate-500">
          <Clock3 className="h-3.5 w-3.5 text-amber-500" aria-hidden="true" />
          {formatExactCurrency(payments.awaiting_amount)} is waiting for approval.
        </p>
      )}
      {nextPayment && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-amber-50 px-4 py-3">
          <p className="flex items-center gap-2 text-sm text-amber-900">
            <Wallet className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
            <span>
              <span className="font-semibold">{nextPayment.label}</span> is due: {formatExactCurrency(nextPayment.total)}
            </span>
          </p>
          <Button className="h-9 px-4" onClick={onPay}>
            Pay now
          </Button>
        </div>
      )}
    </section>
  )
}

function UpcomingClasses({ classes, approved }) {
  const today = todayIso()
  const upcoming = classes.filter((item) => item.held_on >= today).slice(0, 4)
  return (
    <section className={CARD}>
      <SectionTitle>Upcoming classes</SectionTitle>
      {upcoming.length ? (
        <ul className="space-y-3">
          {upcoming.map((item) => {
            const isToday = item.held_on === today
            return (
              <li
                key={item.id}
                className={`flex items-center gap-3 rounded-2xl p-3 ${isToday ? 'bg-brand-50 ring-1 ring-brand-200' : 'bg-slate-50'}`}
              >
                <span
                  className={`flex h-11 w-11 shrink-0 flex-col items-center justify-center rounded-xl text-[10px] font-bold uppercase leading-none ${
                    isToday ? 'bg-brand-600 text-white' : 'bg-white text-brand-600 ring-1 ring-slate-200'
                  }`}
                >
                  <span className="text-[15px]">{item.sequence}</span>
                  <span className="mt-0.5 opacity-80">class</span>
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-slate-900">{item.title}</p>
                  <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
                    <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
                    {classDay(item.held_on, today)}
                    {item.start_time ? ` · ${classTime(item.start_time)}` : ''}
                  </p>
                </div>
                {isToday && item.meet_url && (
                  <a
                    href={item.meet_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex h-8 items-center gap-1 rounded-full bg-brand-600 px-3 text-xs font-bold text-white hover:bg-brand-700"
                  >
                    <Video className="h-3.5 w-3.5" aria-hidden="true" />
                    Join
                  </a>
                )}
              </li>
            )
          })}
        </ul>
      ) : (
        <div className="flex flex-col items-center rounded-2xl bg-slate-50 px-4 py-8 text-center">
          <CalendarDays className="h-8 w-8 text-slate-300" aria-hidden="true" />
          <p className="mt-2 text-sm font-semibold text-slate-700">No classes coming up</p>
          <p className="mt-0.5 text-xs text-slate-500">
            {approved ? 'New classes show up here once they are scheduled.' : 'Your class schedule shows up once your course opens.'}
          </p>
        </div>
      )}
    </section>
  )
}

/**
 * The Student portal's Home: a welcome banner, then a dashboard of the
 * student's course progress, figures, fees and upcoming classes. Every other
 * section is reached from the menu bar along the bottom.
 */
export function HomePage() {
  const { user } = useAuth()
  const query = useMyStudent()
  const [paying, setPaying] = useState(false)

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const name = user?.first_name || page.name?.split(' ')[0] || 'there'
  const course = page.my_courses[0] ?? null
  const approved = course?.approval_status === 'approved'
  const content = page.course_content
  const classes = page.classes ?? []
  const today = todayIso()
  const heldWithRecording = classes.filter((item) => item.held_on < today && item.has_recording)
  const watched = heldWithRecording.filter((item) => item.watched).length
  const payments = page.payments
  const paidPercent = payments && Number(payments.fee) > 0 ? (Number(payments.approved_amount) / Number(payments.fee)) * 100 : 0

  return (
    <div className="space-y-6">
      <WelcomeBanner name={name} page={page} />

      {course && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatTile
            icon={TrendingUp}
            tone="bg-brand-100 text-brand-600"
            label="Course progress"
            value={`${Math.round(approved ? Number(course.progress) : 0)}%`}
            hint={approved ? 'Keep going!' : 'Opens after approval'}
          />
          <StatTile
            icon={BookOpenCheck}
            tone="bg-emerald-100 text-emerald-600"
            label="Lessons done"
            value={`${content?.lessons_completed ?? 0}/${content?.lessons_total ?? 0}`}
            hint="Recorded lessons"
          />
          <StatTile
            icon={PlayCircle}
            tone="bg-rose-100 text-rose-600"
            label="Recordings watched"
            value={`${watched}/${heldWithRecording.length}`}
            hint="Of classes held"
          />
          <StatTile
            icon={Wallet}
            tone="bg-amber-100 text-amber-600"
            label="Fee paid"
            value={`${Math.round(paidPercent)}%`}
            hint={payments?.plan_label ?? 'Approved payments'}
          />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <CourseTracker course={course} content={content} canPay={Boolean(page.next_payment)} onPay={() => setPaying(true)} />
          <Finance payments={payments} nextPayment={page.next_payment} onPay={() => setPaying(true)} />
        </div>
        <UpcomingClasses classes={classes} approved={approved} />
      </div>

      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
