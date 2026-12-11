import { useQueryClient } from '@tanstack/react-query'
import { FlaskConical, RotateCcw } from 'lucide-react'
import { gstOn } from '@/utils/leadPayment'
import { StudentLinkView } from '@/pages/public/StudentLinkPage'
import { StudentLinkServiceContext } from '@/pages/public/studentLinkServiceContext'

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
          label: 'Installment 1',
          amount: 10000,
          gst_amount: gstOn(10000, GST_RATE),
          mode: 'upi',
          transaction_id: 'UTR4102938475',
          paid_at: day(-15),
          status: 'approved',
          payment_type: 'emi',
          submitted_by_student: true,
        },
      ],
    },
  }
}

// The response the API would send for this state: classes and payments only
// once the terms are signed, and the payment totals worked out from entries.
function toResponse(state) {
  const signed = state.terms_signed
  const p = state.payments
  const sum = (status) => p.entries.filter((e) => e.status === status).reduce((t, e) => t + Number(e.amount), 0)
  const approved = sum('approved')
  const awaiting = sum('awaiting')
  const pending = Math.max(0, p.fee - approved - awaiting)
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
    payments: signed
      ? {
          ...p,
          approved_amount: approved,
          awaiting_amount: awaiting,
          pending_amount: pending,
          can_submit: pending > 0,
          blocked_reason: pending > 0 ? null : 'Your fee is fully paid. Thank you!',
        }
      : null,
  })
}

const fail = (detail) => Object.assign(new Error(detail), { response: { data: { detail } } })
const pause = () => new Promise((resolve) => setTimeout(resolve, 400))

function createDemoService() {
  let state = initialState()
  return {
    reset() {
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
    async submitPayment(_token, { paymentType, amount, mode, transactionId, balanceDueAt }) {
      await pause()
      const pending = toResponse(state).payments.pending_amount
      const paying = paymentType === 'full' ? pending : Number(amount)
      if (!(paying > 0) || paying > pending) throw fail('That amount is more than your pending balance.')
      const entry = {
        label: `Installment ${state.payments.entries.length + 1}`,
        amount: paying,
        gst_amount: gstOn(paying, GST_RATE),
        mode,
        transaction_id: transactionId || null,
        paid_at: day(0),
        status: 'awaiting',
        payment_type: paymentType,
        submitted_by_student: true,
      }
      state = {
        ...state,
        payments: {
          ...state.payments,
          entries: [...state.payments.entries, entry],
          balance_due_at: balanceDueAt || state.payments.balance_due_at,
        },
      }
      return toResponse(state)
    },
  }
}

// One per tab, so the demo keeps its state while you move around the app.
const service = createDemoService()

export function DemoStudentPage() {
  const queryClient = useQueryClient()

  function reset() {
    service.reset()
    queryClient.invalidateQueries({ queryKey: ['student-link', DEMO_TOKEN] })
  }

  const banner = (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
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
  )

  return (
    <StudentLinkServiceContext.Provider value={service}>
      <StudentLinkView token={DEMO_TOKEN} banner={banner} />
    </StudentLinkServiceContext.Provider>
  )
}
