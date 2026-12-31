import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle,
  BadgeIndianRupee,
  CalendarClock,
  CheckCircle2,
  CircleDollarSign,
  Clock,
  GraduationCap,
  Hourglass,
  ReceiptIndianRupee,
  Search,
  Wallet,
  X,
} from 'lucide-react'
import { leadService } from '@/services/leadService'
import { foundationFormConfigService } from '@/services/foundationFormConfigService'
import { getApiErrorMessage } from '@/services/apiClient'
import { asOptions } from '@/utils/options'
import { FOUNDATION_GROUP_OPTIONS } from '@/constants/foundationGroups'
import { useAuth } from '@/hooks/useAuth'
import { DataTable } from '@/components/ui/DataTable'
import { DateFilter } from '@/components/ui/DateFilter'
import { FilterDropdown } from '@/components/ui/FilterDropdown'
import { TabStrip } from '@/components/ui/TabStrip'
import { Badge } from '@/components/ui/Badge'
import { Input } from '@/components/ui/Input'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { EmptyNote, Panel, SegmentedToggle } from '@/components/analytics/Panel'
import { MiniStatStrip, StatTile } from '@/components/analytics/StatTile'
import { IncomeDetailModal } from '@/components/payments/IncomeDetailModal'
import { OverallIncomeTab } from '@/components/payments/OverallIncomeTab'
import { PAYMENT_PLAN_LABELS, INSTALLMENT_MODE_LABELS } from '@/constants/installmentPaymentModes'
import { formatCurrency, formatDate, formatExactCurrency, titleCase } from '@/utils/formatters'
import {
  getAfterPlacementFee,
  getAwaitingPayments,
  getEmiPaymentHealth,
  getInstallmentCollected,
  getInstallmentGst,
  getLeadPaymentSummary,
} from '@/utils/leadPayment'

const DAY = 24 * 60 * 60 * 1000
const isoDay = (date) => date.toISOString().slice(0, 10)

// Where one student stands on repaying. A partition, not a set of flags: each
// approved student is in exactly one, so the health panel's rows add up to the
// students it is about. Two missed EMIs outranks plain overdue because it is
// the one that ends in the student being marked Lost.
//
// Status colours only, each with its own icon and word - the state is never
// carried by the colour alone.
const STATUSES = {
  missed_twice: { label: '2 EMIs missed', tone: 'red', badge: 'red', icon: AlertTriangle, rank: 0 },
  overdue: { label: 'Overdue', tone: 'red', badge: 'red', icon: CalendarClock, rank: 1 },
  due_soon: { label: 'Due within 7 days', tone: 'amber', badge: 'amber', icon: Clock, rank: 2 },
  on_track: { label: 'On track', tone: 'brand', badge: 'blue', icon: Hourglass, rank: 3 },
  paid: { label: 'Paid in full', tone: 'emerald', badge: 'green', icon: CheckCircle2, rank: 4 },
}
const STATUS_ORDER = Object.keys(STATUSES)

function repaymentStatus(summary, health, today, weekAhead) {
  if (!summary.hasPlan || summary.dueAmount <= 0) return 'paid'
  if (health.status === 'lost_eligible') return 'missed_twice'
  const due = summary.balanceDueAt?.slice(0, 10)
  if (health.status === 'missed_once' || (due && due < today)) return 'overdue'
  if (due && due <= weekAhead) return 'due_soon'
  return 'on_track'
}

