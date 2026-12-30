// The one look every summary card in the ERP wears.
//
// A card is white, with the figure in near-black and its tone carried by the
// tinted icon plate - so a row of them reads as figures first and colours
// second. A card that is switched on takes an outline and a wash of its own
// tone and its plate fills solid, so the active choice is unmistakable against
// its white neighbours. StatCard, the Statistics tiles and their foot strips,
// and the Dashboard's KPIs all read this table, so a tone means the same
// colour on every page it appears on.
//
// `surface` is the resting card and `hover` is added only when the card is a
// button - a passive figure shouldn't respond to the pointer. `plate` is the
// icon chip at rest and `solid` the same chip on an active card. `accent` is
// the tone as text, dark enough to read on white and on the active wash.
//
// Full class strings, never assembled from the tone name: Tailwind only
// generates the classes it can find written out in the source.
export const STAT_TONES = {
  brand: {
    active: 'border-brand-600 bg-brand-50 ring-1 ring-inset ring-brand-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-brand-300 hover:bg-brand-50/40',
    plate: 'bg-brand-50 text-brand-600',
    solid: 'bg-brand-600 text-white',
    accent: 'text-brand-700',
  },
  blue: {
    active: 'border-blue-600 bg-blue-50 ring-1 ring-inset ring-blue-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-blue-300 hover:bg-blue-50/40',
    plate: 'bg-blue-50 text-blue-600',
    solid: 'bg-blue-600 text-white',
    accent: 'text-blue-700',
  },
  emerald: {
    active: 'border-emerald-600 bg-emerald-50 ring-1 ring-inset ring-emerald-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-emerald-300 hover:bg-emerald-50/40',
    plate: 'bg-emerald-50 text-emerald-600',
    solid: 'bg-emerald-600 text-white',
    accent: 'text-emerald-700',
  },
  amber: {
    active: 'border-amber-700 bg-amber-50 ring-1 ring-inset ring-amber-700',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-amber-300 hover:bg-amber-50/40',
    plate: 'bg-amber-50 text-amber-700',
    solid: 'bg-amber-700 text-white',
    accent: 'text-amber-800',
  },
  orange: {
    active: 'border-orange-700 bg-orange-50 ring-1 ring-inset ring-orange-700',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-orange-300 hover:bg-orange-50/40',
    plate: 'bg-orange-50 text-orange-700',
    solid: 'bg-orange-700 text-white',
    accent: 'text-orange-800',
  },
  violet: {
    active: 'border-violet-600 bg-violet-50 ring-1 ring-inset ring-violet-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-violet-300 hover:bg-violet-50/40',
    plate: 'bg-violet-50 text-violet-600',
    solid: 'bg-violet-600 text-white',
    accent: 'text-violet-700',
  },
  rose: {
    active: 'border-rose-600 bg-rose-50 ring-1 ring-inset ring-rose-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-rose-300 hover:bg-rose-50/40',
    plate: 'bg-rose-50 text-rose-600',
    solid: 'bg-rose-600 text-white',
    accent: 'text-rose-700',
  },
  cyan: {
    active: 'border-cyan-700 bg-cyan-50 ring-1 ring-inset ring-cyan-700',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-cyan-300 hover:bg-cyan-50/40',
    plate: 'bg-cyan-50 text-cyan-700',
    solid: 'bg-cyan-700 text-white',
    accent: 'text-cyan-800',
  },
  red: {
    active: 'border-red-600 bg-red-50 ring-1 ring-inset ring-red-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-red-300 hover:bg-red-50/40',
    plate: 'bg-red-50 text-red-600',
    solid: 'bg-red-600 text-white',
    accent: 'text-red-700',
  },
  slate: {
    active: 'border-slate-600 bg-slate-50 ring-1 ring-inset ring-slate-600',
    surface: 'border-slate-200 bg-white shadow-sm',
    hover: 'hover:border-slate-300 hover:bg-slate-50/40',
    plate: 'bg-slate-100 text-slate-600',
    solid: 'bg-slate-600 text-white',
    accent: 'text-slate-700',
  },
}

export const statTone = (name) => STAT_TONES[name] ?? STAT_TONES.slate
