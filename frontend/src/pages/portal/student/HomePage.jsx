import { useId, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  Award,
  BookOpenCheck,
  Briefcase,
  CalendarClock,
  CalendarDays,
  Check,
  Compass,
  IndianRupee,
  PlayCircle,
  Radio,
  Sparkles,
  TrendingUp,
  Video,
  Wallet,
} from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseStatusBadge, ProgressBar, courseLook } from '@/components/studentAccount/CourseCardParts'
import { coursePath } from '@/constants/courseVideo'
import { STUDENT_SECTIONS } from '@/constants/studentSections'
import { useAuth } from '@/hooks/useAuth'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatCurrency, formatDate } from '@/utils/formatters'

const CARD = 'rounded-[28px] border border-slate-200/80 bg-white p-5 shadow-sm sm:p-6'

// Each block rises into place a beat after the one before it (see
// .student-rise in styles/index.css; nothing moves under reduced motion).
const rise = (step) => ({ className: 'student-rise', style: { animationDelay: `${step * 70}ms` } })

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

const clamp = (value) => Math.max(0, Math.min(100, Number(value) || 0))
const ratio = (done, total) => (total ? (done / total) * 100 : 0)

function SectionTitle({ children, eyebrow, link }) {
  return (
    <div className="mb-5 flex items-end justify-between gap-3">
      <div>
        {eyebrow && <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-brand-600">{eyebrow}</p>}
        <h2 className="font-display text-lg font-extrabold text-slate-900">{children}</h2>
      </div>
      {link && (
        <Link
          to={link.to}
          className="group inline-flex items-center gap-1 text-sm font-bold text-brand-600 hover:text-brand-700"
        >
          {link.label}
          <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </Link>
      )}
    </div>
  )
}

/** The hero's progress ring: light on the dark banner, with a gradient arc. */
function GlowRing({ value, size = 148 }) {
  const id = useId()
  const percent = clamp(value)
  const stroke = 12
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  return (
    <div
      className="relative shrink-0"
      style={{ width: size, height: size }}
      role="progressbar"
      aria-valuenow={Math.round(percent)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label="Course progress"
    >
      <svg width={size} height={size} className="-rotate-90 drop-shadow-[0_0_18px_rgba(103,232,249,0.35)]">
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#67e8f9" />
            <stop offset="55%" stopColor="#a5b4fc" />
            <stop offset="100%" stopColor="#f0abfc" />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" strokeWidth={stroke} stroke="rgba(255,255,255,0.12)" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          stroke={`url(#${id})`}
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - percent / 100)}
          className="transition-[stroke-dashoffset] duration-1000 ease-out"
        />
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-3xl font-extrabold tabular-nums text-white">{Math.round(percent)}%</span>
        <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-white/60">complete</span>
      </span>
    </div>
  )
}

/**
 * The welcome: a dark "aurora" banner, the greeting on the left and a glass
 * panel on the right with the course's progress and the next class.
 */