// One row per lead with every figure the board reads, worked out once.
function readLeads(leads) {
  const now = new Date()
  const today = isoDay(now)
  const weekAhead = isoDay(new Date(now.getTime() + 7 * DAY))
  return leads.map((lead) => {
    const summary = getLeadPaymentSummary(lead)
    const received = Number(summary.paidAmount ?? 0)
    const gst = Number(summary.gstAmount ?? 0)
    // The Finance page's own two tabs, so both show the same counts: waiting
    // is a lead in Financial Approval, or a student in class with a payment
    // Finance hasn't decided on; approved is a student in class with none,
    // whom Finance (rather than a stage move) put there.
    const enrolled = lead.status === 'batch_confirmation'
    const unchecked = getAwaitingPayments(lead)
    const awaiting = !enrolled || unchecked.length > 0
    // What of the money is still to be verified: all of it on a first payment,
    // only the new payments on a student already in class.
    const uncheckedPaid = enrolled ? unchecked.reduce((total, entry) => total + getInstallmentCollected(entry), 0) : received
    const uncheckedGst = enrolled ? unchecked.reduce((total, entry) => total + getInstallmentGst(entry), 0) : gst
    const due = summary.hasPlan ? Math.max(Number(summary.dueAmount ?? 0), 0) : 0
    const afterPlacement = getAfterPlacementFee(lead)
    return {
      id: lead.id,
      lead,
      summary,
      enrolled,
      awaiting,
      received,
      billed: received + due,
      // Verified money. The Awaiting approval card swaps in what is waiting.
      paid: received - uncheckedPaid,
      uncheckedPaid,
      uncheckedGst,
      // On top of `paid`, and left out of every collected figure here: it is
      // owed on to the government, so it isn't income and settles no fee.
      gst: gst - uncheckedGst,
      due,
      status: repaymentStatus(summary, getEmiPaymentHealth(lead), today, weekAhead),
      afterPlacement: afterPlacement && !/^nil$/i.test(afterPlacement) ? afterPlacement : null,
    }
  })
}

const sum = (rows, key) => rows.reduce((total, row) => total + row[key], 0)
const pct = (part, whole) => (whole > 0 ? `${Math.round((part / whole) * 100)}%` : null)

// Collected against billed, per value of one field - payment plan, section.
function rollUp(rows, keyOf, labelOf) {
  const groups = new Map()
  for (const row of rows) {
    const key = keyOf(row) ?? 'none'
    if (!groups.has(key)) groups.set(key, { key, label: key === 'none' ? 'Not set' : labelOf(key), students: 0, paid: 0, due: 0, billed: 0 })
    const group = groups.get(key)
    group.students += 1
    group.paid += row.paid
    group.due += row.due
    group.billed += row.billed
  }
  return [...groups.values()].sort((a, b) => b.billed - a.billed)
}

/**
 * Collected against what was billed, one bar per value.
 *
 * One measure - how much of each value's fees has come in - so one hue on a
 * neutral track: the filled part is collected, the track behind it is what is
 * still owed. The figures beside the bar name both, so nothing rests on the
 * reader judging a length.
 */
