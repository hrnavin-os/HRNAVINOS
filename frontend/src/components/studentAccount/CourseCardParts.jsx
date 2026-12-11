import { BrainCircuit, Briefcase, Search, Users } from 'lucide-react'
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

// One look per course, picked by its position so neighbouring cards differ.
const BANNERS = [
  { from: 'from-slate-900', via: 'via-slate-800', to: 'to-indigo-950', accent: 'text-brand-400', icon: Briefcase },
  { from: 'from-zinc-900', via: 'via-emerald-950', to: 'to-emerald-800', accent: 'text-emerald-300', icon: Users },
  { from: 'from-blue-950', via: 'via-indigo-950', to: 'to-sky-900', accent: 'text-sky-300', icon: BrainCircuit },
]

/** The picture at the top of a course card. There are no course images, so
 * it is drawn: the course's name on a dark band with a line-art backdrop. */
export function CourseBanner({ title, subtitle, index = 0 }) {
  const look = BANNERS[index % BANNERS.length]
  const Icon = look.icon
  return (
    <div
      className={`relative flex h-36 items-center overflow-hidden bg-linear-to-br ${look.from} ${look.via} ${look.to} px-5`}
    >
      {/* A faint grid, for texture. */}
      <div
        aria-hidden="true"
        className="absolute inset-0 opacity-20"
        style={{
          backgroundImage:
            'linear-gradient(rgba(255,255,255,.15) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.15) 1px, transparent 1px)',
          backgroundSize: '28px 28px',
        }}
      />
      <div className="relative min-w-0 flex-1 pr-16">
        {subtitle && <p className={`text-xs font-bold uppercase tracking-widest ${look.accent}`}>{subtitle}</p>}
        <p className="mt-1 line-clamp-3 text-xl font-extrabold uppercase leading-tight text-white">{title}</p>
      </div>
      <span className="absolute right-5 top-1/2 flex h-14 w-14 -translate-y-1/2 items-center justify-center rounded-xl border border-white/30 bg-white/10">
        <Icon className={`h-8 w-8 ${look.accent}`} strokeWidth={1.75} aria-hidden="true" />
      </span>
    </div>
  )
}

export function ProgressBar({ value, label }) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0))
  return (
    <div className="flex items-center gap-3">
      <div
        className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label}
      >
        <div className="h-full rounded-full bg-brand-500" style={{ width: `${percent}%` }} />
      </div>
      <span className="w-14 text-right text-sm tabular-nums text-slate-700">{Number(percent.toFixed(2))}%</span>
    </div>
  )
}

export function SearchBox({ value, onChange, placeholder = 'Search by course name' }) {
  return (
    <label className="relative mb-5 block">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="h-10 w-full rounded-lg border border-slate-200 bg-white pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
      />
    </label>
  )
}
