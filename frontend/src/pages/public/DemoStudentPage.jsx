import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell, Check, FlaskConical, Landmark, RotateCcw, UserCheck, UserCog, X } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { INSTALLMENT_MODE_LABELS, STUDENT_PAYMENT_TYPE_LABELS } from '@/constants/installmentPaymentModes'
import { gstOn } from '@/utils/leadPayment'
import { formatDate, formatDateTime, formatExactCurrency } from '@/utils/formatters'
import { StudentLinkView } from '@/pages/public/StudentLinkPage'
import { StudentLinkServiceContext } from '@/pages/public/studentLinkServiceContext'
import { buildDemoInvoicePdf } from '@/pages/public/demoInvoicePdf'

/**
 * /demo-student: the student's own portal (what /s/<token> shows), filled with
 * a made-up "Demo Student" and run entirely in the browser. Nothing is sent to
 * the API or saved: signing the terms, opening recordings and submitting
 * payments all change only this tab's copy, and Reset puts it back.
 */

const DEMO_TOKEN = 'demo-student'
const GST_RATE = 18

// A public-domain sample clip, standing in for a class recording.
const SAMPLE_RECORDING_URL = 'https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4'
const SAMPLE_MEET_URL = 'https://meet.google.com/'

const TERMS_BODY = `1. Attendance
Attend every live class, or watch its recording within 48 hours. Attendance is tracked automatically.

2. Fees
Fees are paid as per the payment plan chosen at admission. Each payment is verified by Finance before it counts as paid. GST at 18% applies to every payment.

3. Conduct
Be respectful to tutors and classmates. Do not share class links or recordings with anyone outside your batch.

4. Placement support
Placement support is available to students who complete the course with at least 75% attendance and have no pending fees.

(This is sample text for the demo page.)`

const day = (offset) => {
  const date = new Date()
  date.setDate(date.getDate() + offset)
  return date.toISOString().slice(0, 10)
}

function initialState() {
  return {
    name: 'Demo Student',
    student_code: 'HRN-DEMO-001',
    batch_name: 'Demo Batch - Weekday Evening',
    course_name: 'HR Generalist Program',
    terms_signed: false,
    terms_accepted_at: null,
    terms_title: 'Terms & Conditions',
    terms_body: TERMS_BODY,
    classes: [
      { id: 'demo-1', sequence: 1, title: 'Introduction to HR', held_on: day(-14), start_time: '19:00', watched: true },
      { id: 'demo-2', sequence: 2, title: 'Recruitment & Selection', held_on: day(-10), start_time: '19:00', watched: false },
      { id: 'demo-3', sequence: 3, title: 'Onboarding & Induction', held_on: day(-7), start_time: '19:00', watched: false },
      { id: 'demo-4', sequence: 4, title: 'Payroll Basics', held_on: day(-3), start_time: '19:00', watched: false },
      { id: 'demo-5', sequence: 5, title: 'Labour Law Essentials', held_on: day(0), start_time: '19:00', live: true },
      { id: 'demo-6', sequence: 6, title: 'Performance Management', held_on: day(4), start_time: '19:00' },
    ],
    payments: {
      course_name: 'HR Generalist Program',
      payment_plan: 'emi_6_weeks',
      plan_label: null,
      plan_installments: [10000, 10000, 10000],
      fee: 30000,
      gst_rate: GST_RATE,
      balance_due_at: day(7),
      entries: [
        {
          id: 'pay-1',
          label: 'Installment 1',
          amount: 10000,
          gst_amount: gstOn(10000, GST_RATE),
          mode: 'upi',
          transaction_id: 'UTR4102938475',
          paid_at: day(-15),
          status: 'approved',
          payment_type: 'emi',
          submitted_by_student: true,
          decided_at: day(-14),
          decided_by: 'Finance',
        },
      ],
    },
    // What Finance and the HR Coordinator have been sent, newest first.
    notifications: [],
  }
}


const sumOf = (entries, status) =>
  entries.filter((e) => e.status === status).reduce((total, e) => total + Number(e.amount), 0)

