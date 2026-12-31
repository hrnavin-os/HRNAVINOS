import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { Crown, IndianRupee, Wallet, X } from 'lucide-react'
import { PERMISSIONS } from '@/constants/permissions'
import { FinanceBoard } from '@/pages/statistics/FinanceBoard'
import { inductionEntryService } from '@/services/inductionEntryService'
import { inductionFormConfigService } from '@/services/inductionFormConfigService'
import { foundationFormConfigService } from '@/services/foundationFormConfigService'
import { leadService } from '@/services/leadService'
import { getApiErrorMessage } from '@/services/apiClient'
import { useAuth } from '@/hooks/useAuth'
import { useLeadBoard } from '@/hooks/useLeadBoard'
import { DataTable } from '@/components/ui/DataTable'
import { DateFilter } from '@/components/ui/DateFilter'
import { FilterDropdown } from '@/components/ui/FilterDropdown'
import { TabStrip } from '@/components/ui/TabStrip'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { BreakdownGrid, visualsFor } from '@/components/analytics/BreakdownVisual'
import { Panel, SegmentedToggle } from '@/components/analytics/Panel'
import { MiniStatStrip, StatTile } from '@/components/analytics/StatTile'
import { colorByEntity, percent } from '@/constants/analyticsPalette'
import { BOARDS, BOARD_BY_KEY, shortMoney } from '@/constants/statisticsBoards'
import { REMARK_GROUPS, REMARK_GROUP_BY_VALUE } from '@/constants/inductionCallRemarks'
import { asOptions } from '@/utils/options'
import { FOUNDATION_GROUP_OPTIONS } from '@/constants/foundationGroups'
import { formatCurrency } from '@/utils/formatters'

const MEASURES = [
  { value: 'count', label: 'Count' },
  { value: 'share', label: 'Percentage' },
]

// Rolls the individual remarks up into the six groups the board already
// colours by. Nineteen slices is a list, not a chart - the useful shape is how
// the calls landed across six kinds of outcome, and the individual wordings
// keep their detail in the table beside the ring.
//
// Every figure a row carries is summed, not just the count - the conversion and
// outcome views read the outcome columns, and a group that only knew its
// headcount would show every outcome as nobody.
function groupRemarks(items, keys) {
  const zeros = () => Object.fromEntries(keys.map((key) => [key, 0]))
  const totals = REMARK_GROUPS.map((group) => ({ value: group.label, color: group.color, ...zeros() }))
  const byLabel = Object.fromEntries(totals.map((row) => [row.value, row]))
  const ungrouped = zeros()

  for (const item of items) {
    const group = REMARK_GROUP_BY_VALUE[item.value]
    const into = group ? byLabel[group.label] : ungrouped
    for (const key of keys) into[key] += item[key] ?? 0
  }

  // All six outcomes, including the ones nothing landed in. An outcome with
  // nobody in it is a finding - "no candidate quit" is worth reading - and
  // dropping it made the row look like a kind of outcome that doesn't exist.
  const rows = [...totals]
  // "Not set" and anything typed before the dropdown existed. Named rather
  // than dropped: how much of the data is missing is itself a finding.
  if (ungrouped.count) rows.push({ value: 'No remark yet', color: '#94a3b8', ...ungrouped })
  return rows.sort((a, b) => b.count - a.count)
}

// Every value the form offers, whether anyone has been filed under it or not.
//
// The aggregation can only return values that exist in the data, so an option
// nobody chose is simply absent - and absent reads as "doesn't exist" rather
// than "nobody yet", which are very different findings. A sales person with no
// entries, or a course nobody enrolled on, is exactly the thing this board
// should be able to say out loud.
function withExpectedValues(items, expected, zero) {
  if (!expected.length) return items
  const byValue = new Map(items.map((item) => [item.value, item]))
  const configured = expected.map((value) => byValue.get(value) ?? { ...zero, value })
  // Values the data carries that the dropdown no longer offers: "Not set", and
  // anything recorded before an option was renamed or removed. Dropping them
  // would leave the chart's total disagreeing with the board's count.
  const unlisted = items.filter((item) => !expected.includes(item.value))
  return [...configured, ...unlisted]
}

// Percentage change against the previous period. Undefined when there was
// nothing to compare against: a rise "from zero" is not a percentage, and
// printing one would put an authoritative-looking number on a division that
// never happened.
function change(now, before) {
  if (!before) return undefined
  return Math.round(((now - before) / before) * 100)
}

