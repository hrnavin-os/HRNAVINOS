import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Hourglass, School, Search, Users } from 'lucide-react'
import { StatCard } from '@/components/ui/StatCard'
import { Input } from '@/components/ui/Input'
import { Badge } from '@/components/ui/Badge'
import { DataTable } from '@/components/ui/DataTable'
import { TableCard } from '@/components/ui/TableCard'
import { Pagination } from '@/components/ui/Pagination'
import { FoundationGroupBadge } from '@/components/leads/FoundationGroupBadge'
import { OnboardedStudentModal } from '@/components/onboardedStudents/OnboardedStudentModal'
import { onboardedStudentService } from '@/services/onboardedStudentService'
import { getApiErrorMessage } from '@/services/apiClient'
import { PAYMENT_PLAN_LABELS } from '@/constants/installmentPaymentModes'
import { formatExactCurrency } from '@/utils/formatters'

const PAGE_SIZE = 20

// The cards across the top double as the list's filter, like the Lead
// Dashboard's section cards.
const STAGES = [
  { value: 'all', label: 'All Onboarded', statKey: 'total', toneName: 'brand', icon: Users },
  { value: 'in_batch', label: 'In a Batch', statKey: 'in_batch', toneName: 'emerald', icon: School },
  { value: 'awaiting_batch', label: 'Awaiting Batch', statKey: 'awaiting_batch', toneName: 'amber', icon: Hourglass },
]

const dash = <span className="text-slate-400">—</span>

const columns = [
  {
    key: 'name',
    header: 'Student',
    sticky: true,
    render: (row) => (
      <div className="leading-tight">
        <p className="font-medium text-slate-900">{row.name}</p>
        <p className="text-xs text-slate-500 tabular-nums">{row.phone}</p>
      </div>
    ),
  },
  { key: 'student_code', header: 'Student ID', render: (row) => row.student_code || dash },
  {
    key: 'section',
    header: 'Section',
    render: (row) => (row.section ? <Badge tone="violet">{row.section.toUpperCase()}</Badge> : dash),
  },
  { key: 'foundation_group', header: 'Group', render: (row) => <FoundationGroupBadge group={row.foundation_group} /> },
  { key: 'course_name', header: 'Course', render: (row) => row.course_name || dash },
  { key: 'payment_plan', header: 'Plan', render: (row) => PAYMENT_PLAN_LABELS[row.payment_plan] ?? dash },
  { key: 'batch_name', header: 'Batch', render: (row) => row.batch_name || dash },
  { key: 'fee', header: 'Fee', align: 'right', numeric: true, render: (row) => formatExactCurrency(row.fee) },
  {
    key: 'paid',
    header: 'Paid',
    align: 'right',
    numeric: true,
    render: (row) => <span className="text-emerald-700">{formatExactCurrency(row.paid)}</span>,
  },
  {
    key: 'balance',
    header: 'Balance',
    align: 'right',
    numeric: true,
    render: (row) => (
      <span className={Number(row.balance) > 0 ? 'font-medium text-red-700' : 'text-slate-500'}>
        {formatExactCurrency(row.balance)}
      </span>
    ),
  },
  {
    key: 'in_batch',
    header: 'Status',
    render: (row) =>
      row.in_batch ? <Badge tone="emerald">In a batch</Badge> : <Badge tone="amber">Awaiting batch</Badge>,
  },
]

/**
 * The Attendance Coordinator's Students menu: every Onboarded student. A row
 * opens a read-only popup of their details, course, fees and course progress.
 */
export function OnboardedStudentsPage() {
  const [stage, setStage] = useState('all')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [viewingId, setViewingId] = useState(null)

  const { data: stats } = useQuery({
    queryKey: ['onboarded-students', 'stats'],
    queryFn: onboardedStudentService.stats,
  })

  const params = { page, page_size: PAGE_SIZE, stage, search: search.trim() || undefined }
  const { data, isLoading, error } = useQuery({
    queryKey: ['onboarded-students', 'list', params],
    queryFn: () => onboardedStudentService.list(params),
    placeholderData: (previousData) => previousData,
  })

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-3">
        {STAGES.map((item) => (
          <StatCard
            key={item.value}
            label={item.label}
            value={stats ? stats[item.statKey] : '—'}
            toneName={item.toneName}
            icon={item.icon}
            isActive={stage === item.value}
            onClick={() => {
              setStage(item.value)
              setPage(1)
            }}
          />
        ))}
      </div>

      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
        <div className="relative">
          {/* z-10: Input wraps its field in a positioned span, which would
              otherwise paint over this icon. */}
          <Search
            className="pointer-events-none absolute top-1/2 left-3 z-10 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
          <Input
            className="pl-9"
            placeholder="Search by name, mobile, email, student ID or course…"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value)
              setPage(1)
            }}
          />
        </div>
      </div>

      <TableCard>
        <DataTable
          columns={columns}
          rows={data?.items}
          isLoading={isLoading}
          error={error ? getApiErrorMessage(error) : null}
          emptyMessage={search ? 'No Onboarded student matches that search.' : 'No Onboarded students yet.'}
          onRowClick={(row) => setViewingId(row.id)}
        />
        <Pagination
          page={page}
          totalPages={data?.total_pages ?? 1}
          total={data?.total}
          pageSize={PAGE_SIZE}
          onPageChange={setPage}
        />
      </TableCard>

      <OnboardedStudentModal studentId={viewingId} onClose={() => setViewingId(null)} />
    </div>
  )
}
