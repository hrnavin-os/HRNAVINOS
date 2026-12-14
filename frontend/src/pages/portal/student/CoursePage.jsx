import { useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  CalendarCheck,
  CalendarClock,
  Check,
  CirclePlay,
  Clock,
  GraduationCap,
  Lock,
  Radio,
  ShieldCheck,
  UserRound,
  Users,
  Video,
  Wallet,
} from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { CourseThumbnail, PLAN_LABELS, ProgressBar } from '@/components/studentAccount/CourseCardParts'
import { DEMO_COURSE_VIDEO } from '@/constants/courseVideo'
import { MY_STUDENT_QUERY_KEY, useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { myPortalService } from '@/services/myPortalService'
import { formatDate } from '@/utils/formatters'

// Today as the server writes a class's date (YYYY-MM-DD), in local time.
function todayIso() {
  return new Date().toLocaleDateString('en-CA')
}

function whenOf(entry) {
  return [formatDate(entry.held_on), entry.start_time].filter(Boolean).join(' · ')
}

/** The player: the course's introduction, shown as its thumbnail until played. */
function Player({ index, title }) {
  const [playing, setPlaying] = useState(false)
  return (
    <div className="overflow-hidden rounded-[28px] bg-slate-950 shadow-lg ring-1 ring-slate-900/10">
      {playing ? (
        <video
          className="aspect-video w-full bg-black"
          src={DEMO_COURSE_VIDEO}
          controls
          autoPlay
          playsInline
          controlsList="nodownload"
        >
          Your browser can’t play this video.
        </video>
      ) : (
        <button
          type="button"
          onClick={() => setPlaying(true)}
          className="group block w-full text-left focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-300"
          aria-label={`Play the introduction to ${title}`}
        >
          <CourseThumbnail index={index} title={title} large />
        </button>
      )}
    </div>
  )
}

/** One class of the batch, as a lesson in the course content list. */
function Lesson({ entry, today }) {
  const queryClient = useQueryClient()
  const [error, setError] = useState(null)
  const open = useMutation({ mutationFn: () => myPortalService.openRecording(entry.id) })

  const isToday = entry.held_on === today
  const upcoming = entry.held_on > today
  const live = isToday && entry.meet_url

  async function watch() {
    setError(null)
    // Opened before the request, while the click still counts as the user's:
    // a window opened after an await is a popup, and browsers block those.
    const tab = window.open('', '_blank')
    if (tab) tab.opener = null
    try {
      const url = await open.mutateAsync()
      if (tab) tab.location.href = url
      else window.location.assign(url)
      queryClient.invalidateQueries({ queryKey: MY_STUDENT_QUERY_KEY })
    } catch (exc) {
      tab?.close()
      setError(getApiErrorMessage(exc))
    }
  }

  return (
    <li className={`px-4 py-3.5 ${live ? 'bg-brand-50/60' : ''}`}>
      <div className="flex items-start gap-3">
        <span
          className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
            entry.watched
              ? 'bg-green-500 text-white'
              : live
                ? 'bg-brand-600 text-white'
                : upcoming
                  ? 'bg-slate-100 text-slate-400'
                  : 'bg-brand-100 text-brand-700'
          }`}
        >
          {entry.watched ? <Check className="h-4 w-4" strokeWidth={3} aria-hidden="true" /> : entry.sequence}
        </span>
        <div className="min-w-0 flex-1">
          <p className={`text-sm font-semibold ${upcoming ? 'text-slate-500' : 'text-slate-900'}`}>{entry.title}</p>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3 w-3" aria-hidden="true" />
              {whenOf(entry)}
            </span>
            {isToday && <Badge tone="blue">Today</Badge>}
            {entry.watched && <Badge tone="green">Watched</Badge>}
          </p>

          <div className="mt-2 flex flex-wrap gap-2">
            {live && (
              <a
                href={entry.meet_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-8 items-center gap-1.5 rounded-full bg-brand-600 px-3.5 text-xs font-semibold text-white hover:bg-brand-700"
              >
                <Video className="h-3.5 w-3.5" aria-hidden="true" />
                Join live class
              </a>
            )}
            {entry.has_recording ? (
              <button
                type="button"
                onClick={watch}
                disabled={open.isPending}
                className="inline-flex h-8 items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 text-xs font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700 disabled:opacity-50"
              >
                <CirclePlay className="h-3.5 w-3.5" aria-hidden="true" />
                {entry.watched ? 'Watch again' : 'Watch recording'}
              </button>
            ) : upcoming ? (
              <span className="inline-flex items-center gap-1 text-xs text-slate-400">
                <Lock className="h-3 w-3" aria-hidden="true" />
                Opens on {formatDate(entry.held_on)}
              </span>
            ) : (
              !live && <span className="text-xs text-slate-400">Recording coming soon</span>
            )}
          </div>
          {error && (
            <div className="mt-2">
              <ErrorMessage message={error} />
            </div>
          )}
        </div>
      </div>
    </li>
  )
}

function Fact({ icon: Icon, label, value }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white text-brand-600 shadow-sm">
        <Icon className="h-4.5 w-4.5" aria-hidden="true" />
      </span>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
        <p className="truncate text-sm font-bold text-slate-800">{value}</p>
      </div>
    </div>
  )
}

/** The next class: today's with its Meet link, or the next one to come. */
function NextClass({ entry, today }) {
  if (!entry) return null
  const live = entry.held_on === today && entry.meet_url
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-3xl bg-linear-to-r from-brand-600 to-indigo-600 p-5 text-white shadow-[0_16px_36px_-16px] shadow-brand-700/70">
      <div className="flex items-center gap-3.5">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-white/20">
          {live ? <Radio className="h-5 w-5" aria-hidden="true" /> : <CalendarClock className="h-5 w-5" aria-hidden="true" />}
        </span>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-white/75">
            {live ? 'Live today' : 'Next class'}
          </p>
          <p className="font-display text-base font-bold">
            Class {entry.sequence}: {entry.title}
          </p>
          <p className="text-sm text-white/80">{whenOf(entry)}</p>
        </div>
      </div>
      {live && (
        <a
          href={entry.meet_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex h-10 items-center gap-2 rounded-full bg-white px-5 text-sm font-bold text-brand-700 hover:bg-brand-50"
        >
          <Video className="h-4 w-4" aria-hidden="true" />
          Join live class
        </a>
      )}
    </div>
  )
}

/**
 * A bought course, opened: its introduction video, what it is and how far the
 * student has got, and its lessons - the classes of their batch, each with its
 * Meet link on the day and its recording afterwards. Only for a course both
 * Finance and the HR Coordinator have approved; the server holds back the
 * classes and recordings until then too.
 */
export function CoursePage() {
  const { code } = useParams()
  const query = useMyStudent()

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const course = page.my_courses.find(
    (entry) => entry.approval_status === 'approved' && (entry.course_code ?? 'my-course') === code,
  )
  if (!course) return <Navigate to="/my/student/courses" replace />

  const title = course.program_name ?? course.title
  const index = Math.max(0, page.courses.findIndex((entry) => entry.code === course.course_code))
  const today = todayIso()
  const classes = page.classes ?? []
  const next = classes.find((entry) => entry.held_on >= today)
  const watched = classes.filter((entry) => entry.watched).length

  return (
    <div>
      <Link
        to="/my/student/courses"
        className="mb-5 inline-flex items-center gap-1.5 text-sm font-semibold text-slate-500 hover:text-brand-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        My learning
      </Link>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-6">
          <Player index={index} title={title} />

          <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="green">Enrolled</Badge>
              {course.batch_name && <Badge tone="slate">{course.batch_name}</Badge>}
            </div>
            <h1 className="font-display mt-3 text-2xl font-extrabold text-slate-900 sm:text-3xl">{title}</h1>
            {course.program_name && course.title !== course.program_name && (
              <p className="mt-1 text-sm font-medium text-slate-500">{course.title}</p>
            )}
            <p className="mt-3 flex items-center gap-2 text-sm text-slate-600">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-linear-to-br from-brand-500 to-indigo-500 text-white">
                <UserRound className="h-3.5 w-3.5" aria-hidden="true" />
              </span>
              Taught by <span className="font-semibold text-slate-900">{course.teacher_name ?? 'HRNAVINOS'}</span>
            </p>

            <div className="mt-6">
              <p className="mb-2 text-sm font-semibold text-slate-700">Your progress</p>
              <ProgressBar value={course.progress} label="Course progress" />
            </div>

            <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <Fact
                icon={CalendarCheck}
                label="Classes held"
                value={course.classes_total > 0 ? `${course.classes_held} of ${course.classes_total}` : 'Starting soon'}
              />
              <Fact icon={CirclePlay} label="Recordings watched" value={`${watched}`} />
              <Fact icon={Wallet} label="Plan" value={PLAN_LABELS[course.payment_plan] ?? '—'} />
              <Fact icon={ShieldCheck} label="Fee verified" value={`${Number(Number(course.paid_percent).toFixed(2))}%`} />
            </div>
          </section>

          <NextClass entry={next} today={today} />

          <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="font-display text-lg font-bold text-slate-900">How this course works</h2>
            <ul className="mt-4 grid gap-4 sm:grid-cols-3">
              {[
                { icon: Users, head: 'Live classes', body: 'Join your batch on Google Meet at the class time. The link opens here on the day.' },
                { icon: CirclePlay, head: 'Recordings', body: 'Missed a class? Its recording appears in the course content once it is uploaded.' },
                { icon: GraduationCap, head: 'Certificate', body: 'Finish your classes to earn your HRNAVINOS certificate.' },
              ].map(({ icon: Icon, head, body }) => (
                <li key={head} className="rounded-2xl bg-slate-50 p-4">
                  <Icon className="h-5 w-5 text-brand-600" aria-hidden="true" />
                  <p className="mt-2 text-sm font-bold text-slate-900">{head}</p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-500">{body}</p>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start">
          <section className="overflow-hidden rounded-[28px] border border-slate-200 bg-white shadow-sm">
            <div className="border-b border-slate-100 px-5 py-4">
              <h2 className="font-display text-base font-bold text-slate-900">Course content</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                {classes.length
                  ? `${classes.length} classes · ${watched} watched`
                  : 'Your batch’s classes appear here once the timetable is set.'}
              </p>
            </div>
            {classes.length > 0 ? (
              <ol className="divide-y divide-slate-100 lg:max-h-[calc(100vh-14rem)] lg:overflow-y-auto">
                {classes.map((entry) => (
                  <Lesson key={entry.id} entry={entry} today={today} />
                ))}
              </ol>
            ) : (
              <div className="flex flex-col items-center px-6 py-10 text-center">
                <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 text-brand-600">
                  <CalendarClock className="h-6 w-6" aria-hidden="true" />
                </span>
                <p className="mt-3 text-sm font-semibold text-slate-800">Classes coming soon</p>
                <p className="mt-1 text-xs text-slate-500">
                  {course.batch_name
                    ? `${course.batch_name} has no classes scheduled yet.`
                    : 'You will be placed in a batch shortly.'}
                </p>
              </div>
            )}
          </section>
        </aside>
      </div>
    </div>
  )
}