function CollectionBars({ groups }) {
  if (!groups.length) return <EmptyNote>Nothing billed in this window.</EmptyNote>
  return (
    <ul className="space-y-3">
      {groups.map((group) => {
        const { billed } = group
        const share = billed > 0 ? group.paid / billed : 0
        return (
          <li key={group.key} title={`${group.label}: ${formatCurrency(group.paid)} collected, ${formatCurrency(group.due)} outstanding`}>
            <div className="mb-1 flex items-baseline justify-between gap-3 text-xs">
              <span className="min-w-0 truncate font-medium text-slate-700">
                {group.label}
                <span className="ml-1.5 font-normal text-slate-400">
                  {group.students} student{group.students === 1 ? '' : 's'}
                </span>
              </span>
              <span className="shrink-0 tabular-nums text-slate-500">
                <span className="font-bold text-slate-900">{formatCurrency(group.paid)}</span> of{' '}
                {formatCurrency(billed)}
                <span className="ml-1.5 font-semibold text-slate-700">{pct(group.paid, billed) ?? '—'}</span>
              </span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-slate-200">
              <div className="h-full rounded-full bg-brand-500" style={{ width: `${share * 100}%` }} />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

// Money in by how it arrived. One series, so one hue, scaled to the largest.
function ModeBars({ rows }) {
  const byMode = new Map()
  for (const row of rows) {
    if (!row.paid) continue
    const mode = row.summary.mode ?? 'none'
    byMode.set(mode, (byMode.get(mode) ?? 0) + row.paid)
  }
  const items = [...byMode.entries()].sort((a, b) => b[1] - a[1])
  if (!items.length) return <EmptyNote>No payments recorded in this window.</EmptyNote>
  const top = items[0][1]
  const total = items.reduce((all, [, amount]) => all + amount, 0)
  return (
    <ul className="space-y-3">
      {items.map(([mode, amount]) => (
        <li key={mode} title={`${formatCurrency(amount)} (${pct(amount, total)})`}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-xs">
            <span className="font-medium text-slate-700">
              {mode === 'none' ? 'Not recorded' : INSTALLMENT_MODE_LABELS[mode] ?? titleCase(mode)}
            </span>
            <span className="tabular-nums text-slate-500">
              <span className="font-bold text-slate-900">{formatCurrency(amount)}</span>
              <span className="ml-1.5">{pct(amount, total)}</span>
            </span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-brand-500" style={{ width: `${(amount / top) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}

// How many students sit in each repayment state, and what they owe.
function HealthList({ rows }) {
  const total = rows.length
  if (!total) return <EmptyNote>No students in this window.</EmptyNote>
  return (
    <ul className="divide-y divide-slate-100">
      {STATUS_ORDER.map((key) => {
        const status = STATUSES[key]
        const members = rows.filter((row) => row.status === key)
        const Icon = status.icon
        return (
          <li key={key} className="flex items-center gap-3 py-2">
            <Badge tone={status.badge}>
              <Icon className="h-3.5 w-3.5" strokeWidth={2.2} aria-hidden="true" />
              {status.label}
            </Badge>
            <span className="ml-auto text-sm font-bold tabular-nums text-slate-900">{members.length}</span>
            <span className="w-10 text-right text-xs tabular-nums text-slate-400">{pct(members.length, total)}</span>
            <span className="w-24 text-right text-xs tabular-nums text-slate-600">
              {key === 'paid' ? '—' : formatCurrency(sum(members, 'due'))}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

// The four summary cards, each a filter over the students below it. `view` is
// the follow-up table's tab that suits the card, opened along with it.
const CARDS = {
  collected: { label: 'Collected', view: 'ledger' },
  outstanding: { label: 'Outstanding', view: 'owing' },
  overdue: { label: 'Overdue', view: 'overdue' },
  awaiting: { label: 'Awaiting approval', view: 'ledger' },
}

const CHASE_VIEWS = [
  { value: 'overdue', label: 'Overdue' },
  { value: 'owing', label: 'All dues' },
  { value: 'after_placement', label: 'After placement' },
  { value: 'ledger', label: 'All income' },
]

// Name or email by text, phone by its digits - so "98765 43210" finds a number
// stored as "+919876543210".
function matchesSearch(lead, needle) {
  if (!needle) return true
  if ([lead.name, lead.email].some((value) => value?.toLowerCase().includes(needle))) return true
  const digits = needle.replace(/\D/g, '')
  return /^[\d\s+()-]+$/.test(needle) && digits.length > 0 && String(lead.phone ?? '').replace(/\D/g, '').includes(digits)
}

const chaseColumns = [
  {
    key: 'name',
    header: 'Student',
    render: (row) => (
      <div>
        <p className="font-medium text-slate-900">{row.lead.name}</p>
        <p className="text-xs text-slate-500">{row.lead.phone}</p>
      </div>
    ),
  },
  {
    key: 'section',
    header: 'Section',
    align: 'center',
    render: (row) => (row.lead.section ? <Badge tone="violet">{row.lead.section.toUpperCase()}</Badge> : '—'),
  },
  {
    key: 'plan',
    header: 'Plan',
    render: (row) => PAYMENT_PLAN_LABELS[row.lead.payment_plan] ?? (row.lead.payment_plan ? titleCase(row.lead.payment_plan) : '—'),
  },
  { key: 'paid', header: 'Paid', align: 'right', numeric: true, render: (row) => formatCurrency(row.received) },
  {
    key: 'gst',
    header: 'GST',
    align: 'right',
    numeric: true,
    render: (row) => (row.gst > 0 ? formatExactCurrency(row.gst) : '—'),
  },
  {
    key: 'due',
    header: 'Due',
    align: 'right',
    numeric: true,
    render: (row) =>
      row.due > 0 ? <span className="font-semibold text-amber-700">{formatCurrency(row.due)}</span> : '—',
  },
  {
    key: 'due_at',
    header: 'Next due',
    render: (row) => (row.due > 0 && row.summary.balanceDueAt ? formatDate(row.summary.balanceDueAt) : '—'),
  },
  { key: 'after', header: 'After placement', align: 'right', render: (row) => row.afterPlacement ?? '—' },
  {
    key: 'status',
    header: 'Status',
    align: 'center',
    render: (row) => {
      const status = STATUSES[row.status]
      const Icon = status.icon
      return (
        <Badge tone={status.badge}>
          <Icon className="h-3.5 w-3.5" strokeWidth={2.2} aria-hidden="true" />
          {status.label}
        </Badge>
      )
    },
  },
]

/**
 * The Finance tab of Statistics: what has been collected, what is still owed
 * and how late, and the chasing that follows.
 *
 * The chasing lives here rather than on the Finance board. Finance approves
 * payments; following a repayment up - asking a section's admins to call the
 * student, reporting a non-payer to HR, marking two missed EMIs Lost - is done
 * from the student's popup on this tab.
 *
 * Totals are over the students in class (Batch Confirmation) and count only
 * the payments Finance has approved. Everything waiting on Finance is counted
 * apart, by the Finance page's own rule: a student in class whose latest
 * payment is unchecked is in both - their earlier money is collected, the new
 * payment is waiting.
 */
export function FinanceBoard({ boardTabs, onOpenBoard }) {
  const { user } = useAuth()
  const scopedSection = user?.scoped_section || null
  const [dateRange, setDateRange] = useState(null)
  const [section, setSection] = useState('')
  const [group, setGroup] = useState('')
  const [batch, setBatch] = useState('')
  const [view, setView] = useState('overdue')
  const [viewing, setViewing] = useState(null)
  const [search, setSearch] = useState('')
  const needle = search.trim().toLowerCase()
  // The summary card clicked, if any (a CARDS key). Every panel, the foot
  // strip and the follow-up table below the cards then read only the students
  // that card counts.
  const [card, setCard] = useState(null)

  function toggleCard(key) {
    const next = card === key ? null : key
    setCard(next)
    if (next) setView(CARDS[next].view)
  }

  const filters = {
    date_from: dateRange?.from || undefined,
    date_to: dateRange?.to || undefined,
    section: section || undefined,
    foundation_group: group || undefined,
    batch: batch || undefined,
  }
  const query = useQuery({
    queryKey: ['statistics', 'finance', filters],
    queryFn: () => leadService.getFinance(filters),
    placeholderData: (previous) => previous,
  })
  const sectionQuery = useQuery({ queryKey: ['foundation-form-config'], queryFn: foundationFormConfigService.get })
  const sections = sectionQuery.data?.sections ?? []
  const batchQuery = useQuery({ queryKey: ['batch-options', 'foundation'], queryFn: leadService.getBatchOptions })
  const sectionLabel = (code) => sections.find((item) => item.code === code)?.label ?? `Section ${code.toUpperCase()}`

  const rows = useMemo(() => readLeads(query.data ?? []), [query.data])
  const enrolled = rows.filter((row) => row.enrolled)
  const approvedCount = enrolled.filter((row) => !row.awaiting && row.lead.finance_approved_at).length
  // With what is waiting as their paid figure, for the panels below the card.
  const pending = rows
    .filter((row) => row.awaiting)
    .map((row) => ({ ...row, paid: row.uncheckedPaid, gst: row.uncheckedGst }))

  const collected = sum(enrolled, 'paid')
  const outstanding = sum(enrolled, 'due')
  const billed = sum(enrolled, 'billed')
  const late = enrolled.filter((row) => row.status === 'overdue' || row.status === 'missed_twice')
  const owing = enrolled.filter((row) => row.due > 0)

  // The students the board below the cards is about. The students in class by
  // default - the cards themselves always count those, so they keep their own
  // figures while one of them is narrowing everything else.
  const scope =
    {
      collected: enrolled.filter((row) => row.paid > 0),
      outstanding: owing,
      overdue: late,
      awaiting: pending,
    }[card] ?? enrolled
  const cardLabel = card ? CARDS[card].label : null
  const titled = (title) => (cardLabel ? `${title} · ${cardLabel}` : title)

  const chaseRows = {
    overdue: scope.filter((row) => row.status === 'overdue' || row.status === 'missed_twice'),
    owing: scope.filter((row) => row.due > 0),
    after_placement: scope.filter((row) => row.afterPlacement),
  }[view]
  const sortedChase = (chaseRows ?? []).filter((row) => matchesSearch(row.lead, needle)).sort(
    (a, b) => STATUSES[a.status].rank - STATUSES[b.status].rank || b.due - a.due,
  )

  return (
    <div>
      <div className="mb-3 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="min-w-0">
              <h1 className="text-base font-semibold tracking-tight text-slate-900">Finance Analytics</h1>
              <p className="text-xs text-slate-500">Collections, dues &amp; repayment follow-up</p>
            </div>
          </div>
          <TabStrip tabs={boardTabs} value="finance" onChange={onOpenBoard} />
        </div>

        <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 bg-slate-50/70 px-4 py-2.5">
          <span className="mr-1 text-[11px] font-semibold text-slate-500">Filters</span>
          <div className="w-56">
            <DateFilter grow label="Form date" value={dateRange} onChange={setDateRange} />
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
            <FilterDropdown grow label="Group" value={group} options={FOUNDATION_GROUP_OPTIONS} onChange={setGroup} />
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
          {card && (
            // The clicked card, named beside the other filters so it is clear
            // why the panels below have shrunk, and droppable from here too.
            <button
              type="button"
              onClick={() => setCard(null)}
              className="inline-flex items-center gap-1.5 rounded-md border border-brand-300 bg-brand-50 px-2.5 py-1.5 text-xs font-bold text-brand-700 transition-colors hover:bg-brand-100"
            >
              Only: {cardLabel}
              <X className="h-3.5 w-3.5" strokeWidth={2.5} aria-hidden="true" />
            </button>
          )}
          <span className="ml-auto rounded-full bg-white px-2.5 py-1 text-[11px] font-bold text-slate-600 ring-1 ring-slate-200">
            {card
              ? `${scope.length} student${scope.length === 1 ? '' : 's'} shown`
              : `${enrolled.length} in class · ${approvedCount} approved · ${pending.length} awaiting approval`}
          </span>
        </div>
      </div>

      <ErrorMessage message={query.error ? getApiErrorMessage(query.error) : null} />

      {query.isLoading && !query.data ? (
        <LoadingSpinner />
      ) : (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <StatTile
              label="Collected"
              value={formatCurrency(collected)}
              share={pct(collected, billed)}
              deltaLabel={`of ${formatCurrency(billed)} billed`}
              icon={BadgeIndianRupee}
              tone="emerald"
              onClick={() => toggleCard('collected')}
              active={card === 'collected'}
            />
            <StatTile
              label="Outstanding"
              value={formatCurrency(outstanding)}
              deltaLabel={`${owing.length} student${owing.length === 1 ? '' : 's'} still owe`}
              icon={CircleDollarSign}
              tone="amber"
              onClick={() => toggleCard('outstanding')}
              active={card === 'outstanding'}
            />
            <StatTile
              label="Overdue"
              value={formatCurrency(sum(late, 'due'))}
              share={late.length ? `${late.length}` : null}
              deltaLabel="students past a due date"
              icon={AlertTriangle}
              tone="red"
              onClick={() => toggleCard('overdue')}
              active={card === 'overdue'}
            />
            <StatTile
              label="Awaiting approval"
              value={pending.length}
              deltaLabel={`${formatCurrency(sum(pending, 'paid'))} paid, not yet verified`}
              icon={Hourglass}
              tone="slate"
              onClick={() => toggleCard('awaiting')}
              active={card === 'awaiting'}
            />
          </div>

          <div className="grid gap-3 lg:grid-cols-2">
            <Panel
              title={titled('Collection by payment plan')}
              subtitle="Collected against billed, per plan"
              hint="Billed is what the plan's installments add up to; the track behind each bar is what is still owed."
            >
              <CollectionBars
                groups={rollUp(scope, (row) => row.lead.payment_plan, (key) => PAYMENT_PLAN_LABELS[key] ?? titleCase(key))}
              />
            </Panel>
            <Panel title={titled('Collection by section')} subtitle="Collected against billed, per section">
              <CollectionBars groups={rollUp(scope, (row) => row.lead.section, sectionLabel)} />
            </Panel>
            <Panel
              title={titled('Repayment health')}
              subtitle={
                card === 'awaiting'
                  ? 'Where each student awaiting approval stands, and what they owe'
                  : 'Where each student in class stands, and what they owe'
              }
              hint="Overdue: a due date has passed with the balance unpaid. 2 EMIs missed: two EMI dates in a row have passed unpaid - the student can be marked Lost from their popup."
            >
              <HealthList rows={scope} />
            </Panel>
            <Panel title={titled('Collected by payment mode')} subtitle="How the money came in">
              <ModeBars rows={scope} />
            </Panel>
          </div>

          <MiniStatStrip
            items={[
              {
                label: 'Due within 7 days',
                value: formatCurrency(sum(scope.filter((row) => row.status === 'due_soon'), 'due')),
                icon: Clock,
                tone: 'amber',
              },
              {
                label: 'After placement receivable',
                value: (() => {
                  const count = scope.filter((row) => row.afterPlacement).length
                  return `${count} student${count === 1 ? '' : 's'}`
                })(),
                icon: GraduationCap,
                tone: 'brand',
              },
              {
                label: 'Average collected per student',
                value: formatCurrency(scope.length ? sum(scope, 'paid') / scope.length : 0),
                icon: Wallet,
                tone: 'emerald',
              },
              {
                label: 'GST collected',
                value: formatExactCurrency(Math.round(sum(scope, 'gst') * 100) / 100),
                icon: ReceiptIndianRupee,
                tone: 'brand',
              },
            ]}
          />

          <Panel
            title={titled('Repayments to follow up')}
            subtitle="Open a student to remind their section admins, report non-payment to HR, or mark them Lost"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative w-60">
                  {/* z-10: Input wraps its field in a positioned span, which
                      would otherwise paint over this icon. */}
                  <Search
                    className="pointer-events-none absolute left-3 top-1/2 z-10 h-4 w-4 -translate-y-1/2 text-slate-400"
                    aria-hidden="true"
                  />
                  <Input
                    type="search"
                    className="pl-9"
                    placeholder="Search name, phone, email…"
                    aria-label="Search students"
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                  />
                </div>
                <SegmentedToggle label="Which students" options={CHASE_VIEWS} value={view} onChange={setView} />
              </div>
            }
          >
            {view === 'ledger' ? (
              <OverallIncomeTab
                leads={scope.filter((row) => matchesSearch(row.lead, needle)).map((row) => row.lead)}
                isLoading={query.isLoading}
              />
            ) : (
              <DataTable
                columns={chaseColumns}
                rows={sortedChase}
                isLoading={query.isLoading}
                emptyMessage={
                  needle
                    ? `No student here matches "${search.trim()}".`
                    : view === 'overdue'
                      ? 'Nobody is past a due date in this window.'
                      : 'Nobody to follow up in this window.'
                }
                onRowClick={(row) => setViewing(row.lead)}
              />
            )}
          </Panel>
        </div>
      )}

      {viewing && <IncomeDetailModal lead={viewing} onClose={() => setViewing(null)} />}
    </div>
  )
}
