import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BadgeCheck, ExternalLink } from 'lucide-react'
import { ApprovalFilterBar } from '@/components/payments/ApprovalFilterBar'
import { ApprovalViewTabs } from '@/components/payments/ApprovalViewTabs'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { DataTable } from '@/components/ui/DataTable'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { Modal } from '@/components/ui/Modal'
import { Pagination } from '@/components/ui/Pagination'
import { TableCard } from '@/components/ui/TableCard'
import { MEDIA_BASE_URL } from '@/constants/config'
import { INSTALLMENT_MODE_LABELS } from '@/constants/installmentPaymentModes'
import { PERMISSIONS } from '@/constants/permissions'
import { useAuth } from '@/hooks/useAuth'
import { useDebounced } from '@/hooks/useDebounced'
import { getApiErrorMessage } from '@/services/apiClient'
import { invoiceApprovalService } from '@/services/invoiceApprovalService'
import { formatDate, formatDateTime, formatExactCurrency } from '@/utils/formatters'

const PAGE_SIZE = 25
const FINANCE_OPTIONS = [
  { value: 'approved', label: 'Finance approved' },
  { value: 'awaiting', label: 'Awaiting Finance' },
]

const totalOf = (row) => Number(row.amount) + Number(row.gst_amount ?? 0)

