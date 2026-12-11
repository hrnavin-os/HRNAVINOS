import { Badge } from '@/components/ui/Badge'
import { MEDIA_BASE_URL } from '@/constants/config'
import {
  INSTALLMENT_MODE_LABELS,
  PAYMENT_PLAN_LABELS,
  STUDENT_PAYMENT_TYPE_LABELS as PAYMENT_TYPE_LABELS,
} from '@/constants/installmentPaymentModes'
import { formatDate, formatExactCurrency } from '@/utils/formatters'

const STATUS = {
  approved: { tone: 'green', label: 'Verified' },
  rejected: { tone: 'red', label: 'Rejected' },
  awaiting: { tone: 'amber', label: 'Awaiting verification' },
}

function Figure({ label, value, tone = 'text-slate-900' }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
      <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-0.5 text-sm font-semibold tabular-nums ${tone}`}>{value}</p>
    </div>
  )
}

/**
 * A student's fee as their payment ledger holds it: the plan and its EMI
 * breakdown, paid / being verified / pending, and every payment with Finance's
 * verdict on it. Read-only; shared by the student's own link and the staff
 * Student Portal, so both see the same figures.
 */
export function StudentPaymentsPanel({ payments, showProofs = false }) {
  if (!payments) return null
  const plan = payments.plan_label || PAYMENT_PLAN_LABELS[payments.payment_plan] || null
  const installments = payments.plan_installments ?? []

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-700">
        {payments.course_name && <span className="font-medium text-slate-900">{payments.course_name}</span>}
        {plan && (
          <Badge outline tone="blue">
            {plan}
          </Badge>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Figure label="Course fee" value={formatExactCurrency(payments.fee)} />
        <Figure label="Paid (verified)" value={formatExactCurrency(payments.approved_amount)} tone="text-emerald-700" />
        <Figure label="Being verified" value={formatExactCurrency(payments.awaiting_amount)} tone="text-amber-700" />
        <Figure label="Pending" value={formatExactCurrency(payments.pending_amount)} tone="text-red-700" />
      </div>
      {Number(payments.pending_amount) > 0 && payments.balance_due_at && (
        <p className="text-xs text-slate-500">Next payment due by {formatDate(payments.balance_due_at)}.</p>
      )}

      {installments.length > 1 && (
        <div>
          <p className="mb-1 text-xs font-medium text-slate-600">Installment plan</p>
          <ol className="flex flex-wrap gap-1.5">
            {installments.map((amount, index) => (
              <li
                // Position is the identity here: the plan is a fixed list.
                key={index}
                className="rounded-md bg-slate-100 px-2 py-1 text-xs tabular-nums text-slate-700"
              >
                {index + 1}. {formatExactCurrency(amount)}
              </li>
            ))}
          </ol>
        </div>
      )}

      <div>
        <p className="mb-1 text-xs font-medium text-slate-600">Payment history</p>
        {payments.entries.length ? (
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {payments.entries.map((entry, index) => {
              const status = STATUS[entry.status] ?? STATUS.awaiting
              return (
                <li key={`${entry.label}-${index}`} className="px-3 py-2 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0">
                      <p className="font-medium text-slate-900">
                        {entry.label}
                        {entry.payment_type && (
                          <span className="ml-2 text-xs font-normal text-slate-500">
                            {PAYMENT_TYPE_LABELS[entry.payment_type]}
                            {entry.submitted_by_student && ' · submitted by student'}
                          </span>
                        )}
                      </p>
                      <p className="text-xs text-slate-500">
                        {[
                          entry.paid_at && formatDate(entry.paid_at),
                          entry.mode && INSTALLMENT_MODE_LABELS[entry.mode],
                          entry.transaction_id && `Txn ${entry.transaction_id}`,
                        ]
                          .filter(Boolean)
                          .join(' · ')}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="tabular-nums text-slate-900">
                        {formatExactCurrency(entry.amount)}
                        {Number(entry.gst_amount) > 0 && (
                          <span className="ml-1 text-xs text-slate-500">
                            + {formatExactCurrency(entry.gst_amount)} GST
                          </span>
                        )}
                      </span>
                      <Badge tone={status.tone}>{status.label}</Badge>
                    </div>
                  </div>
                  {entry.status === 'rejected' && entry.rejected_reason && (
                    <p className="mt-1 text-xs text-red-700">Reason: {entry.rejected_reason}</p>
                  )}
                  {showProofs && entry.proof_urls?.length > 0 && (
                    <p className="mt-1 flex flex-wrap gap-2 text-xs">
                      {entry.proof_urls.map((url, proofIndex) => (
                        <a
                          key={url}
                          href={`${MEDIA_BASE_URL}${url}`}
                          target="_blank"
                          rel="noreferrer"
                          className="text-brand-600 hover:underline"
                        >
                          Screenshot {proofIndex + 1}
                        </a>
                      ))}
                    </p>
                  )}
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="text-sm text-slate-500">No payments recorded yet.</p>
        )}
      </div>
    </div>
  )
}