// The response the API would send for this state: classes and payments only
// once the terms are signed, and the payment totals worked out from entries.
// `demo` is extra, for the Finance / Coordinator panels; the student page
// ignores it.
function toResponse(state) {
  const signed = state.terms_signed
  const p = state.payments
  const approved = sumOf(p.entries, 'approved')
  const awaiting = sumOf(p.entries, 'awaiting')
  const pending = Math.max(0, p.fee - approved - awaiting)
  const payments = {
    ...p,
    entries: p.entries.map((e, index) => ({
      ...e,
      index,
      invoice_available: e.status === 'approved' && Boolean(e.coordinator_approved_at),
    })),
    approved_amount: approved,
    awaiting_amount: awaiting,
    pending_amount: pending,
    can_submit: pending > 0,
    blocked_reason: pending > 0 ? null : 'Your fee is fully paid. Thank you!',
  }
  return structuredClone({
    ...state,
    classes: signed
      ? state.classes.map((c) => ({
          id: c.id,
          sequence: c.sequence,
          title: c.title,
          held_on: c.held_on,
          start_time: c.start_time,
          meet_url: c.live ? SAMPLE_MEET_URL : null,
          has_recording: c.held_on < day(0),
          watched: Boolean(c.watched),
        }))
      : [],
    payments: signed ? payments : null,
    demo: {
      payments,
      notifications: state.notifications,
      recordings_held: state.classes.filter((c) => c.held_on < day(0)).length,
      recordings_watched: state.classes.filter((c) => c.watched).length,
    },
  })
}

const fail = (detail) => Object.assign(new Error(detail), { response: { data: { detail } } })
const pause = (ms = 400) => new Promise((resolve) => setTimeout(resolve, ms))
let nextId = 100

function createDemoService() {
  let state = initialState()

  function notify(to, text) {
    state = {
      ...state,
      notifications: [{ id: `n-${nextId++}`, to, text, at: new Date().toISOString() }, ...state.notifications],
    }
  }

  function decide(entryId, change) {
    const entry = state.payments.entries.find((e) => e.id === entryId)
    if (!entry || entry.status !== 'awaiting') throw fail('This payment has already been decided.')
    state = {
      ...state,
      payments: {
        ...state.payments,
        entries: state.payments.entries.map((e) =>
          e.id === entryId ? { ...e, ...change, decided_at: new Date().toISOString(), decided_by: 'Finance' } : e,
        ),
      },
    }
    return entry
  }

  return {
    reset() {
      state.payments.entries.forEach((e) => e.proof_url && URL.revokeObjectURL(e.proof_url))
      state = initialState()
    },
    async get() {
      await pause()
      return toResponse(state)
    },
    async acceptTerms(_token, { signedName, agreed }) {
      await pause()
      if (!agreed) throw fail('Please tick the box to agree to the terms.')
      if (signedName.trim().length < 2) throw fail('Please type your full name.')
      state = { ...state, terms_signed: true, terms_accepted_at: new Date().toISOString() }
      return toResponse(state)
    },
    async openRecording(_token, sessionId) {
      await pause()
      state = {
        ...state,
        classes: state.classes.map((c) => (c.id === sessionId ? { ...c, watched: true } : c)),
      }
      return SAMPLE_RECORDING_URL
    },
    async submitPayment(_token, { paymentType, amount, mode, transactionId, balanceDueAt, file }) {
      await pause()
      const pending = toResponse(state).payments.pending_amount
      const paying = paymentType === 'full' ? pending : Number(amount)
      if (!(paying > 0) || paying > pending) throw fail('That amount is more than your pending balance.')
      const entry = {
        id: `pay-${nextId++}`,
        label: `Installment ${state.payments.entries.length + 1}`,
        amount: paying,
        gst_amount: gstOn(paying, GST_RATE),
        mode,
        transaction_id: transactionId || null,
        paid_at: day(0),
        status: 'awaiting',
        payment_type: paymentType,
        submitted_by_student: true,
        // The screenshot stays in this tab, for Finance to open.
        proof_url: file ? URL.createObjectURL(file) : null,
      }
      state = {
        ...state,
        payments: {
          ...state.payments,
          entries: [...state.payments.entries, entry],
          balance_due_at: balanceDueAt || state.payments.balance_due_at,
        },
      }
      // The same two notices the real submit sends.
      const text = `${state.name} submitted ${STUDENT_PAYMENT_TYPE_LABELS[paymentType]} of ${formatExactCurrency(
        paying,
      )} (${INSTALLMENT_MODE_LABELS[mode]}) - awaiting verification.`
      notify('finance', text)
      notify('coordinator', text)
      return toResponse(state)
    },
    // What Finance does in Income Approvals.
    async approvePayment(entryId) {
      await pause(250)
      const entry = decide(entryId, { status: 'approved' })
      notify('coordinator', `Finance verified ${entry.label} (${formatExactCurrency(entry.amount)}) for ${state.name}.`)
    },
    // What the HR Coordinator does in the Student Portal.
    async coordinatorApprove(entryId) {
      await pause(250)
      const entry = state.payments.entries.find((e) => e.id === entryId)
      if (!entry || entry.status === 'rejected') throw fail('A rejected payment cannot be approved.')
      if (entry.coordinator_approved_at) throw fail('Already approved by the coordinator.')
      state = {
        ...state,
        payments: {
          ...state.payments,
          entries: state.payments.entries.map((e) =>
            e.id === entryId
              ? { ...e, coordinator_approved_at: new Date().toISOString(), coordinator_approved_by_name: 'HR Coordinator' }
              : e,
          ),
        },
      }
      notify('finance', `HR Coordinator approved ${entry.label} (${formatExactCurrency(entry.amount)}) for ${state.name}.`)
    },
    // The student's Download invoice: only once Finance and the coordinator
    // have both approved. Built in the browser, like everything in the demo.
    async invoicePdf(_token, index) {
      await pause(250)
      const entry = state.payments.entries[index]
      if (!entry || entry.status !== 'approved' || !entry.coordinator_approved_at) {
        throw fail('The invoice is available once Finance and the coordinator have approved this payment.')
      }
      if (!entry.invoice_number) {
        entry.invoice_number = `INV-DEMO-${String(index + 1).padStart(4, '0')}`
      }
      const blob = buildDemoInvoicePdf({
        invoiceNumber: entry.invoice_number,
        studentName: state.name,
        studentCode: state.student_code,
        course: state.course_name,
        label: entry.label,
        paidAt: entry.paid_at,
        mode: INSTALLMENT_MODE_LABELS[entry.mode],
        transactionId: entry.transaction_id,
        amount: Number(entry.amount),
        gstRate: GST_RATE,
        gstAmount: Number(entry.gst_amount),
        financeBy: entry.decided_by,
        coordinatorBy: entry.coordinator_approved_by_name,
      })
      return { blob, filename: `invoice-${entry.invoice_number}.pdf` }
    },
    async rejectPayment(entryId, reason) {
      await pause(250)
      if (!reason.trim()) throw fail('Please give a reason for rejecting.')
      const entry = decide(entryId, { status: 'rejected', rejected_reason: reason.trim() })
      notify(
        'coordinator',
        `Finance rejected ${entry.label} (${formatExactCurrency(entry.amount)}) for ${state.name}: ${reason.trim()}`,
      )
    },
  }
}