const paymentColumns = [
  { key: 'paid_at', header: 'Paid on', render: (row) => (row.paid_at ? formatDate(row.paid_at) : '—') },
  {
    key: 'student',
    header: 'Student',
    render: (row) => (
      <div>
        <p className="font-medium text-slate-900">{row.student_name}</p>
        {row.student_code && <p className="font-mono text-xs text-slate-700">{row.student_code}</p>}
        <p className="text-xs text-slate-500">{row.phone}</p>
      </div>
    ),
  },
  {
    key: 'course',
    header: 'Course',
    render: (row) => (
      <div>
        <p className="max-w-52 whitespace-normal leading-snug">{row.course ?? '—'}</p>
        <p className="text-xs text-slate-500">
          {[row.batch, row.foundation_group && `Group ${row.foundation_group}`].filter(Boolean).join(' · ')}
        </p>
      </div>
    ),
  },
  {
    key: 'amount',
    header: 'Payment',
    align: 'right',
    numeric: true,
    render: (row) => (
      <div>
        <p className="font-medium text-slate-900">{formatExactCurrency(totalOf(row))}</p>
        <p className="text-xs text-slate-500">
          {row.label}
          {Number(row.gst_amount) > 0 && ` · incl. ${formatExactCurrency(row.gst_amount)} GST`}
        </p>
      </div>
    ),
  },
  {
    key: 'mode',
    header: 'Paid by',
    render: (row) => (
      <div>
        <p>{[INSTALLMENT_MODE_LABELS[row.mode], row.qr_code].filter(Boolean).join(' · ') || '—'}</p>
        {row.transaction_id && <p className="font-mono text-xs text-slate-500">{row.transaction_id}</p>}
      </div>
    ),
  },
  {
    key: 'proofs',
    header: 'Proof',
    render: (row) =>
      row.proof_urls.length ? (
        <div className="flex flex-col gap-0.5">
          {row.proof_urls.map((url, index) => (
            <a
              key={url}
              href={`${MEDIA_BASE_URL}${url}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
            >
              Screenshot {row.proof_urls.length > 1 ? index + 1 : ''}
              <ExternalLink className="h-3 w-3" aria-hidden="true" />
            </a>
          ))}
        </div>
      ) : (
        '—'
      ),
  },
  {
    key: 'finance',
    header: 'Finance',
    render: (row) => (
      <div>
        <Badge tone={row.finance_status === 'approved' ? 'green' : 'amber'}>
          {row.finance_status === 'approved' ? 'Approved' : 'Awaiting'}
        </Badge>
        {row.finance_approved_by_name && (
          <p className="mt-0.5 text-xs text-slate-500">by {row.finance_approved_by_name}</p>
        )}
      </div>
    ),
  },
]

const approvedColumns = [
  ...paymentColumns,
  {
    key: 'coordinator',
    header: 'Approved',
    render: (row) => (
      <div>
        <p>{formatDateTime(row.coordinator_approved_at)}</p>
        {row.coordinator_approved_by_name && (
          <p className="text-xs text-slate-500">by {row.coordinator_approved_by_name}</p>
        )}
      </div>
    ),
  },
  {
    key: 'invoice',
    header: 'Invoice',
    render: (row) =>
      row.invoice_available ? (
        <Badge tone="green">Student can download</Badge>
      ) : (
        <Badge tone="amber">Waiting for Finance</Badge>
      ),
  },
]

/** Asked once before approving: there is no taking it back from here, and it
 * is what puts the invoice in the student's hands. */
function ApproveModal({ row, onClose }) {
  const queryClient = useQueryClient()
  const mutation = useMutation({
    mutationFn: () => invoiceApprovalService.approve(row.student_id, row.index),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['invoice-approvals'] })
      queryClient.invalidateQueries({ queryKey: ['portal-student', row.student_id] })
      onClose()
    },
  })
  return (
    <Modal title="Approve payment" isOpen onClose={onClose} maxWidth="max-w-md">
      <div className="space-y-4">
        <p className="text-sm text-slate-700">
          Approve <strong className="font-semibold text-slate-900">{formatExactCurrency(totalOf(row))}</strong> (
          {row.label}) from <strong className="font-semibold text-slate-900">{row.student_name}</strong>?{' '}
          {row.finance_status === 'approved'
            ? 'Finance has approved it, so the student can download the invoice straight away.'
            : 'The student can download the invoice once Finance approves it too.'}
        </p>
        <ErrorMessage message={mutation.error && getApiErrorMessage(mutation.error)} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => mutation.mutate()} disabled={mutation.isPending}>
            <BadgeCheck className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
            {mutation.isPending ? 'Approving…' : 'Approve payment'}
          </Button>
        </div>
      </div>
    </Modal>
  )
}

/**
 * Invoice Approvals - the Operation Coordinator's page. A student can download
 * the invoice for a payment once Finance has approved it on Income Approvals
 * and an Operation Coordinator has approved it here, in either order.
 */
export function InvoiceApprovalsPage() {
  const { hasPermission } = useAuth()
  const canApprove = hasPermission(PERMISSIONS.INVOICE_APPROVALS_APPROVE)
  const [view, setView] = useState('awaiting')
  const [page, setPage] = useState(1)
  const [filters, setFilters] = useState({})
  const [approving, setApproving] = useState(null)
  const search = useDebounced(filters.search)

  const params = {
    search: search || undefined,
    date_from: filters.date?.from || undefined,
    date_to: filters.date?.to || undefined,
    section: filters.section || undefined,
    batch: filters.batch || undefined,
    foundation_group: filters.foundation_group || undefined,
    finance_status: filters.finance_status || undefined,
  }
  const query = useQuery({
    queryKey: ['invoice-approvals', view, page, params],
    queryFn: () =>
      invoiceApprovalService.list({ ...params, approved: view === 'approved', page, page_size: PAGE_SIZE }),
    placeholderData: (previous) => previous,
  })
  // Approving the last row of the last page leaves a page that isn't there.
  const totalPages = Math.max(query.data?.total_pages ?? 1, 1)
  if (query.data && !query.isPlaceholderData && page > totalPages) setPage(totalPages)

  const columns =
    view === 'approved'
      ? approvedColumns
      : [
          ...paymentColumns,
          ...(canApprove
            ? [
                {
                  key: 'actions',
                  header: '',
                  align: 'right',
                  render: (row) => (
                    <Button className="h-8 px-3 text-xs" onClick={() => setApproving(row)}>
                      Approve
                    </Button>
                  ),
                },
              ]
            : []),
        ]

  return (
    <>
      <ApprovalViewTabs
        tabs={[
          { key: 'awaiting', label: `Awaiting Approval (${query.data?.awaiting_total ?? 0})` },
          { key: 'approved', label: `Approved (${query.data?.approved_total ?? 0})` },
        ]}
        value={view}
        onChange={(key) => {
          setView(key)
          setPage(1)
        }}
      />
      <ApprovalFilterBar
        filters={filters}
        onChange={(next) => {
          setFilters(next)
          setPage(1)
        }}
        searchPlaceholder="Search name, phone, Student ID, transaction…"
        dateLabel="Paid on"
        extra={[{ key: 'finance_status', label: 'Finance', options: FINANCE_OPTIONS }]}
      />
      <TableCard>
        <DataTable
          columns={columns}
          rows={(query.data?.items ?? []).map((row) => ({ ...row, id: `${row.student_id}-${row.index}` }))}
          isLoading={query.isLoading || (query.isPlaceholderData && query.isFetching)}
          error={query.error ? getApiErrorMessage(query.error) : null}
          emptyMessage={
            Object.values(filters).some(Boolean)
              ? 'No payments match these filters.'
              : view === 'approved'
                ? 'No payments approved yet.'
                : 'No payments waiting for your approval.'
          }
        />
        <Pagination
          page={page}
          totalPages={totalPages}
          onPageChange={setPage}
          total={query.data?.total}
          pageSize={PAGE_SIZE}
        />
      </TableCard>
      {approving && <ApproveModal row={approving} onClose={() => setApproving(null)} />}
    </>
  )
}