const sum = (rows, key) => rows.reduce((total, row) => total + (row[key] ?? 0), 0)

/**
 * The Statistics board: the institute's intake, read two ways.
 *
 * Induction is everyone who took the call; Foundation is everyone who came out
 * of it and filled the form. Two populations, the same questions asked of
 * both - so one page with one set of panels, and everything that differs
 * between the halves described in constants/statisticsBoards rather than
 * branched on here.
 */
function PopulationBoard({ boardTabs }) {
  const { user } = useAuth()
  // A Section Admin is pinned to their own section by their role, exactly as
  // on the board - so the filter isn't offered to them rather than offered
  // and then ignored.
  const scopedSection = user?.scoped_section || null

  // Which half is showing lives in the URL, the same ?board= the Lead
  // Dashboard's own Induction/Foundation switch uses - so the switch behaves
  // identically on both pages, and a board is linkable and survives a refresh.
  const [boardKey, setBoardKey] = useLeadBoard()
  const board = BOARD_BY_KEY[boardKey] ?? BOARDS[0]

  // One open tab per board, remembered separately: coming back to Induction
  // should land where you left it rather than resetting to the first tab.
  const [tabs, setTabs] = useState(() =>
    Object.fromEntries(BOARDS.map((item) => [item.key, item.dimensions[0].key])),
  )
  const [dateRange, setDateRange] = useState(null)
  const [section, setSection] = useState('')
  // Which foundation class group. Both halves store it, so it filters either
  // board - and stays set across the switch, like the window and the section.
  const [group, setGroup] = useState('')
  // Which batch, by the name the boards show it under ("Batch-30"). Kept
  // across the switch too.
  const [batch, setBatch] = useState('')
  // Who brought the lead in. Foundation's alone, so it is neither shown nor
  // sent on Induction, where Sales Person is a breakdown of its own.
  const [salesPerson, setSalesPerson] = useState('')
  const [measure, setMeasure] = useState('count')
  // The highlighted value, shared by every view on the canvas. One string
  // rather than a per-panel selection: the whole point of a dashboard is that
  // the panels are looking at the same thing.
  const [selected, setSelected] = useState(null)
  // The summary card clicked, if any: an outcome key (moved, quit, confirmed,
  // lost) or `paid` for the Collected card. It narrows every figure below the
  // cards to the rows that card counts - the charts, the table and the foot
  // strip are all redrawn from the server for just them.
  const [outcome, setOutcome] = useState(null)

  const dimension =
    board.dimensions.find((item) => item.key === tabs[board.key]) ?? board.dimensions[0]

  function openTab(key) {
    setTabs((current) => ({ ...current, [board.key]: key }))
    // A value picked on one dimension means nothing on the next - "Meta-2" is
    // not a category - so the highlight clears with the tab.
    setSelected(null)
  }

  function openBoard(key) {
    setBoardKey(key)
    setSelected(null)
    // The outcomes are the board's own - Quit on Induction is not Quit on
    // Foundation - so the card filter clears with the board.
    setOutcome(null)
  }

  // The summary cards are one switch: exactly one is on at a time, so clicking
  // a card turns off whichever was on before - the largest-value card's
  // highlight included. Clicking the card that is already on goes back to the
  // total card, which is "everybody".
  const toggleOutcome = (key) => {
    setOutcome((current) => (current === key ? null : key))
    setSelected(null)
  }

  const filters = {
    date_from: dateRange?.from || undefined,
    date_to: dateRange?.to || undefined,
    section: section || undefined,
    foundation_group: group || undefined,
    batch: batch || undefined,
    sales_person: (board.key === 'foundation' && salesPerson) || undefined,
  }
  const narrowed = outcome ? { ...filters, outcome } : filters

  // Two readings of the same filters: the whole population, which the summary
  // cards show so they keep their own figures and still work as a switch, and
  // the population the clicked card narrows to, which everything below them is
  // drawn from. With no card clicked the two keys are identical, so React
  // Query fetches once.
  const baseQuery = useQuery({
    queryKey: ['statistics', board.key, dimension.key, filters],
    queryFn: () => board.load(dimension.key, filters),
    // Holds the previous breakdown while the next loads, so switching tabs or
    // moving a filter doesn't collapse the page to a spinner and back.
    placeholderData: (previous) => previous,
  })
  const query = useQuery({
    queryKey: ['statistics', board.key, dimension.key, narrowed],
    queryFn: () => board.load(dimension.key, narrowed),
    placeholderData: (previous) => previous,
  })

  // The admin-editable option lists behind the induction form's dropdowns,
  // keyed by field. Read from the config rather than hardcoded, so adding a
  // category or a salesperson in Admin > Form Collection puts them on this
  // board at zero without a deploy.
  const configQuery = useQuery({
    queryKey: ['induction-form-config'],
    queryFn: inductionFormConfigService.get,
    enabled: board.key === 'induction',
  })
  const inductionOptions = Object.fromEntries(
    (configQuery.data?.fields ?? []).map((field) => [field.key, field.options ?? []]),
  )

  // Every live course, so one nobody has enrolled on still shows at zero.
  const courseQuery = useQuery({
    queryKey: ['lead-course-catalog'],
    queryFn: leadService.getCourseCatalog,
    enabled: board.key === 'foundation',
  })

  // Sections are admin-managed and open-ended, so the filter reads them live
  // rather than from a fixed list - the same source the boards use.
  const sectionQuery = useQuery({
    queryKey: ['foundation-form-config'],
    queryFn: foundationFormConfigService.get,
  })
  const sections = sectionQuery.data?.sections ?? []

  // The batches this half actually has somebody in, newest first.
  const batchQuery = useQuery({
    queryKey: ['batch-options', board.key],
    queryFn: board.key === 'induction' ? inductionEntryService.getBatchOptions : leadService.getBatchOptions,
  })

  const salesPersonQuery = useQuery({
    queryKey: ['lead-sales-person-options'],
    queryFn: leadService.getSalesPersonOptions,
    enabled: board.key === 'foundation',
  })

  const data = query.data
  const items = data?.items ?? []
  const total = data?.total ?? 0

  // A row with every measure at zero, for the values nobody has been filed
  // under. Built from the board's own measures so a new one can't be missed
  // here and show up as an undefined in a chart.
  const zero = {
    count: 0,
    ...Object.fromEntries(board.outcomes.map((outcome) => [outcome.key, 0])),
    ...(board.money ? { [board.money.key]: 0 } : {}),
  }
  const expected = dimension.expected?.({ inductionOptions, courses: courseQuery.data ?? [] }) ?? []
  const toRows = (source) =>
    withExpectedValues(source, expected, zero).map((row) =>
      // Stored values are enum keys on some dimensions ("emi_6_weeks"); the
      // wording belongs to the constants every other surface names them from,
      // so it is mapped here rather than sent down from the API.
      dimension.labelOf ? { ...row, value: dimension.labelOf(row.value) } : row,
    )
  const rows = toRows(items)

  // The whole population, for the summary cards.
  const baseData = baseQuery.data
  const baseRows = toRows(baseData?.items ?? [])
  const baseTotal = baseData?.total ?? 0

  // What the clicked card is called, for the chip that says it is on.
  const outcomeLabel =
    outcome === 'paid'
      ? board.money?.label
      : board.outcomes.find((item) => item.key === outcome)?.label
  // The call-remark chart is a level up from its table: nineteen wordings roll
  // into the six outcomes they belong to.
  const chartRows = dimension.grouped ? groupRemarks(items, Object.keys(zero)) : rows

  // The API returns rows biggest-first, so the head is the largest group. Read
  // rather than re-sorted, so the tile and the table can't disagree. Off the
  // whole population, like every other card: clicking it switches the other
  // cards off, and the value it names must not change as they go.
  const largest = baseData?.items?.[0] ?? null

  // What the period arrows compare. Not always the headline figures: with no
  // window set the board totals everything, and there is no period before all
  // time - so the server measures the last thirty days against the thirty
  // before and says so in the label. Read off the whole population, since the
  // cards they sit on are.
  const now = baseData?.current
  const before = baseData?.comparison

  // The canvas's colour assignment, read back so the ranking and the table can
  // wear it too. The same entity keeps the same colour in every view, which is
  // what lets a reader carry one across to another.
  const colors = colorByEntity(chartRows)

  // On the remarks tab the chart shows outcomes while the table shows the
  // wordings inside them - so a highlight has to travel between the two
  // levels. One string does it in both directions: a picked outcome lights
  // every remark in it, and a picked remark lights its outcome.
  const groupOf = (value) => (dimension.grouped ? REMARK_GROUP_BY_VALUE[value]?.label : undefined)
  const isRowSelected = (row) => !selected || row.value === selected || groupOf(row.value) === selected
  const chartSelection = selected ? groupOf(selected) ?? selected : null
  const pick = (value) => setSelected((current) => (current === value ? null : value))

  // With something picked, the tiles answer for it rather than for everyone -
  // which is the question that was just asked by clicking on it. Over the
  // whole population: a card that shrank to what another card had narrowed to
  // would stop being a way back to everyone.
  const focus = selected ? baseRows.filter((row) => isRowSelected(row)) : baseRows
  const focusCount = sum(focus, 'count')
  // The same highlight counted inside the narrowed population, for the pill.
  const highlightedCount = sum(selected ? rows.filter((row) => isRowSelected(row)) : rows, 'count')
  const largestLabel = largest ? dimension.labelOf?.(largest.value) ?? largest.value : null

  // The one card that is on. An outcome card wins; the largest-value card is
  // on while its value is the highlight; otherwise the total card - which,
  // with a value picked on a chart, is counting that value.
  const activeCard = outcome ?? (largestLabel && selected === largestLabel ? 'largest' : 'total')
  function toggleLargest() {
    const on = activeCard === 'largest'
    setOutcome(null)
    setSelected(on ? null : largestLabel)
  }

  // Which chart types this dimension can honestly be drawn as. Every one of
  // them is drawn, so this is a filter rather than a picker: a trend belongs on
  // the batch tab and nowhere else, so on the other dimensions it isn't here at
  // all rather than being drawn across categories.
  const visuals = visualsFor(dimension, board)

  const columns = [
    {
      key: 'value',
      header: dimension.column,
      render: (row) => (
        <span
          className={`flex items-center gap-2 font-medium ${
            selected && !isRowSelected(row) ? 'text-slate-400' : 'text-slate-900'
          }`}
        >
          <span
            className="h-2 w-2 shrink-0 rounded-full"
            style={{ backgroundColor: colors.get(row.value) ?? '#cbd5e1' }}
            aria-hidden="true"
          />
          {row.value}
          {/* A batch is named by a number, which says nothing to anybody who
              wasn't there - so the month it is rides beside it. */}
          {row.period && <span className="text-xs font-normal text-slate-400">{row.period}</span>}
        </span>
      ),
    },
    { key: 'count', header: board.unit, align: 'center', numeric: true },
    ...board.outcomes.flatMap((outcome) => [
      { key: outcome.key, header: outcome.label, align: 'center', numeric: true },
      {
        key: `${outcome.key}_rate`,
        header: outcome.rateLabel,
        align: 'center',
        render: (row) => (
          <span
            className={
              row[outcome.key]
                ? `font-semibold ${outcome.tone === 'red' ? 'text-red-600' : 'text-emerald-600'}`
                : 'text-slate-400'
            }
          >
            {percent(row[outcome.key], row.count)}
          </span>
        ),
      },
    ]),
    ...(board.money
      ? [
          {
            key: board.money.key,
            header: board.money.label,
            align: 'center',
            render: (row) => (
              <span className={row[board.money.key] ? 'font-semibold text-slate-900' : 'text-slate-400'}>
                {formatCurrency(row[board.money.key])}
              </span>
            ),
          },
        ]
      : []),
  ]

  return (
    <div>
      {/* The control deck: which half of the institute, which way it is cut,
          and the window it covers - one card in three bands rather than three
          rows floating on the page. Everything that answers "what am I looking
          at" is then one block at the top, and the panels below start where
          the reading starts. */}
      <div className="mb-3 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="min-w-0">
              {/* The Topbar reads the nav label, so it only says "Statistics";
                  this names the half being read, which that header cannot. */}
              <h1 className="text-base font-semibold tracking-tight text-slate-900">{board.title}</h1>
              <p className="text-xs text-slate-500">{board.caption}</p>
            </div>
          </div>
          {/* The primary switch: two populations, not two more dimensions. It
              keeps its own row-end position and Foundation keeps the violet it
              wears on the Lead Dashboard, so the two switches read as the same
              control in two places. */}
          <TabStrip tabs={boardTabs} value={board.key} onChange={openBoard} />
        </div>

        <div className="border-t border-slate-200 px-4 py-2.5">
          <TabStrip equal tabs={board.dimensions} value={dimension.key} onChange={openTab} />
        </div>

        {/* The filter band. One window and one section for every view on the
            canvas, so two panels on the same screen can never end up
            describing different populations - the failure that makes a
            dashboard untrustworthy rather than merely wrong. */}
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 bg-slate-50/70 px-4 py-2.5">
          <span className="mr-1 text-[11px] font-semibold text-slate-500">Filters</span>
          <div className="w-56">
            <DateFilter grow label={board.dateLabel} value={dateRange} onChange={setDateRange} />
          </div>
          {!scopedSection && (
            <div className="w-44">
              <FilterDropdown
                grow
                label="Section"
                value={section}
                options={sections.map((item) => ({ value: item.code, label: item.label }))}
                onChange={setSection}
              />
            </div>
          )}
          <div className="w-36">
            <FilterDropdown
              grow
              label="Group"
              value={group}
              options={FOUNDATION_GROUP_OPTIONS}
              onChange={setGroup}
            />
          </div>
          <div className="w-36">
            <FilterDropdown
              grow
              label="Batch"
              value={batch}
              options={asOptions(batchQuery.data)}
              onChange={setBatch}
            />
          </div>
          {board.key === 'foundation' && (
            <div className="w-44">
              <FilterDropdown
                grow
                label="Sales person"
                value={salesPerson}
                options={asOptions(salesPersonQuery.data)}
                onChange={setSalesPerson}
              />
            </div>
          )}
          {outcome && (
            // The clicked card, named in the row with the other filters so it
            // is clear why the charts below have shrunk - and droppable from
            // here as well as by clicking the card again.
            <button
              type="button"
              onClick={() => setOutcome(null)}
              className="inline-flex items-center gap-1.5 rounded-md border border-brand-300 bg-brand-50 px-2.5 py-1.5 text-xs font-bold text-brand-700 transition-colors hover:bg-brand-100"
            >
              Only: {outcomeLabel}
              <X className="h-3.5 w-3.5" strokeWidth={2.5} aria-hidden="true" />
            </button>
          )}
          {selected && (
            // The highlight is a filter you set by clicking a chart, so it
            // says so in the same row as the ones you set from a menu - and
            // can be dropped from here without hunting for the mark you
            // clicked.
            <button
              type="button"
              onClick={() => setSelected(null)}
              className="inline-flex items-center gap-1.5 rounded-md border border-brand-300 bg-brand-50 px-2.5 py-1.5 text-xs font-bold text-brand-700 transition-colors hover:bg-brand-100"
            >
              {selected}
              <X className="h-3.5 w-3.5" strokeWidth={2.5} aria-hidden="true" />
            </button>
          )}
          {/* The population every figure below is drawn from, stated once. In
              a pill rather than loose text: it is a reading of the current
              filters, not a caption on them. */}
          <span className="ml-auto rounded-full bg-white px-2.5 py-1 text-[11px] font-bold text-slate-600 ring-1 ring-slate-200">
            {selected
              ? `${highlightedCount} of ${total} highlighted`
              : outcome
                ? `${total} of ${baseTotal} ${board.unit.toLowerCase()} shown`
                : board.scopeLabel(total)}
          </span>
        </div>
      </div>

      <ErrorMessage
        message={
          query.error || baseQuery.error ? getApiErrorMessage(query.error ?? baseQuery.error) : null
        }
      />

      {query.isLoading && !data ? (
        <LoadingSpinner />
      ) : (
        // Dimmed rather than replaced while refetching, so the page doesn't
        // jump between a skeleton and content on every tab switch.
        <div className={query.isFetching ? 'opacity-60 transition-opacity' : 'transition-opacity'}>
          <div
            className={`mb-3 grid gap-3 sm:grid-cols-2 ${board.money ? 'xl:grid-cols-5' : 'xl:grid-cols-4'}`}
          >
            {/* Every card is a filter, and only one is on at a time. The total
                is "everybody" and turns any card filter off; each outcome card
                narrows the board to the rows it counts; the largest-value card
                highlights that value on every chart, as clicking it in a chart
                would. */}
            <StatTile
              label={selected ? board.highlightLabel : board.totalLabel}
              value={focusCount}
              share={selected ? percent(focusCount, baseTotal) : null}
              delta={selected ? undefined : change(now?.total, before?.total)}
              deltaLabel={selected ? `of ${baseTotal} in scope` : before?.label}
              icon={board.icon}
              onClick={() => {
                setOutcome(null)
                setSelected(null)
              }}
              active={activeCard === 'total'}
            />
            {board.outcomes.map((item) => (
              <StatTile
                key={item.key}
                label={item.label}
                value={sum(focus, item.key)}
                share={percent(sum(focus, item.key), focusCount)}
                delta={selected ? undefined : change(now?.[item.key], before?.[item.key])}
                deltaLabel={selected ? null : before?.label}
                // Some figures are bad news when they rise - more people
                // quitting is not good news, whichever way the arrow points.
                invert={item.invert}
                icon={item.icon}
                tone={item.tone}
                onClick={() => toggleOutcome(item.key)}
                active={activeCard === item.key}
              />
            ))}
            {board.money && (
              // No period arrow: the comparison the server sends back counts
              // people, not money, and an arrow with nothing behind it is
              // worse than none.
              <StatTile
                label={board.money.label}
                value={shortMoney(sum(focus, board.money.key))}
                deltaLabel={`across ${focusCount} ${board.unit.toLowerCase()}`}
                icon={Wallet}
                tone="amber"
                // Narrows to the leads with any money in at all.
                onClick={() => toggleOutcome('paid')}
                active={activeCard === 'paid'}
              />
            )}
            <StatTile
              label={dimension.leader}
              value={largestLabel ?? '—'}
              share={largest ? percent(largest.count, baseTotal) : null}
              deltaLabel={largest ? `${largest.count} ${board.unit.toLowerCase()}` : null}
              icon={Crown}
              // Its own colour, so it doesn't read as a second Total card.
              tone="violet"
              onClick={largestLabel ? toggleLargest : undefined}
              active={activeCard === 'largest'}
            />
          </div>

          <div className="mb-3">
            <Panel
              className="min-w-0"
              title={outcome ? `${dimension.title} · ${outcomeLabel}` : dimension.title}
              subtitle={dimension.subtitle}
              hint={dimension.hint}
              action={
                // One switch now, and it sets every chart on the canvas at
                // once: which figure leads is a reading of the board, not a
                // property of one of the four cells below.
                <SegmentedToggle
                  label="Show counts or percentages"
                  options={MEASURES}
                  value={measure}
                  onChange={setMeasure}
                />
              }
            >
              <BreakdownGrid
                visuals={visuals}
                items={chartRows}
                unit={board.unit}
                empty={dimension.empty}
                measure={measure}
                ordered={Boolean(dimension.ordered)}
                board={board}
                selected={chartSelection}
                onSelect={pick}
              />
              <div className="mt-5">
                {/* The states every row is in, along the foot of the panel
                    whose total they divide. They are shares of the same
                    population all four charts above are drawn from, so they
                    belong to the canvas rather than to a row of tiles of their
                    own. */}
                <MiniStatStrip
                  items={board
                    .foot({
                      total,
                      ...Object.fromEntries(
                        board.outcomes.map((outcome) => [outcome.key, sum(rows, outcome.key)]),
                      ),
                    })
                    .map((item) => ({ ...item, share: percent(item.value, item.of) }))}
                />
              </div>
            </Panel>
          </div>

          {/* The table view: the same numbers without relying on colour or bar
              length, plus the rates the marks don't carry. */}
          <Panel
            title={`Conversion by ${dimension.noun}${outcome ? ` · ${outcomeLabel}` : ''}`}
            subtitle="Every value, including the ones nobody has been filed under."
          >
            <DataTable
              columns={columns}
              rows={rows}
              emptyMessage={dimension.empty}
              onRowClick={(row) => pick(row.value)}
            />
          </Panel>
        </div>
      )}
    </div>
  )
}

// The third board: money rather than people, so it is a page of its own
// rather than one more entry in statisticsBoards. Shown to whoever holds the
// Finance tab's own permission - the Operation Coordinator.
const FINANCE_TAB = { key: 'finance', label: 'Finance', icon: IndianRupee, active: 'text-emerald-700' }

export function StatisticsPage() {
  const { hasPermission } = useAuth()
  const [params] = useSearchParams()
  // Writes ?board= like the Induction/Foundation switch always has; that hook
  // only reads back the two lead boards, so Finance is read here.
  const [, setBoard] = useLeadBoard()
  const canReadFinance = hasPermission(PERMISSIONS.FINANCE_ANALYTICS_VIEW)
  const boardTabs = canReadFinance ? [...BOARDS, FINANCE_TAB] : BOARDS

  if (canReadFinance && params.get('board') === 'finance') {
    return <FinanceBoard boardTabs={boardTabs} onOpenBoard={setBoard} />
  }
  return <PopulationBoard boardTabs={boardTabs} />
}