// One per tab, so the demo keeps its state while you move around the app.
const service = createDemoService()
const QUERY_KEY = ['student-link', DEMO_TOKEN]

const STATUS = {
  approved: { tone: 'green', label: 'Verified' },
  rejected: { tone: 'red', label: 'Rejected' },
  awaiting: { tone: 'amber', label: 'Awaiting verification' },
}

function PaymentLine({ entry, children }) {
  const status = STATUS[entry.status]
  return (
    <li className="space-y-2 px-3 py-2.5 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="font-medium text-slate-900">
            {entry.label}
            <span className="ml-2 text-xs font-normal text-slate-500">
              {STUDENT_PAYMENT_TYPE_LABELS[entry.payment_type]}
            </span>
          </p>
          <p className="text-xs text-slate-500">
            {[
              formatDate(entry.paid_at),
              INSTALLMENT_MODE_LABELS[entry.mode],
              entry.transaction_id && `Txn ${entry.transaction_id}`,
            ]
              .filter(Boolean)
              .join(' · ')}
            {entry.proof_url && (
              <a href={entry.proof_url} target="_blank" rel="noreferrer" className="ml-2 text-brand-600 hover:underline">
                View screenshot
              </a>
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="tabular-nums text-slate-900">
            {formatExactCurrency(entry.amount)}
            <span className="ml-1 text-xs text-slate-500">+ {formatExactCurrency(entry.gst_amount)} GST</span>
          </span>
          <Badge tone={status.tone}>{status.label}</Badge>
        </div>
      </div>
      {entry.status === 'rejected' && entry.rejected_reason && (
        <p className="text-xs text-red-700">Reason: {entry.rejected_reason}</p>
      )}
      {entry.status !== 'rejected' && (
        <p className={`text-xs ${entry.coordinator_approved_at ? 'text-emerald-700' : 'text-amber-700'}`}>
          {entry.coordinator_approved_at ? 'Coordinator approved' : 'Awaiting coordinator approval'}
          {entry.status === 'approved' && entry.coordinator_approved_at && ' · invoice available to the student'}
        </p>
      )}
      {children}
    </li>
  )
}

function FinanceDecision({ entry, onDone }) {
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  async function run(action) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await onDone()
    } catch (exc) {
      setError(exc.message)
    } finally {
      setBusy(false)
    }
  }

  if (rejecting) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <input
          autoFocus
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Reason, e.g. amount on screenshot doesn't match"
          className="h-9 min-w-0 flex-1 rounded-md border border-slate-300 px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
        />
        <Button variant="danger" disabled={busy} onClick={() => run(() => service.rejectPayment(entry.id, reason))}>
          Confirm reject
        </Button>
        <Button variant="ghost" disabled={busy} onClick={() => setRejecting(false)}>
          Cancel
        </Button>
        {error && <p className="w-full text-xs text-red-700">{error}</p>}
      </div>
    )
  }
  return (
    <div className="flex flex-wrap gap-2">
      <Button disabled={busy} onClick={() => run(() => service.approvePayment(entry.id))}>
        <Check className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        Approve
      </Button>
      <Button variant="secondary" disabled={busy} onClick={() => setRejecting(true)}>
        <X className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        Reject
      </Button>
      {error && <p className="w-full text-xs text-red-700">{error}</p>}
    </div>
  )
}