function Hero({ name, page, course, approved, nextClass, today }) {
  const date = new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(
    new Date(),
  )
  const progress = approved ? Number(course?.progress) : 0
  const isToday = nextClass?.held_on === today

  return (
    <section
      {...rise(0)}
      className="student-rise relative isolate overflow-hidden rounded-[36px] bg-[#0b1033] px-6 py-8 text-white shadow-[0_30px_60px_-30px] shadow-indigo-900 sm:px-10 sm:py-10"
    >
      {/* Aurora: three soft blobs drifting slowly, and a faint dot grid. */}
      <span aria-hidden="true" className="student-drift absolute -left-24 -top-28 -z-10 h-80 w-80 rounded-full bg-brand-600/60 blur-3xl" />
      <span
        aria-hidden="true"
        className="student-drift absolute -bottom-32 left-1/3 -z-10 h-80 w-96 rounded-full bg-fuchsia-500/35 blur-3xl"
        style={{ animationDelay: '-6s' }}
      />
      <span
        aria-hidden="true"
        className="student-drift absolute -right-20 top-0 -z-10 h-72 w-72 rounded-full bg-cyan-400/30 blur-3xl"
        style={{ animationDelay: '-12s' }}
      />
      <span
        aria-hidden="true"
        className="absolute inset-0 -z-10 opacity-[0.18]"
        style={{
          backgroundImage: 'radial-gradient(rgba(255,255,255,0.55) 1px, transparent 1px)',
          backgroundSize: '22px 22px',
          maskImage: 'linear-gradient(110deg, black 10%, transparent 70%)',
          WebkitMaskImage: 'linear-gradient(110deg, black 10%, transparent 70%)',
        }}
      />

      <div className="flex flex-col gap-8 lg:flex-row lg:items-center">
        <div className="min-w-0 flex-1">
          <p className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-white/85 ring-1 ring-inset ring-white/15 backdrop-blur">
            <CalendarDays className="h-3.5 w-3.5" aria-hidden="true" />
            {date}
          </p>
          <h1 className="font-display mt-5 text-3xl font-extrabold leading-[1.1] sm:text-5xl">
            {greeting(new Date().getHours())},{' '}
            <span className="bg-linear-to-r from-cyan-300 via-indigo-200 to-fuchsia-300 bg-clip-text text-transparent">
              {name}
            </span>
          </h1>
          <p className="mt-3 max-w-lg text-sm leading-relaxed text-white/70 sm:text-base">
            {approved
              ? 'Every class you attend and every lesson you finish brings you one step closer to your placement.'
              : course
                ? 'Your seat is almost ready. Once your payment is approved, your classes and lessons open right here.'
                : 'Your learning, your classes and your progress, all in one place.'}
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-2">
            {page.student_code && (
              <span className="rounded-full bg-white/10 px-3 py-1 text-xs font-semibold ring-1 ring-inset ring-white/20">
                ID {page.student_code}
              </span>
            )}
            {page.batch_name && (
              <span className="rounded-full bg-white/10 px-3 py-1 text-xs font-semibold ring-1 ring-inset ring-white/20">
                {page.batch_name}
              </span>
            )}
            {approved && (
              <Link
                to={coursePath(course)}
                className="ml-1 inline-flex h-10 items-center gap-2 rounded-full bg-white px-5 text-sm font-bold text-slate-900 shadow-lg shadow-black/20 transition hover:-translate-y-0.5 hover:bg-cyan-50"
              >
                <PlayCircle className="h-4 w-4 text-brand-600" aria-hidden="true" />
                {progress > 0 ? 'Continue learning' : 'Start learning'}
              </Link>
            )}
          </div>
        </div>

        {course && (
          <div className="w-full shrink-0 rounded-[28px] bg-white/[0.07] p-5 ring-1 ring-inset ring-white/15 backdrop-blur-xl lg:w-[380px]">
            <div className="flex items-center gap-5">
              <GlowRing value={progress} size={128} />
              <div className="min-w-0">
                <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-cyan-200/90">Your course</p>
                <p className="font-display mt-1 line-clamp-3 text-base font-extrabold leading-snug">
                  {course.program_name ?? course.title}
                </p>
                {course.teacher_name && <p className="mt-1 truncate text-xs text-white/60">with {course.teacher_name}</p>}
              </div>
            </div>
            <div className="mt-5 flex items-center gap-3 rounded-2xl bg-black/20 p-3 ring-1 ring-inset ring-white/10">
              <span
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${
                  isToday ? 'bg-emerald-400 text-emerald-950' : 'bg-white/10 text-white'
                }`}
              >
                {isToday ? <Radio className="h-5 w-5" aria-hidden="true" /> : <CalendarClock className="h-5 w-5" aria-hidden="true" />}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-white/50">Next class</p>
                <p className="truncate text-sm font-semibold">
                  {nextClass
                    ? `${classDay(nextClass.held_on, today)}${nextClass.start_time ? ` · ${classTime(nextClass.start_time)}` : ''}`
                    : approved
                      ? 'Nothing scheduled yet'
                      : 'Opens after approval'}
                </p>
              </div>
              {isToday && nextClass.meet_url && (
                <a
                  href={nextClass.meet_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-9 items-center gap-1.5 rounded-full bg-emerald-400 px-4 text-xs font-extrabold text-emerald-950 hover:bg-emerald-300"
                >
                  <Video className="h-3.5 w-3.5" aria-hidden="true" />
                  Join
                </a>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}

const STAT_TONES = {
  brand: { tile: 'bg-brand-600 text-white shadow-brand-600/40', bar: 'from-brand-500 to-cyan-400', glow: 'bg-brand-400/15' },
  emerald: { tile: 'bg-emerald-500 text-white shadow-emerald-500/40', bar: 'from-emerald-500 to-lime-400', glow: 'bg-emerald-400/15' },
  rose: { tile: 'bg-rose-500 text-white shadow-rose-500/40', bar: 'from-rose-500 to-orange-400', glow: 'bg-rose-400/15' },
  amber: { tile: 'bg-amber-500 text-white shadow-amber-500/40', bar: 'from-amber-500 to-yellow-300', glow: 'bg-amber-400/20' },
}

/** One figure: an icon tile, the value, a label and a thin meter under it. */
function StatTile({ icon: Icon, tone, label, value, hint, percent, step }) {
  const look = STAT_TONES[tone]
  return (
    <div
      {...rise(step)}
      className="student-rise group relative overflow-hidden rounded-3xl border border-slate-200/80 bg-white p-5 shadow-sm transition hover:-translate-y-1 hover:shadow-lg"
    >
      <span aria-hidden="true" className={`absolute -right-8 -top-8 h-28 w-28 rounded-full ${look.glow} transition-transform group-hover:scale-125`} />
      <div className="relative flex items-start justify-between">
        <span className={`flex h-11 w-11 items-center justify-center rounded-2xl shadow-lg ${look.tile}`}>
          <Icon className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
        </span>
        {hint && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-500">{hint}</span>}
      </div>
      <p className="font-display relative mt-5 text-3xl font-extrabold tabular-nums text-slate-900">{value}</p>
      <p className="relative mt-0.5 text-sm font-semibold text-slate-600">{label}</p>
      <div className="relative mt-4 h-1.5 overflow-hidden rounded-full bg-slate-100">
        <div className={`h-full rounded-full bg-linear-to-r ${look.bar}`} style={{ width: `${clamp(percent)}%` }} />
      </div>
    </div>
  )
}

/**
 * Where the student is on the way from enrolment to placement, in five steps.
 * The certificate is issued by the institute, so it is never marked done
 * here; it becomes the current step once the classes and lessons are.
 */
function Journey({ course, approved, content }) {
  const classesDone = course.classes_total > 0 && course.classes_held >= course.classes_total
  const lessonsTotal = content?.lessons_total ?? 0
  const lessonsDone = lessonsTotal === 0 || (content?.lessons_completed ?? 0) >= lessonsTotal
  const steps = [
    { icon: Wallet, label: 'Enrolled', hint: approved ? 'Seat confirmed' : 'Awaiting approval', done: approved },
    {
      icon: Radio,
      label: 'Live classes',
      hint: `${course.classes_held} of ${course.classes_total} held`,
      done: approved && classesDone,
    },
    {
      icon: BookOpenCheck,
      label: 'Recorded lessons',
      hint: lessonsTotal ? `${content.lessons_completed} of ${lessonsTotal} done` : 'None assigned yet',
      done: approved && lessonsDone && classesDone,
    },
    { icon: Award, label: 'Certificate', hint: 'Issued on completion', done: false },
    { icon: Briefcase, label: 'Placement', hint: 'Get placed', done: false },
  ]
  const current = steps.findIndex((step) => !step.done)

  return (
    <section {...rise(5)} className={`student-rise ${CARD}`}>
      <SectionTitle eyebrow="Learn · Grow · Get placed">Your journey</SectionTitle>
      <ol className="grid grid-cols-1 gap-3 sm:grid-cols-5 sm:gap-0">
        {steps.map((step, index) => {
          const state = step.done ? 'done' : index === current ? 'current' : 'next'
          const Icon = step.done ? Check : step.icon
          return (
            <li key={step.label} className="relative flex items-center gap-3 sm:flex-col sm:text-center">
              {index < steps.length - 1 && (
                <span
                  aria-hidden="true"
                  className={`absolute left-[50%] top-6 hidden h-1 w-full rounded-full sm:block ${
                    step.done ? 'bg-linear-to-r from-brand-500 to-brand-400' : 'bg-slate-100'
                  }`}
                  style={{ marginLeft: '1.75rem', width: 'calc(100% - 3.5rem)' }}
                />
              )}
              <span
                className={`relative z-10 flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl transition ${
                  state === 'done'
                    ? 'bg-brand-600 text-white shadow-lg shadow-brand-600/30'
                    : state === 'current'
                      ? 'bg-white text-brand-600 ring-2 ring-brand-500 shadow-[0_0_0_6px] shadow-brand-100'
                      : 'bg-slate-50 text-slate-400 ring-1 ring-slate-200'
                }`}
              >
                <Icon className="h-5 w-5" strokeWidth={state === 'done' ? 3 : 2} aria-hidden="true" />
              </span>
              <div className="min-w-0 sm:mt-3">
                <p className={`text-sm font-bold ${state === 'next' ? 'text-slate-400' : 'text-slate-900'}`}>{step.label}</p>
                <p className="text-xs text-slate-500">
                  {state === 'current' ? <span className="font-semibold text-brand-600">You are here · </span> : null}
                  {step.hint}
                </p>
              </div>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

/** The course: a coloured cover with its name, then the lessons and classes. */
function CourseCard({ course, content, onPay, canPay }) {
  if (!course) {
    return (
      <section className={`${CARD} flex flex-col items-center py-12 text-center`}>
        <span className="flex h-16 w-16 items-center justify-center rounded-3xl bg-linear-to-br from-brand-500 to-indigo-500 text-white shadow-lg shadow-brand-500/30">
          <Compass className="h-8 w-8" strokeWidth={1.75} aria-hidden="true" />
        </span>
        <p className="font-display mt-5 text-lg font-bold text-slate-900">Start your learning journey</p>
        <p className="mt-1 max-w-sm text-sm text-slate-500">Once you are enrolled in a course, your progress shows up here.</p>
        <Link
          to="/my/student/courses"
          className="mt-6 inline-flex h-11 items-center gap-2 rounded-full bg-brand-600 px-6 text-sm font-semibold text-white hover:bg-brand-700"
        >
          Explore courses
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </section>
    )
  }

  const look = courseLook(0)
  const CoverIcon = look.icon
  const approved = course.approval_status === 'approved'
  const lessonsTotal = content?.lessons_total ?? 0
  const lessonsDone = content?.lessons_completed ?? 0

  return (
    <section className="overflow-hidden rounded-[28px] border border-slate-200/80 bg-white shadow-sm">
      <div className={`relative overflow-hidden bg-linear-to-br ${look.cover} px-6 pb-6 pt-5 text-white`}>
        <span aria-hidden="true" className="absolute -right-10 -top-16 h-48 w-48 rounded-full bg-white/10" />
        <CoverIcon aria-hidden="true" strokeWidth={1.25} className="absolute -bottom-6 right-4 h-32 w-32 text-white/15" />
        <div className="relative flex items-center justify-between gap-3">
          <span className="rounded-full bg-white/95 p-0.5">
            <CourseStatusBadge status={course.approval_status} />
          </span>
          {approved && (
            <Link
              to={coursePath(course)}
              className="inline-flex items-center gap-1 rounded-full bg-black/20 px-3 py-1.5 text-xs font-bold text-white backdrop-blur hover:bg-black/30"
            >
              Open course
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          )}
        </div>
        <h3 className="font-display relative mt-6 max-w-lg text-2xl font-extrabold leading-tight">
          {course.program_name ?? course.title}
        </h3>
        <p className="relative mt-1 text-sm text-white/80">
          with {course.teacher_name ?? 'HRNAVINOS'}
          {course.batch_name ? ` · ${course.batch_name}` : ''}
        </p>
      </div>

      <div className="p-5 sm:p-6">
        {approved ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-2xl bg-slate-50 p-4">
              <p className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-500">
                <span className="inline-flex items-center gap-1.5">
                  <BookOpenCheck className="h-4 w-4 text-emerald-500" aria-hidden="true" />
                  Lessons completed
                </span>
                <span className="tabular-nums text-slate-700">
                  {lessonsDone} / {lessonsTotal}
                </span>
              </p>
              <ProgressBar value={ratio(lessonsDone, lessonsTotal)} label="Lessons completed" />
            </div>
            <div className="rounded-2xl bg-slate-50 p-4">
              <p className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-500">
                <span className="inline-flex items-center gap-1.5">
                  <Radio className="h-4 w-4 text-brand-500" aria-hidden="true" />
                  Classes held
                </span>
                <span className="tabular-nums text-slate-700">
                  {course.classes_held} / {course.classes_total}
                </span>
              </p>
              <ProgressBar value={ratio(course.classes_held, course.classes_total)} label="Classes held" />
            </div>
          </div>
        ) : (
          <p className="rounded-2xl bg-amber-50 px-4 py-3 text-sm text-amber-900 ring-1 ring-inset ring-amber-200/70">
            {course.approval_status === 'payment_due'
              ? 'Complete your payment and upload the screenshot. Your course opens once Finance and the HR Coordinator approve it.'
              : 'Your payment is with Finance and the HR Coordinator. Your course opens here once both approve it.'}
          </p>
        )}

        <div className="mt-5 flex flex-wrap gap-3">
          {approved ? (
            <Link
              to={coursePath(course)}
              className="inline-flex h-11 items-center gap-2 rounded-full bg-slate-900 px-6 text-sm font-semibold text-white transition hover:-translate-y-0.5 hover:bg-brand-700"
            >
              <PlayCircle className="h-4 w-4" aria-hidden="true" />
              {Number(course.progress) > 0 ? 'Continue learning' : 'Start learning'}
            </Link>
          ) : (
            canPay && (
              <Button className="h-11 rounded-full px-6" onClick={onPay}>
                Pay now
              </Button>
            )
          )}
        </div>
      </div>
    </section>
  )
}

/** The next classes as a timeline: a date block per class, today highlighted. */
function UpcomingClasses({ upcoming, approved, today }) {
  return (
    <section className={CARD}>
      <SectionTitle eyebrow="Live">Upcoming classes</SectionTitle>
      {upcoming.length ? (
        <ol className="relative space-y-3 before:absolute before:bottom-4 before:left-[1.375rem] before:top-4 before:w-px before:bg-slate-200">
          {upcoming.map((item) => {
            const isToday = item.held_on === today
            const date = new Date(`${item.held_on}T00:00:00`)
            return (
              <li key={item.id} className="relative flex items-center gap-3">
                <span
                  className={`relative z-10 flex h-11 w-11 shrink-0 flex-col items-center justify-center rounded-xl leading-none ${
                    isToday
                      ? 'bg-linear-to-br from-brand-600 to-indigo-500 text-white shadow-lg shadow-brand-600/30'
                      : 'bg-white text-slate-700 ring-1 ring-slate-200'
                  }`}
                >
                  <span className="text-[15px] font-extrabold">{date.getDate()}</span>
                  <span className="mt-0.5 text-[9px] font-bold uppercase opacity-80">
                    {new Intl.DateTimeFormat('en-IN', { month: 'short' }).format(date)}
                  </span>
                </span>
                <div
                  className={`flex min-w-0 flex-1 items-center gap-2 rounded-2xl px-3 py-2.5 ${
                    isToday ? 'bg-brand-50 ring-1 ring-brand-200' : 'bg-slate-50'
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-900">
                      <span className="text-slate-400">#{item.sequence}</span> {item.title}
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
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
                </div>
              </li>
            )
          })}
        </ol>
      ) : (
        <div className="flex flex-col items-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 px-4 py-8 text-center">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-brand-500 shadow-sm ring-1 ring-slate-200">
            <CalendarDays className="h-6 w-6" aria-hidden="true" />
          </span>
          <p className="mt-3 text-sm font-semibold text-slate-700">No classes coming up</p>
          <p className="mt-0.5 max-w-56 text-xs text-slate-500">
            {approved ? 'New classes show up here once they are scheduled.' : 'Your class schedule shows up once your course opens.'}
          </p>
        </div>
      )}
    </section>
  )
}

