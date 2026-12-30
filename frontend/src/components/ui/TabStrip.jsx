// The one tab control in the app: labels on a hairline, with the selected one
// underlined in its accent.
//
// Extracted because five places had grown their own - the Lead Dashboard's
// Induction/Foundation switch, HR Coordinator, Analytics, Payments and
// Marketing - and they had drifted to different shapes. A control that means
// "switch which view you are looking at" should not look like three different
// controls depending on which page you are on.
//
// The underline is drawn in the tab's own text colour, so a tab that carries an
// accent (Foundation's violet) only has to name that one class.
//
// tabs: [{ key, label, icon?, active? }] - `active` is the selected tab's text
// colour, for tabs that carry their own accent. Brand otherwise.
//
// `equal` spreads the tabs across the full width in equal shares instead of
// sizing each to its label. For two tabs beside a page title, natural widths
// are right - a strip stretched across the page to hold two words reads as a
// toolbar, not a switch. Past three, and especially where the labels differ
// wildly in length ("Category" against "Induction Call Remarks"), equal shares
// stop the strip looking lopsided and give every tab the same target size.
export function TabStrip({ tabs, value, onChange, equal = false, className = '' }) {
  return (
    // Equal mode is a grid, not a wrapping flex row. Flex shares are computed
    // from flex-basis but items refuse to shrink below their own label, so a
    // basis small enough to keep four on one line lets the longest label push
    // the row past the container. Grid tracks are minmax(0, 1fr): exactly equal
    // by construction, and content cannot blow one out.
    //
    // Two columns until sm, so four tabs become two rows of two on a phone
    // rather than one line that scrolls half the control out of sight.
    <div
      style={equal ? { '--tab-count': tabs.length } : undefined}
      className={`gap-x-1 border-b border-slate-200 ${
        equal
          ? 'grid w-full grid-cols-2 sm:grid-cols-[repeat(var(--tab-count),minmax(0,1fr))]'
          : 'inline-flex max-w-full overflow-x-auto overflow-y-hidden'
      } ${className}`}
    >
      {tabs.map((tab) => {
        const isActive = value === tab.key
        return (
          <button
            key={tab.key}
            type="button"
            onClick={() => onChange(tab.key)}
            aria-pressed={isActive}
            // min-w-0 lets the button shrink to its track; without it the
            // button's own content floor would push past the 1fr the grid
            // gave it, which is the flex problem again one level down.
            className={`relative -mb-px inline-flex h-10 items-center gap-1.5 rounded-t-md border-b-2 px-3 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand-500 ${
              equal ? 'min-w-0 justify-center' : 'shrink-0'
            } ${
              isActive
                ? `border-current ${tab.active ?? 'text-brand-700'}`
                : 'border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800'
            }`}
          >
            {tab.icon && <tab.icon className="h-4 w-4 shrink-0" strokeWidth={2} aria-hidden="true" />}
            {/* Truncation is the last resort at the narrowest widths, and only
                in equal mode - a tab sized to its own label never needs it. */}
            <span className={equal ? 'truncate' : ''}>{tab.label}</span>
          </button>
        )
      })}
    </div>
  )
}