function Notifications({ items }) {
  return (
    <div>
      <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-slate-600">
        <Bell className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
        Notifications
      </p>
      {items.length ? (
        <ul className="max-h-40 space-y-1 overflow-y-auto">
          {items.map((n) => (
            <li key={n.id} className="rounded-md bg-white px-2.5 py-1.5 text-xs text-slate-700 ring-1 ring-slate-200">
              {n.text}
              <span className="ml-1 text-slate-400">· {formatDateTime(n.at)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-slate-500">None yet. Submit a payment below as the student to send one.</p>
      )}
    </div>
  )
}

function FinancePanel({ demo, onDone }) {
  const entries = demo.payments.entries
  const awaiting = entries.filter((e) => e.status === 'awaiting')
  const decided = entries.filter((e) => e.status !== 'awaiting')
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-600">
        As <span className="font-semibold">Finance</span> in Income Approvals: verify the payments the student
        submits. Approving moves the amount to <em>Paid (verified)</em>; rejecting sends it back to{' '}
        <em>Pending</em> with your reason, and the student can pay again.
      </p>
      <Notifications items={demo.notifications.filter((n) => n.to === 'finance')} />
      <div>
        <p className="mb-1 text-xs font-medium text-slate-600">Awaiting verification ({awaiting.length})</p>
        {awaiting.length ? (
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
            {awaiting.map((entry) => (
              <PaymentLine key={entry.id} entry={entry}>
                <FinanceDecision entry={entry} onDone={onDone} />
              </PaymentLine>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-slate-500">Nothing to verify.</p>
        )}
      </div>
      {decided.length > 0 && (
        <div>
          <p className="mb-1 text-xs font-medium text-slate-600">Already decided</p>
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
            {decided.map((entry) => (
              <PaymentLine key={entry.id} entry={entry} />
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function Fact({ label, value, tone = 'text-slate-900' }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
      <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{label}</p>
      <p className={`mt-0.5 text-sm font-semibold tabular-nums ${tone}`}>{value}</p>
    </div>
  )
}

function CoordinatorApprove({ entry, onDone }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  async function approve() {
    setBusy(true)
    setError(null)
    try {
      await service.coordinatorApprove(entry.id)
      await onDone()
    } catch (exc) {
      setError(exc.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="flex flex-wrap gap-2">
      <Button variant="approve" disabled={busy} onClick={approve}>
        <UserCheck className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        Approve
      </Button>
      {error && <p className="w-full text-xs text-red-700">{error}</p>}
    </div>
  )
}

function CoordinatorPanel({ page, onDone }) {
  const { demo } = page
  const p = demo.payments
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-600">
        As the <span className="font-semibold">HR Coordinator</span> in the Student Portal: approve each payment.
        Once both Finance and you have approved it, the student can download its invoice from their Payments
        section below.
      </p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Fact
          label="Terms"
          value={page.terms_signed ? 'Signed' : 'Not signed'}
          tone={page.terms_signed ? 'text-emerald-700' : 'text-red-700'}
        />
        <Fact label="Recordings watched" value={`${demo.recordings_watched} / ${demo.recordings_held}`} />
        <Fact label="Paid (verified)" value={formatExactCurrency(p.approved_amount)} tone="text-emerald-700" />
        <Fact label="Pending" value={formatExactCurrency(p.pending_amount)} tone="text-red-700" />
      </div>
      <Notifications items={demo.notifications.filter((n) => n.to === 'coordinator')} />
      <div>
        <p className="mb-1 text-xs font-medium text-slate-600">Payments</p>
        <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white">
          {p.entries.map((entry) => (
            <PaymentLine key={entry.id} entry={entry}>
              {entry.status !== 'rejected' && !entry.coordinator_approved_at && (
                <CoordinatorApprove entry={entry} onDone={onDone} />
              )}
            </PaymentLine>
          ))}
        </ul>
      </div>
    </div>
  )
}

const ROLES = [
  { key: 'finance', label: 'Finance', icon: Landmark },
  { key: 'coordinator', label: 'HR Coordinator', icon: UserCog },
]

/** The bar at the top of the demo: who you are checking it as, and Reset. */
function DemoControls() {
  const queryClient = useQueryClient()
  const [role, setRole] = useState('finance')
  // The same query as the student page below, so the two stay in step.
  const { data: page } = useQuery({ queryKey: QUERY_KEY, queryFn: () => service.get(), retry: false })

  async function refresh() {
    queryClient.setQueryData(QUERY_KEY, await service.get())
  }

  function reset() {
    service.reset()
    queryClient.invalidateQueries({ queryKey: QUERY_KEY })
  }

  const awaitingCount = page?.demo.payments.entries.filter((e) => e.status === 'awaiting').length ?? 0
  const coordinatorCount =
    page?.demo.payments.entries.filter((e) => e.status !== 'rejected' && !e.coordinator_approved_at).length ?? 0
  const counts = { finance: awaitingCount, coordinator: coordinatorCount }

  return (
    <div className="mb-6 overflow-hidden rounded-xl border border-amber-200 bg-amber-50/60">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 px-3 py-2 text-xs text-amber-800">
        <span className="inline-flex items-center gap-1.5">
          <FlaskConical className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
          Demo mode: sample data only. Nothing you do here is saved.
        </span>
        <button
          type="button"
          onClick={reset}
          className="inline-flex items-center gap-1 font-medium text-amber-900 hover:underline"
        >
          <RotateCcw className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
          Reset demo
        </button>
      </div>

      <div className="px-3 pt-3">
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Check it as</p>
        <div className="flex flex-wrap gap-2" role="tablist">
          {ROLES.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={role === key}
              onClick={() => setRole(role === key ? null : key)}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium ring-1 ${
                role === key
                  ? 'bg-brand-600 text-white ring-brand-600'
                  : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'
              }`}
            >
              <Icon className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              {label}
              {counts[key] > 0 && (
                <span className="rounded-full bg-amber-500 px-1.5 text-[11px] font-semibold text-white">
                  {counts[key]}
                </span>
              )}
            </button>
          ))}
        </div>
      </div>

      <div className="p-3">
        {!page ? null : role === 'finance' ? (
          <FinancePanel demo={page.demo} onDone={refresh} />
        ) : role === 'coordinator' ? (
          <CoordinatorPanel page={page} onDone={refresh} />
        ) : (
          <p className="text-xs text-slate-500">Pick a role to open its panel. The student&rsquo;s page is below.</p>
        )}
      </div>

      <p className="border-t border-amber-200 bg-white/60 px-3 py-1.5 text-xs font-medium text-slate-600">
        Student view ↓
      </p>
    </div>
  )
}

export function DemoStudentPage() {
  return (
    <StudentLinkServiceContext.Provider value={service}>
      <StudentLinkView token={DEMO_TOKEN} banner={<DemoControls />} />
    </StudentLinkServiceContext.Provider>
  )
}
