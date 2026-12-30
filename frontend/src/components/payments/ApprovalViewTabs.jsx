import { CheckCircle2, Clock } from 'lucide-react'

// Which list is open is the whole point of the page, so the two tabs span it
// in big halves, each in its own accent - amber for what still needs a
// decision, green for what has been approved - rather than the small TabStrip.
const VIEW_TAB_STYLES = {
  awaiting: { icon: Clock, active: 'bg-amber-50 text-amber-700' },
  approved: { icon: CheckCircle2, active: 'bg-emerald-50 text-emerald-700' },
}

/** Awaiting / Approved, for the two approval pages: Finance's Income
 * Approvals and the Operation Coordinator's Invoice Approvals. */
export function ApprovalViewTabs({ tabs, value, onChange }) {
  return (
    <div className="mb-3 flex overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
      {tabs.map((tab, index) => {
        const { icon: Icon, active } = VIEW_TAB_STYLES[tab.key]
        const isActive = value === tab.key
        return (
          <button
            key={tab.key}
            type="button"
            onClick={() => onChange(tab.key)}
            aria-pressed={isActive}
            className={`flex flex-1 items-center justify-center gap-2 px-4 py-3 text-sm font-semibold transition-colors sm:text-base ${
              index > 0 ? 'border-l border-slate-200' : ''
            } ${isActive ? active : 'text-slate-500 hover:bg-slate-50'}`}
          >
            <Icon className="h-4.5 w-4.5" strokeWidth={2} aria-hidden="true" />
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}
