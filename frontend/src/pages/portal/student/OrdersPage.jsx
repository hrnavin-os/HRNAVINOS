import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { Download, Lock } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseStatusBadge } from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { myPortalService } from '@/services/myPortalService'
import { getApiErrorMessage } from '@/services/apiClient'
import { INSTALLMENT_MODE_LABELS, STUDENT_PAYMENT_TYPE_LABELS } from '@/constants/installmentPaymentModes'
import { formatDate, formatExactCurrency } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'

const FINANCE_STATUS = {
  approved: { tone: 'green', label: 'Approved' },
  rejected: { tone: 'red', label: 'Rejected' },
  awaiting: { tone: 'amber', label: 'Pending' },
}

function Figure({ label, value, tone = 'text-slate-900' }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
      <p className="text-xs font-medium uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-1 text-lg font-bold tabular-nums ${tone}`}>{value}</p>
    </div>
  )
}

function InvoiceButton({ entry, onDownload, busy }) {
  if (!entry.invoice_available) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-slate-400" title="Ready once Finance and the HR Coordinator have approved">
        <Lock className="h-3.5 w-3.5" aria-hidden="true" />
        After approval
      </span>
    )
  }
  return (
    <Button variant="secondary" onClick={() => onDownload(entry)} disabled={busy}>
      <Download className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
      {busy ? 'Preparing…' : 'Invoice'}
    </Button>
  )
}

/** What the student has bought and paid, each payment's two approvals, and
 * its invoice once both are in. */
export function OrdersPage() {
  const query = useMyStudent()
  const navigate = useNavigate()
  const [paying, setPaying] = useState(false)
  const invoice = useMutation({
    mutationFn: (entry) => myPortalService.invoicePdf(entry.index),
    onSuccess: saveBlob,
  })

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const payments = page.payments
  if (!payments) {
    return (
      <div className="flex flex-col items-center py-16 text-center">
        <p className="text-base font-semibold text-slate-900">No orders yet</p>
        <p className="mt-1 text-sm text-slate-500">Courses you buy, and every payment for them, show up here.</p>
        <Button className="mt-5" onClick={() => navigate('/my/student/discover')}>
          Discover courses
        </Button>
      </div>
    )
  }

  const entries = [...payments.entries].reverse()
  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white shadow-sm p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs text-slate-500">Course</p>
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-lg font-semibold text-slate-900">{payments.course_name ?? 'Your course'}</p>
              {page.my_courses[0] && <CourseStatusBadge status={page.my_courses[0].approval_status} />}
            </div>
            {payments.plan_label && <p className="text-sm text-slate-500">{payments.plan_label}</p>}
          </div>
          {page.next_payment && (
            <Button onClick={() => setPaying(true)}>
              Pay {formatExactCurrency(page.next_payment.total)}
            </Button>
          )}
        </div>
        <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Figure label="Course fee" value={formatExactCurrency(payments.fee)} />
          <Figure label="Paid & verified" value={formatExactCurrency(payments.approved_amount)} tone="text-emerald-700" />
          <Figure label="Being verified" value={formatExactCurrency(payments.awaiting_amount)} tone="text-amber-700" />
          <Figure label="Pending" value={formatExactCurrency(payments.pending_amount)} tone="text-red-700" />
        </div>
        {Number(payments.pending_amount) > 0 && payments.balance_due_at && (
          <p className="mt-3 text-xs text-slate-500">Next payment due by {formatDate(payments.balance_due_at)}.</p>
        )}
        {!page.next_payment && payments.blocked_reason && (
          <p className="mt-3 text-sm text-slate-600">{payments.blocked_reason}</p>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold text-slate-900">Payments</h2>
        <p className="mb-3 text-xs text-slate-500">
          Every payment is approved by the Finance team and the HR Coordinator. Its invoice can be downloaded once both
          have approved it.
        </p>
        {entries.length ? (
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="min-w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Order</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3 text-right">Amount</th>
                  <th className="px-4 py-3">Paid by</th>
                  <th className="px-4 py-3">Finance</th>
                  <th className="px-4 py-3">HR Coordinator</th>
                  <th className="px-4 py-3">Invoice</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {entries.map((entry) => {
                  const finance = FINANCE_STATUS[entry.status] ?? FINANCE_STATUS.awaiting
                  const gst = Number(entry.gst_amount ?? 0)
                  return (
                    <tr key={entry.index} className="align-top">
                      <td className="px-4 py-3">
                        <p className="font-medium text-slate-900">{entry.label}</p>
                        <p className="text-xs text-slate-500">
                          {entry.payment_type === 'emi' && payments.payment_plan === 'two_shot'
                            ? 'Half Payment'
                            : (STUDENT_PAYMENT_TYPE_LABELS[entry.payment_type] ?? 'Payment')}
                          {entry.invoice_number && ` · ${entry.invoice_number}`}
                        </p>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-700">{formatDate(entry.paid_at)}</td>
                      <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">
                        <p className="font-semibold text-slate-900">{formatExactCurrency(Number(entry.amount) + gst)}</p>
                        {gst > 0 && <p className="text-xs text-slate-500">incl. {formatExactCurrency(gst)} GST</p>}
                      </td>
                      <td className="px-4 py-3 text-slate-700">
                        <p>{INSTALLMENT_MODE_LABELS[entry.mode] ?? '—'}</p>
                        {entry.transaction_id && <p className="font-mono text-xs text-slate-500">{entry.transaction_id}</p>}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={finance.tone}>{finance.label}</Badge>
                        {entry.rejected_reason && <p className="mt-1 text-xs text-red-600">{entry.rejected_reason}</p>}
                      </td>
                      <td className="px-4 py-3">
                        {entry.coordinator_approved_at ? (
                          <Badge tone="green">Approved</Badge>
                        ) : (
                          <Badge tone="amber">Pending</Badge>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <InvoiceButton
                          entry={entry}
                          onDownload={(row) => invoice.mutate(row)}
                          busy={invoice.isPending && invoice.variables?.index === entry.index}
                        />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="rounded-xl border border-slate-200 bg-white shadow-sm p-6 text-center text-sm text-slate-500">
            No payments yet.
          </p>
        )}
        <ErrorMessage message={invoice.error && getApiErrorMessage(invoice.error)} />
      </section>

      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
