import { useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft,
  ArrowRight,
  BookOpenCheck,
  CalendarCheck,
  CalendarClock,
  Check,
  CircleCheck,
  CirclePlay,
  Clock,
  GraduationCap,
  Languages,
  ListChecks,
  Lock,
  Radio,
  ShieldCheck,
  Signal,
  UserRound,
  Users,
  Video,
  Wallet,
} from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { TabStrip } from '@/components/ui/TabStrip'
import { PLAN_LABELS, ProgressBar } from '@/components/studentAccount/CourseCardParts'
import { CoursePlayer, LessonResources, RecordedLessons } from '@/components/studentAccount/CourseLessons'
import { DEMO_COURSE_VIDEO, formatTotalDuration, mediaUrl } from '@/constants/courseVideo'
import { MY_STUDENT_QUERY_KEY, useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { myPortalService } from '@/services/myPortalService'
import { formatDate } from '@/utils/formatters'

const LEVEL_LABELS = {
  beginner: 'Beginner',
  intermediate: 'Intermediate',
  advanced: 'Advanced',
  all_levels: 'All levels',
}

// Today as the server writes a class's date (YYYY-MM-DD), in local time.
function todayIso() {
  return new Date().toLocaleDateString('en-CA')
}

function whenOf(entry) {
  return [formatDate(entry.held_on), entry.start_time].filter(Boolean).join(' · ')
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
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-3xl bg-linear-to-r from-brand-600 to-brand-500 p-5 text-white shadow-[0_16px_36px_-16px] shadow-brand-700/70">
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

/** The course's own lines: what you will learn, and what you need first. */
function PointList({ icon: Icon, title, points, columns = false }) {
  if (!points?.length) return null
  return (
    <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="font-display text-lg font-bold text-slate-900">{title}</h2>
      <ul className={`mt-4 grid gap-x-6 gap-y-2.5 ${columns ? 'sm:grid-cols-2' : ''}`}>
        {points.map((point) => (
          <li key={point} className="flex items-start gap-2.5 text-sm text-slate-700">
            <Icon className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" aria-hidden="true" />
            {point}
          </li>
        ))}
      </ul>
    </section>
  )
}

/**
 * A bought course, opened: its player, what it is and how far the student
 * has got, the program's recorded lessons (set on Programs > Edit), and the
 * classes of their batch, each with its Meet link on the day and its
 * recording afterwards. Only for a course both Finance and the HR
 * Coordinator have approved; the server holds back the lessons, classes and
 * recordings until then too.
 */
export function CoursePage() {
  const { code } = useParams()
  const query = useMyStudent()
  const queryClient = useQueryClient()
  // The lesson in the player; null is the course introduction.
  const [currentId, setCurrentId] = useState(null)
  const [playing, setPlaying] = useState(false)
  const [tab, setTab] = useState(null)

  const progress = useMutation({
    mutationFn: ({ lesson, completed }) => myPortalService.setLessonCompleted(lesson.id, completed),
    onSuccess: (data) => queryClient.setQueryData(MY_STUDENT_QUERY_KEY, data),
  })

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

  const content = page.course_content
  const lessons = content?.modules.flatMap((module) => module.lessons) ?? []
  const currentIndex = lessons.findIndex((lesson) => lesson.id === currentId)
  const current = currentIndex >= 0 ? lessons[currentIndex] : null
  const following = current ? lessons[currentIndex + 1] : lessons.find((lesson) => !lesson.completed)
  const totalSeconds = lessons.reduce((sum, lesson) => sum + (lesson.duration_seconds ?? 0), 0)
  // Recorded lessons first when the course has them; the live classes otherwise.
  const shownTab = tab ?? (lessons.length ? 'lessons' : 'live')

  function pick(lesson) {
    setCurrentId(lesson.id)
    setPlaying(Boolean(lesson.video_url))
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  function setCompleted(lesson, completed) {
    progress.mutate({ lesson, completed })
  }

  const facts = [
    {
      icon: CalendarCheck,
      label: 'Classes attended',
      value: course.classes_total > 0 ? `${course.classes_attended} of ${course.classes_held} held` : 'Starting soon',
    },
    lessons.length > 0
      ? { icon: BookOpenCheck, label: 'Lessons done', value: `${content.lessons_completed} of ${content.lessons_total}` }
      : { icon: CirclePlay, label: 'Recordings watched', value: `${watched}` },
    { icon: Wallet, label: 'Plan', value: PLAN_LABELS[course.payment_plan] ?? '—' },
    { icon: ShieldCheck, label: 'Fee verified', value: `${Number(Number(course.paid_percent).toFixed(2))}%` },
  ]

  return (
    <div>
      <Link
        to="/my/student/courses"
        className="mb-5 inline-flex items-center gap-1.5 text-sm font-semibold text-slate-500 hover:text-brand-700"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        My learning
      </Link>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-6">
          <CoursePlayer
            // The course's own introduction once it has one; until then the
            // demo video every course page has played.
            src={current ? current.video_url : (content?.intro_video_url ?? DEMO_COURSE_VIDEO)}
            title={current ? current.title : title}
            caption={current ? `Lesson ${currentIndex + 1}` : 'Course introduction'}
            index={index}
            image={mediaUrl(content?.thumbnail_url)}
            playing={playing}
            onPlay={() => setPlaying(true)}
            // An uploaded lesson watched to the end is done.
            onEnded={() => current && !current.completed && setCompleted(current, true)}
          />

          {current && (
            <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">Lesson {currentIndex + 1}</p>
                  <h2 className="font-display mt-1 text-xl font-bold text-slate-900">{current.title}</h2>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setCompleted(current, !current.completed)}
                    disabled={progress.isPending}
                    className={`inline-flex h-9 items-center gap-1.5 rounded-full px-4 text-sm font-semibold disabled:opacity-50 ${
                      current.completed
                        ? 'bg-green-50 text-green-700 ring-1 ring-green-200 hover:bg-green-100'
                        : 'bg-brand-600 text-white hover:bg-brand-700'
                    }`}
                  >
                    {current.completed ? <CircleCheck className="h-4 w-4" aria-hidden="true" /> : <Check className="h-4 w-4" aria-hidden="true" />}
                    {current.completed ? 'Completed' : 'Mark as complete'}
                  </button>
                  {following && (
                    <button
                      type="button"
                      onClick={() => pick(following)}
                      className="inline-flex h-9 items-center gap-1.5 rounded-full border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700"
                    >
                      Next lesson
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </button>
                  )}
                </div>
              </div>
              {current.description && (
                <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-slate-600">{current.description}</p>
              )}
              <LessonResources resources={current.resources} />
              {progress.error && (
                <div className="mt-3">
                  <ErrorMessage message={getApiErrorMessage(progress.error)} />
                </div>
              )}
            </section>
          )}

          <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="green">Enrolled</Badge>
              {course.batch_name && <Badge tone="slate">{course.batch_name}</Badge>}
            </div>
            <h1 className="font-display mt-3 text-2xl font-extrabold text-slate-900 sm:text-3xl">{title}</h1>
            {content?.subtitle ? (
              <p className="mt-1.5 text-base text-slate-600">{content.subtitle}</p>
            ) : (
              course.program_name &&
              course.title !== course.program_name && <p className="mt-1 text-sm font-medium text-slate-500">{course.title}</p>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-slate-600">
              <span className="flex items-center gap-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-linear-to-br from-brand-600 to-brand-400 text-white">
                  <UserRound className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                Taught by <span className="font-semibold text-slate-900">{course.teacher_name ?? 'HRNAVINOS'}</span>
              </span>
              {content?.level && (
                <span className="inline-flex items-center gap-1.5">
                  <Signal className="h-4 w-4 text-slate-400" aria-hidden="true" />
                  {LEVEL_LABELS[content.level] ?? content.level}
                </span>
              )}
              {content?.language && (
                <span className="inline-flex items-center gap-1.5">
                  <Languages className="h-4 w-4 text-slate-400" aria-hidden="true" />
                  {content.language}
                </span>
              )}
            </div>

            <div className="mt-6 space-y-4">
              {lessons.length > 0 && (
                <div>
                  <p className="mb-2 text-sm font-semibold text-slate-700">Lessons completed</p>
                  <ProgressBar
                    value={content.lessons_total ? (content.lessons_completed / content.lessons_total) * 100 : 0}
                    label="Lessons completed"
                  />
                </div>
              )}
              <div>
                <p className="mb-2 text-sm font-semibold text-slate-700">Course progress</p>
                <ProgressBar value={course.progress} label="Course progress" />
              </div>
            </div>

            <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {facts.map((fact) => (
                <Fact key={fact.label} {...fact} />
              ))}
            </div>
          </section>

          <PointList icon={Check} title="What you’ll learn" points={content?.learning_outcomes} columns />

          <NextClass entry={next} today={today} />

          <PointList icon={ListChecks} title="Requirements" points={content?.requirements} />

          <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="font-display text-lg font-bold text-slate-900">How this course works</h2>
            <ul className="mt-4 grid gap-4 sm:grid-cols-3">
              {[
                lessons.length
                  ? { icon: BookOpenCheck, head: 'Recorded lessons', body: 'Watch the course lessons at your own pace and tick each one off as you finish it.' }
                  : { icon: Users, head: 'Live classes', body: 'Join your batch on Google Meet at the class time. The link opens here on the day.' },
                { icon: CirclePlay, head: 'Recordings', body: 'Missed a live class? Its recording appears under Live classes once it is uploaded.' },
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
            <div className="space-y-3 border-b border-slate-100 px-5 py-4">
              <div>
                <h2 className="font-display text-base font-bold text-slate-900">Course content</h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  {shownTab === 'lessons'
                    ? [`${content.lessons_total} lessons`, `${content.lessons_completed} done`, formatTotalDuration(totalSeconds)]
                        .filter(Boolean)
                        .join(' · ')
                    : classes.length
                      ? `${classes.length} classes · ${watched} watched`
                      : 'Your batch’s classes appear here once the timetable is set.'}
                </p>
              </div>
              {lessons.length > 0 && (
                <TabStrip
                  equal
                  value={shownTab}
                  onChange={setTab}
                  tabs={[
                    { key: 'lessons', label: 'Recorded lessons', icon: BookOpenCheck },
                    { key: 'live', label: 'Live classes', icon: Radio },
                  ]}
                />
              )}
            </div>
            <div className="lg:max-h-[calc(100vh-16rem)] lg:overflow-y-auto">
              {shownTab === 'lessons' ? (
                <>
                  {current && (
                    <button
                      type="button"
                      onClick={() => {
                        setCurrentId(null)
                        setPlaying(false)
                      }}
                      className="flex w-full items-center gap-2 border-b border-slate-100 px-4 py-2.5 text-left text-xs font-semibold text-brand-700 hover:bg-brand-50"
                    >
                      <CirclePlay className="h-4 w-4" aria-hidden="true" />
                      Course introduction
                    </button>
                  )}
                  <RecordedLessons
                    content={content}
                    currentId={currentId}
                    onPick={pick}
                    onToggle={(lesson) => setCompleted(lesson, !lesson.completed)}
                    pendingId={progress.isPending ? progress.variables?.lesson.id : null}
                    error={!current && progress.error ? getApiErrorMessage(progress.error) : null}
                  />
                </>
              ) : classes.length > 0 ? (
                <ol className="divide-y divide-slate-100">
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
            </div>
          </section>
        </aside>
      </div>
    </div>
  )
}
