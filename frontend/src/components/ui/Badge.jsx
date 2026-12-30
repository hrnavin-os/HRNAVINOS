// A soft fill with no outline: the 100 step is deep enough to hold its own edge
// against a white row, and the label sits at 800 so it stays well clear of
// 4.5:1 on its own fill in every tone.
const TONES = {
  slate: 'bg-slate-100 text-slate-700',
  green: 'bg-green-100 text-green-800',
  amber: 'bg-amber-100 text-amber-800',
  red: 'bg-red-100 text-red-800',
  blue: 'bg-blue-100 text-blue-800',
  violet: 'bg-violet-100 text-violet-800',
  teal: 'bg-teal-100 text-teal-800',
  pink: 'bg-pink-100 text-pink-800',
  emerald: 'bg-emerald-100 text-emerald-800',
  // The Token Amount stage's - StatCard already had it.
  cyan: 'bg-cyan-100 text-cyan-800',
}

const OUTLINE_TONES = {
  slate: 'text-slate-600 ring-slate-300',
  green: 'text-green-600 ring-green-300',
  amber: 'text-amber-600 ring-amber-300',
  red: 'text-red-600 ring-red-300',
  blue: 'text-blue-600 ring-blue-300',
  violet: 'text-violet-600 ring-violet-300',
  teal: 'text-teal-600 ring-teal-300',
  pink: 'text-pink-600 ring-pink-300',
  emerald: 'text-emerald-600 ring-emerald-300',
  // 700 rather than 600: cyan-600 on white is too light to read.
  cyan: 'text-cyan-700 ring-cyan-300',
}

// whitespace-nowrap because a badge is one atomic label - letting a
// two-word value like "C Section" or "Batch Confirmation" break across
// lines in a narrow column reads as two separate tags.
//
// gap-1 so a badge given a leading icon doesn't run it into the text. Costs
// nothing on the text-only badges that are most of them, since there's no
// second child to put a gap between.
//
// A pill, so it can't be mistaken for the 8px-rounded buttons and dropdowns it
// shares a row with: those can be pressed, this can't. The 11px size keeps it
// visibly subordinate to the value in the cell next to it.
const SHAPE = 'inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium'

export function Badge({ tone = 'slate', outline = false, children }) {
  return (
    <span className={`${SHAPE} ${outline ? `bg-white ring-1 ring-inset ${OUTLINE_TONES[tone]}` : TONES[tone]}`}>
      {children}
    </span>
  )
}
