import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { CheckCircle2, Clock3, Download, Lock, Receipt, XCircle } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { PaymentModal } from '@/components/studentAccount/PaymentModal'
import { CourseStatusBadge, EmptyState, ProgressBar } from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { myPortalService } from '@/services/myPortalService'
import { getApiErrorMessage } from '@/services/apiClient'
import { INSTALLMENT_MODE_LABELS, STUDENT_PAYMENT_TYPE_LABELS } from '@/constants/installmentPaymentModes'
import { formatDate, formatExactCurrency } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'

const APPROVAL = {
  approved: { label: 'Approved', icon: CheckCircle2, look: 'bg-emerald-50 text-emerald-700 ring-emerald-200' },
  rejected: { label: 'Rejected', icon: XCircle, look: 'bg-red-50 text-red-700 ring-red-200' },
  awaiting: { label: 'Pending', icon: Clock3, look: 'bg-amber-50 text-amber-700 ring-amber-200' },
}

function Approval({ who, status }) {
  const look = APPROVAL[status] ?? APPROVAL.awaiting
  const Icon = look.icon
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ring-inset ${look.look}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      {who}: {look.label}
    </span>
  )
}

function Figure({ label, value, dot }) {
  return (
    <div className="rounded-2xl bg-white/80 px-4 py-3 ring-1 ring-slate-200">
      <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-500">
        <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
        {label}
      </p>
      <p className="font-display mt-1 text-lg font-extrabold tabular-nums text-slate-900">{value}</p>
    </div>
  )
}

function InvoiceButton({ entry, onDownload, busy }) {
  if (!entry.invoice_available) {
    return (
      <span
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400"
        title="Ready once Finance and the Operation Coordinator have approved"
      >
        <Lock className="h-3.5 w-3.5" aria-hidden="true" />
        Invoice after approval
      </span>
    )
  }
  return (
    <Button variant="secondary" onClick={() => onDownload(entry)} disabled={busy}>
      <Download className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
      {busy ? 'Preparing…' : 'Download invoice'}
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
      <EmptyState
        icon={Receipt}
        title="No orders yet"
        actions={
          <Button className="h-11 px-6" onClick={() => navigate('/my/student/discover')}>
            Discover courses
          </Button>
        }
      >
        Courses you buy, and every payment for them, show up here.
      </EmptyState>
    )
  }

  const entries = [...payments.entries].reverse()
  const fee = Number(payments.fee) || 0
  const verified = fee ? (Number(payments.approved_amount) / fee) * 100 : 0
  return (
    <div className="space-y-8">
      <section className="rounded-[28px] bg-linear-to-br from-brand-100 via-brand-50 to-white p-6 ring-1 ring-brand-100 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-xs font-bold uppercase tracking-wider text-brand-600">Your course</p>
            <p className="font-display mt-1 text-xl font-extrabold text-slate-900 sm:text-2xl">
              {payments.course_name ?? 'Your course'}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {page.my_courses[0] && <CourseStatusBadge status={page.my_courses[0].approval_status} />}
              {payments.plan_label && <span className="text-sm text-slate-500">{payments.plan_label}</span>}
            </div>
          </div>
          {page.next_payment && (
            <Button className="h-11 px-6" onClick={() => setPaying(true)}>
              Pay {formatExactCurrency(page.next_payment.total)}
            </Button>
          )}
        </div>

        <div className="mt-6">
          <p className="mb-2 text-sm font-semibold text-slate-700">Fee paid & verified</p>
          <ProgressBar value={verified} label="Fee paid and verified" />
        </div>

        <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Figure label="Course fee" value={formatExactCurrency(payments.fee)} dot="bg-slate-400" />
          <Figure label="Verified" value={formatExactCurrency(payments.approved_amount)} dot="bg-emerald-500" />
          <Figure label="Being verified" value={formatExactCurrency(payments.awaiting_amount)} dot="bg-amber-400" />
          <Figure label="Pending" value={formatExactCurrency(payments.pending_amount)} dot="bg-red-500" />
        </div>
        {Number(payments.pending_amount) > 0 && payments.balance_due_at && (
          <p className="mt-4 text-sm text-slate-600">
            Next payment due by <strong className="font-semibold">{formatDate(payments.balance_due_at)}</strong>.
          </p>
        )}
        {!page.next_payment && payments.blocked_reason && (
          <p className="mt-4 text-sm text-slate-600">{payments.blocked_reason}</p>
        )}
      </section>

      <section>
        <h2 className="font-display text-lg font-extrabold text-slate-900">Payments</h2>
        <p className="mt-1 text-sm text-slate-500">
          Every payment is approved by the Finance team and the Operation Coordinator. Its invoice can be downloaded once both
          have approved it.
        </p>
        {entries.length ? (
          <ul className="mt-4 space-y-3">
            {entries.map((entry) => {
              const gst = Number(entry.gst_amount ?? 0)
              const done = entry.invoice_available
              return (
                <li
                  key={entry.index}
                  className="flex flex-col gap-4 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center"
                >
                  <span
                    className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${
                      done ? 'bg-emerald-100 text-emerald-700' : 'bg-brand-100 text-brand-600'
                    }`}
                  >
                    <Receipt className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                      <p className="font-bold text-slate-900">{entry.label}</p>
                      <p className="font-display text-lg font-extrabold tabular-nums text-slate-900">
                        {formatExactCurrency(Number(entry.amount) + gst)}
                      </p>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {entry.payment_type === 'emi' && payments.payment_plan === 'two_shot'
                        ? 'Half Payment'
                        : (STUDENT_PAYMENT_TYPE_LABELS[entry.payment_type] ?? 'Payment')}
                      {` · ${formatDate(entry.paid_at)}`}
                      {` · ${INSTALLMENT_MODE_LABELS[entry.mode] ?? '—'}`}
                      {gst > 0 && ` · incl. ${formatExactCurrency(gst)} GST`}
                    </p>
                    {(entry.transaction_id || entry.invoice_number) && (
                      <p className="mt-0.5 font-mono text-xs text-slate-400">
                        {[entry.transaction_id, entry.invoice_number].filter(Boolean).join(' · ')}
                      </p>
                    )}
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <Approval who="Finance" status={entry.status} />
                      <Approval who="Operation Coordinator" status={entry.coordinator_approved_at ? 'approved' : 'awaiting'} />
                    </div>
                    {entry.rejected_reason && <p className="mt-2 text-xs text-red-600">{entry.rejected_reason}</p>}
                  </div>
                  <div className="sm:pl-2">
                    <InvoiceButton
                      entry={entry}
                      onDownload={(row) => invoice.mutate(row)}
                      busy={invoice.isPending && invoice.variables?.index === entry.index}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="mt-4 rounded-3xl border border-dashed border-slate-300 bg-white/60 p-8 text-center text-sm text-slate-500">
            No payments yet.
          </p>
        )}
        <ErrorMessage message={invoice.error && getApiErrorMessage(invoice.error)} />
      </section>

      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
