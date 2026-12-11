import { Link } from 'react-router-dom'
import { ArrowUpRight, Bookmark } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { STUDENT_SECTIONS } from '@/constants/studentSections'

function greeting(hour) {
  if (hour < 12) return 'Good morning,'
  if (hour < 17) return 'Good afternoon,'
  return 'Good evening,'
}

/**
 * One section as a big colour card. The round bite out of the right edge is a
 * disc painted in the page's own background colour (--student-ground), with
 * the arrow sitting in it, so the card reads as notched without a clip-path.
 */
function SectionCard({ to, label, icon: Icon, blurb, card }) {
  return (
    <Link
      to={to}
      className={`group relative flex min-h-48 flex-col justify-between rounded-[24px] p-4 sm:rounded-[28px] shadow-[0_18px_40px_-24px] transition-transform hover:-translate-y-1 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-200 sm:min-h-60 sm:p-6 ${card.bg} ${card.text} ${card.shadow}`}
    >
      <div className="flex items-start justify-between">
        <span className={`flex h-10 w-10 items-center justify-center rounded-2xl sm:h-12 sm:w-12 ${card.tile}`}>
          <Icon className="h-5 w-5 sm:h-6 sm:w-6" strokeWidth={2.25} aria-hidden="true" />
        </span>
        <span className={`flex h-7 w-7 items-center justify-center rounded-lg ${card.tile}`} aria-hidden="true">
          <Bookmark className="h-3.5 w-3.5" strokeWidth={2.5} />
        </span>
      </div>

      <div className="pr-3 sm:pr-6">
        <p className="font-display text-[19px] font-extrabold leading-tight min-[420px]:text-[22px] sm:text-[28px]">{label}</p>
        <p className={`mt-1.5 text-xs font-medium sm:text-[13px] leading-snug ${card.muted}`}>{blurb}</p>
      </div>

      <span
        aria-hidden="true"
        className="absolute -right-3.5 top-1/2 flex h-10 w-10 sm:-right-4 sm:h-11 sm:w-11 -translate-y-1/2 items-center justify-center rounded-full bg-[var(--student-ground)]"
      >
        <ArrowUpRight
          className={`h-4 w-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 ${card.arrow}`}
          strokeWidth={2.75}
        />
      </span>
    </Link>
  )
}

export function HomePage() {
  const { user } = useAuth()
  const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || 'there'

  return (
    <div>
      <div className="mb-8">
        <p className="text-base font-medium text-slate-500">{greeting(new Date().getHours())}</p>
        <h1 className="font-display mt-0.5 text-3xl font-extrabold text-slate-900 sm:text-4xl">{name}!</h1>
      </div>

      <div className="grid grid-cols-2 gap-x-5 gap-y-5 sm:gap-x-8 sm:gap-y-6 lg:grid-cols-3">
        {STUDENT_SECTIONS.map((section) => (
          <SectionCard key={section.to} {...section} />
        ))}
      </div>
    </div>
  )
}
