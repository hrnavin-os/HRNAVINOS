import { BrainCircuit, Briefcase, Play, Search, Users } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'

// Where a bought course stands (MyCourse.approval_status on the server).
export const COURSE_STATUS = {
  payment_due: { tone: 'red', label: 'Payment due' },
  awaiting_approval: { tone: 'amber', label: 'Waiting for approval' },
  approved: { tone: 'green', label: 'Enrolled' },
}

export const PLAN_LABELS = { single_shot: 'Full Payment', two_shot: '2 Shot (Half & Half)', emi_6_weeks: 'EMI (6 weeks)' }

export function CourseStatusBadge({ status }) {
  const look = COURSE_STATUS[status] ?? COURSE_STATUS.payment_due
  return <Badge tone={look.tone}>{look.label}</Badge>
}

// One look per course, picked by its position in the catalogue so a course
// keeps the same colour on every page of the portal.
// `cover` is the darker wash behind a course's video thumbnail.
export const COURSE_LOOKS = [
  { icon: Briefcase, tile: 'bg-amber-100 text-amber-700', wash: 'from-amber-100 to-slate-50', cover: 'from-amber-500 via-orange-600 to-orange-800' },
  { icon: Users, tile: 'bg-rose-100 text-rose-700', wash: 'from-rose-100 to-slate-50', cover: 'from-rose-500 via-pink-600 to-fuchsia-800' },
  { icon: BrainCircuit, tile: 'bg-teal-100 text-teal-700', wash: 'from-teal-100 to-emerald-50', cover: 'from-teal-500 via-emerald-600 to-cyan-800' },
]

export function courseLook(index = 0) {
  return COURSE_LOOKS[Math.max(0, index) % COURSE_LOOKS.length]
}

/** A course's icon on its own coloured tile. */
export function CourseIcon({ index = 0, size = 'h-12 w-12' }) {
  const look = courseLook(index)
  const Icon = look.icon
  return (
    <span className={`flex shrink-0 items-center justify-center rounded-2xl ${size} ${look.tile}`}>
      <Icon className="h-1/2 w-1/2" strokeWidth={2} aria-hidden="true" />
    </span>
  )
}

/**
 * A course's video thumbnail: its colour, its icon large and faded, its title
 * and a play button. Drawn rather than an image, so every course has one.
 * `large` is the size the course page's player shows it at.
 */
// `image`: the course's own thumbnail (set on Programs > Edit > Course Page),
// shown in place of the drawn cover when there is one.
export function CourseThumbnail({ index = 0, title, caption = 'Course introduction', large = false, image = null }) {
  const look = courseLook(index)
  const Icon = look.icon
  return (
    <div className={`relative aspect-video w-full overflow-hidden bg-linear-to-br ${look.cover}`}>
      {image ? (
        <img src={image} alt="" className="absolute inset-0 h-full w-full object-cover" />
      ) : (
        <>
          <span aria-hidden="true" className="absolute -right-10 -top-16 h-56 w-56 rounded-full bg-white/10" />
          <span aria-hidden="true" className="absolute -bottom-20 -left-12 h-52 w-52 rounded-full bg-black/10" />
          <Icon
            aria-hidden="true"
            strokeWidth={1.25}
            className={`absolute text-white/15 ${large ? '-right-4 bottom-0 h-64 w-64' : '-right-3 -bottom-3 h-36 w-36'}`}
          />
        </>
      )}
      <span className="absolute inset-0 flex items-center justify-center">
        <span
          className={`flex items-center justify-center rounded-full bg-white/95 text-slate-900 shadow-xl ring-8 ring-white/25 transition-transform group-hover:scale-110 ${
            large ? 'h-20 w-20' : 'h-14 w-14'
          }`}
        >
          <Play className={`${large ? 'h-8 w-8' : 'h-6 w-6'} translate-x-0.5 fill-current`} aria-hidden="true" />
        </span>
      </span>
      <div className={`absolute inset-x-0 bottom-0 bg-linear-to-t from-black/60 to-transparent ${large ? 'p-6 pt-16' : 'p-4 pt-10'}`}>
        <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-white/75">{caption}</p>
        {title && (
          <p className={`font-display mt-0.5 line-clamp-2 font-extrabold text-white ${large ? 'text-2xl' : 'text-base'}`}>
            {title}
          </p>
        )}
      </div>
    </div>
  )
}

export function ProgressBar({ value, label }) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0))
  return (
    <div className="flex items-center gap-3">
      <div
        className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-200/70"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
      >
        <div className="h-full rounded-full bg-linear-to-r from-brand-600 to-brand-400" style={{ width: `${percent}%` }} />
      </div>
      <span className="w-14 text-right text-sm font-semibold tabular-nums text-slate-700">
        {Number(percent.toFixed(2))}%
      </span>
    </div>
  )
}

/** Progress as a ring, with the percentage in the middle. */
export function ProgressRing({ value, size = 88, label }) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0))
  const stroke = 9
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  return (
    <div
      className="relative shrink-0"
      style={{ width: size, height: size }}
      role="progressbar"
      aria-valuenow={percent}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" strokeWidth={stroke} className="stroke-slate-200" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - percent / 100)}
          className="stroke-brand-500 transition-[stroke-dashoffset] duration-700"
        />
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-lg font-extrabold tabular-nums text-slate-900">{Math.round(percent)}%</span>
        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">done</span>
      </span>
    </div>
  )
}

export function SearchBox({ value, onChange, placeholder = 'Search by course name', className = 'mb-6' }) {
  return (
    <label className={`relative block ${className}`}>
      <Search className="pointer-events-none absolute left-4 top-1/2 h-4.5 w-4.5 -translate-y-1/2 text-slate-400" />
      <span className="sr-only">{placeholder}</span>
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="h-12 w-full rounded-full border border-slate-200 bg-white pl-11 pr-4 text-sm text-slate-900 shadow-sm placeholder:text-slate-400 focus:border-brand-400 focus:outline-none focus:ring-4 focus:ring-brand-100"
      />
    </label>
  )
}

/** An empty or waiting page: an illustration tile, a line, and actions. */
export function EmptyState({ icon: Icon, title, children, actions }) {
  return (
    <div className="flex flex-col items-center rounded-3xl border border-dashed border-slate-300 bg-white/60 px-6 py-14 text-center">
      <span className="flex h-16 w-16 items-center justify-center rounded-3xl bg-brand-100 text-brand-600">
        <Icon className="h-8 w-8" strokeWidth={1.75} aria-hidden="true" />
      </span>
      <p className="font-display mt-4 text-lg font-bold text-slate-900">{title}</p>
      {children && <div className="mt-1.5 max-w-md text-sm text-slate-500">{children}</div>}
      {actions && <div className="mt-6 flex flex-wrap justify-center gap-3">{actions}</div>}
    </div>
  )
}