/** How much of the fee is paid, what is being checked and what is still owed. */
function FeesCard({ payments, nextPayment, showPay, onPay }) {
  const fee = Number(payments.fee) || 0
  const paid = Number(payments.approved_amount) || 0
  const awaiting = Number(payments.awaiting_amount) || 0
  const pending = Number(payments.pending_amount) || 0
  const paidPercent = ratio(paid, fee)
  const awaitingPercent = ratio(awaiting, fee)

  return (
    <section className={CARD}>
      <SectionTitle eyebrow="Fees" link={{ to: '/my/student/orders', label: 'Orders' }}>
        Payments
      </SectionTitle>
      <div className="flex items-baseline justify-between gap-2">
        <p className="font-display text-2xl font-extrabold tabular-nums text-slate-900">{formatCurrency(paid)}</p>
        <p className="text-xs font-semibold text-slate-500">of {formatCurrency(fee)}</p>
      </div>
      <div
        className="mt-3 flex h-2.5 overflow-hidden rounded-full bg-slate-100"
        role="progressbar"
        aria-valuenow={Math.round(paidPercent)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Fee paid"
      >
        <div className="h-full bg-linear-to-r from-emerald-500 to-emerald-400" style={{ width: `${clamp(paidPercent)}%` }} />
        <div className="h-full bg-amber-300" style={{ width: `${clamp(awaitingPercent)}%` }} />
      </div>
      <dl className="mt-4 grid grid-cols-3 gap-2 text-center">
        {[
          { label: 'Verified', value: paid, dot: 'bg-emerald-500' },
          { label: 'Checking', value: awaiting, dot: 'bg-amber-400' },
          { label: 'Pending', value: pending, dot: 'bg-rose-500' },
        ].map((item) => (
          <div key={item.label} className="rounded-2xl bg-slate-50 px-2 py-2.5">
            <dt className="flex items-center justify-center gap-1.5 text-[11px] font-semibold text-slate-500">
              <span className={`h-1.5 w-1.5 rounded-full ${item.dot}`} aria-hidden="true" />
              {item.label}
            </dt>
            <dd className="mt-0.5 text-sm font-bold tabular-nums text-slate-800">{formatCurrency(item.value)}</dd>
          </div>
        ))}
      </dl>
      {nextPayment && (
        <div className="mt-4 flex items-center gap-3 rounded-2xl bg-linear-to-r from-brand-50 to-indigo-50 p-3 ring-1 ring-inset ring-brand-100">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-brand-600 shadow-sm">
            <IndianRupee className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-slate-500">
              Next · {nextPayment.label}
              {pending > 0 && payments.balance_due_at ? ` · due ${formatDate(payments.balance_due_at)}` : ''}
            </p>
            <p className="text-sm font-bold tabular-nums text-slate-900">{formatCurrency(nextPayment.total)}</p>
          </div>
          {showPay && (
            <Button className="h-9 rounded-full px-4 text-xs" onClick={onPay}>
              Pay
            </Button>
          )}
        </div>
      )}
    </section>
  )
}

const QUICK_TONES = [
  'from-brand-500 to-indigo-500',
  'from-emerald-500 to-teal-500',
  'from-amber-500 to-orange-500',
  'from-fuchsia-500 to-rose-500',
]

/** Shortcuts to the portal's four sections. */
function QuickLinks() {
  return (
    <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {STUDENT_SECTIONS.map(({ to, label, icon: Icon, subtitle }, index) => (
        <Link
          key={to}
          to={to}
          className="group relative overflow-hidden rounded-3xl border border-slate-200/80 bg-white p-4 shadow-sm transition hover:-translate-y-1 hover:border-brand-200 hover:shadow-lg sm:p-5"
        >
          <span
            className={`flex h-10 w-10 items-center justify-center rounded-2xl bg-linear-to-br text-white shadow-md ${QUICK_TONES[index % QUICK_TONES.length]}`}
          >
            <Icon className="h-5 w-5" aria-hidden="true" />
          </span>
          <ArrowUpRight
            className="absolute right-4 top-4 h-5 w-5 text-slate-300 transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-brand-600"
            aria-hidden="true"
          />
          <p className="mt-4 text-sm font-bold text-slate-900">{label}</p>
          <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">{subtitle}</p>
        </Link>
      ))}
    </section>
  )
}

/**
 * The Student portal's Home: a welcome banner with the course's progress and
 * the next class, the student's figures, their journey to placement, the
 * course, upcoming classes, fees and shortcuts. Every section is also reached
 * from the menu bar along the bottom.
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
  const upcoming = classes.filter((item) => item.held_on >= today).slice(0, 4)
  const heldWithRecording = classes.filter((item) => item.held_on < today && item.has_recording)
  const watched = heldWithRecording.filter((item) => item.watched).length
  const lessonsTotal = content?.lessons_total ?? 0
  const lessonsDone = content?.lessons_completed ?? 0
  const progress = approved ? Number(course.progress) : 0
  const canPay = Boolean(page.next_payment)
  const openPayment = () => setPaying(true)

  return (
    <div className="space-y-6">
      <Hero name={name} page={page} course={course} approved={approved} nextClass={upcoming[0]} today={today} />

      {course && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatTile
            step={1}
            icon={TrendingUp}
            tone="brand"
            label="Course progress"
            value={`${Math.round(progress)}%`}
            hint={approved ? (progress >= 100 ? 'All done' : 'Keep going') : 'After approval'}
            percent={progress}
          />
          <StatTile
            step={2}
            icon={BookOpenCheck}
            tone="emerald"
            label="Lessons done"
            value={`${lessonsDone}/${lessonsTotal}`}
            hint="Recorded"
            percent={ratio(lessonsDone, lessonsTotal)}
          />
          <StatTile
            step={3}
            icon={PlayCircle}
            tone="rose"
            label="Recordings watched"
            value={`${watched}/${heldWithRecording.length}`}
            hint="Of classes held"
            percent={ratio(watched, heldWithRecording.length)}
          />
          <StatTile
            step={4}
            icon={Sparkles}
            tone="amber"
            label="Fee paid"
            value={`${Math.round(clamp(course.paid_percent))}%`}
            hint="Verified"
            percent={course.paid_percent}
          />
        </div>
      )}

      {course && <Journey course={course} approved={approved} content={content} />}

      <div {...rise(6)} className="student-rise grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <CourseCard course={course} content={content} canPay={canPay} onPay={openPayment} />
        </div>
        <div className="space-y-6">
          <UpcomingClasses upcoming={upcoming} approved={approved} today={today} />
          {page.payments && Number(page.payments.fee) > 0 && (
            <FeesCard
              payments={page.payments}
              nextPayment={page.next_payment}
              // Before approval the course card carries the Pay button.
              showPay={approved && canPay}
              onPay={openPayment}
            />
          )}
        </div>
      </div>

      <div {...rise(7)} className="student-rise">
        <QuickLinks />
      </div>

      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
