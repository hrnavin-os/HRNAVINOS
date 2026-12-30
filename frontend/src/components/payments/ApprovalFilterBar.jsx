import { useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { DateFilter } from '@/components/ui/DateFilter'
import { FilterDropdown } from '@/components/ui/FilterDropdown'
import { Input } from '@/components/ui/Input'
import { FOUNDATION_GROUP_OPTIONS } from '@/constants/foundationGroups'
import { useAuth } from '@/hooks/useAuth'
import { foundationFormConfigService } from '@/services/foundationFormConfigService'
import { leadService } from '@/services/leadService'
import { asOptions } from '@/utils/options'

/**
 * The search and filter row of the two approval pages. Search, date, section,
 * batch and group are the same question on both; `extra` is what only one of
 * them asks: [{ key, label, options, menuWidth? }].
 *
 * `filters` is one object the page owns, so clearing it is one assignment and
 * a page can't forget to reset a filter it added later.
 */
export function ApprovalFilterBar({ filters, onChange, searchPlaceholder, dateLabel, extra = [] }) {
  const { user } = useAuth()
  const sectionQuery = useQuery({ queryKey: ['foundation-form-config'], queryFn: foundationFormConfigService.get })
  const batchQuery = useQuery({ queryKey: ['batch-options', 'foundation'], queryFn: leadService.getBatchOptions })
  const set = (key) => (value) => onChange({ ...filters, [key]: value })

  const dropdowns = [
    // A role kept to one section already has its answer to this one.
    !user?.scoped_section && {
      key: 'section',
      label: 'Section',
      options: (sectionQuery.data?.sections ?? []).map((item) => ({ value: item.code, label: item.label })),
    },
    { key: 'batch', label: 'Batch', options: asOptions(batchQuery.data) },
    { key: 'foundation_group', label: 'Group', options: FOUNDATION_GROUP_OPTIONS },
    ...extra,
  ].filter(Boolean)
  const isFiltered = Object.values(filters).some(Boolean)

  return (
    <div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 bg-white p-2 shadow-sm">
      <div className="relative min-w-60 flex-[2]">
        {/* z-10: Input wraps its field in a positioned span, which would
            otherwise paint over this icon. */}
        <Search
          className="pointer-events-none absolute left-3 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-slate-400"
          aria-hidden="true"
        />
        <Input
          type="search"
          className="pl-9"
          placeholder={searchPlaceholder}
          aria-label="Search payments"
          value={filters.search ?? ''}
          onChange={(event) => set('search')(event.target.value)}
        />
      </div>
      <div className="min-w-40 flex-1">
        <DateFilter grow label={dateLabel} value={filters.date ?? null} onChange={set('date')} />
      </div>
      {dropdowns.map(({ key, label, options, menuWidth }) => (
        <div key={key} className="min-w-32 flex-1">
          <FilterDropdown
            grow
            label={label}
            value={filters[key] ?? ''}
            options={options}
            onChange={set(key)}
            menuWidth={menuWidth}
          />
        </div>
      ))}
      <button
        type="button"
        onClick={() => onChange({})}
        disabled={!isFiltered}
        className="h-9 shrink-0 rounded-md px-3 text-sm font-medium text-brand-700 transition-colors hover:bg-brand-50 disabled:cursor-default disabled:text-slate-400 disabled:hover:bg-transparent"
      >
        Clear all
      </button>
    </div>
  )
}
