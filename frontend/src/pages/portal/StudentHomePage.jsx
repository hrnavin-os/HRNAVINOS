import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BookOpen,
  CheckCircle2,
  Clock,
  CreditCard,
  IdCard,
  Landmark,
  ShieldCheck,
  Smartphone,
  Upload,
} from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Badge } from '@/components/ui/Badge'
import { Modal } from '@/components/ui/Modal'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { StudentPaymentsPanel } from '@/components/studentPortal/StudentPaymentsPanel'
import { myPortalService } from '@/services/myPortalService'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatDateTime, formatExactCurrency } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'

const QUERY_KEY = ['my-student']
const OPTION_LABELS = { full: 'Full Payment', emi: 'EMI' }
const PAY_METHODS = [
  { value: 'upi', label: 'UPI', icon: Smartphone },
  { value: 'card', label: 'Card', icon: CreditCard },
  { value: 'netbanking', label: 'Net Banking', icon: Landmark },
]
// Screenshots only: Finance opens the proof as an image.
const SCREENSHOT_TYPES = 'image/jpeg,image/png,image/webp'

function demoTransactionId() {
  const random = crypto.getRandomValues(new Uint32Array(2))
  return `DEMO${Array.from(random, (n) => n.toString(36).toUpperCase()).join('')}`.slice(0, 18)
}

function Section({ title, icon: Icon, children, aside }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900">
          {Icon && <Icon className="h-5 w-5 text-brand-600" strokeWidth={2} aria-hidden="true" />}
          {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  )
}

// ---------- Buying a course ----------

function OptionCard({ selected, onSelect, title, price, detail }) {
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`w-full rounded-xl border p-4 text-left transition ${
        selected ? 'border-brand-500 bg-brand-50 ring-1 ring-brand-500' : 'border-slate-200 bg-white hover:border-slate-300'
      }`}
    >
      <p className="text-sm font-semibold text-slate-900">{title}</p>
      <p className="mt-1 text-lg font-bold tabular-nums text-brand-700">{price}</p>
      <p className="mt-1 text-xs text-slate-500">{detail}</p>
    </button>
  )
}

function BuyModal({ course, onClose, onBought }) {
  const queryClient = useQueryClient()
  const [programValue, setProgramValue] = useState(course.programs[0]?.value ?? '')
  const [option, setOption] = useState(course.full ? 'full' : 'emi')
  const buy = useMutation({
    mutationFn: () => myPortalService.purchase({ courseCode: course.code, programValue, option }),
    onSuccess: (page) => {
      queryClient.setQueryData(QUERY_KEY, page)
      onBought(page)
    },
  })

  return (
    <Modal isOpen title={`Buy: ${course.title}`} onClose={onClose} maxWidth="max-w-xl">
      <div className="space-y-4">
        {course.programs.length > 1 && (
          <fieldset>
            <legend className="mb-2 text-xs font-medium text-slate-600">Program</legend>
            <div className="space-y-2">
              {course.programs.map((program) => (
                <label key={program.value} className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="radio"
                    name="program"
                    checked={programValue === program.value}
                    onChange={() => setProgramValue(program.value)}
                    className="h-4 w-4 text-brand-600 focus:ring-brand-500"
                  />
                  {program.name}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        <div>
          <p className="mb-2 text-xs font-medium text-slate-600">How would you like to pay?</p>
          <div className="grid gap-3 sm:grid-cols-2">
            {course.full && (
              <OptionCard
                selected={option === 'full'}
                onSelect={() => setOption('full')}
                title="Full Payment"
                price={formatExactCurrency(course.full.total)}
                detail={`Pay once. After placement: ${course.full.after_placement}`}
              />
            )}
            {course.emi && (
              <OptionCard
                selected={option === 'emi'}
                onSelect={() => setOption('emi')}
                title="EMI"
                price={`${formatExactCurrency(course.emi.installments[0])} / week`}
                detail={`${course.emi.summary} · ${course.emi.installments.length} installments, ${formatExactCurrency(course.emi.total)} in all`}
              />
            )}
          </div>
          <p className="mt-2 text-xs text-slate-500">18% GST is added to every payment.</p>
        </div>

        <ErrorMessage message={buy.error && getApiErrorMessage(buy.error)} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => buy.mutate()} disabled={!programValue || buy.isPending}>
            {buy.isPending ? 'Please wait…' : `Continue with ${OPTION_LABELS[option]}`}
          </Button>
        </div>
      </div>
    </Modal>
  )
}

// ---------- The dummy payment, its confirmation and the screenshot ----------

function GatewayStep({ due, onPaid }) {
  const [method, setMethod] = useState('upi')
  const [processing, setProcessing] = useState(false)

  // A demo gateway: nothing is charged. A short pause stands in for the bank.
  useEffect(() => {
    if (!processing) return undefined
    const timer = setTimeout(
      () => onPaid({ method, transactionId: demoTransactionId(), paidAt: new Date().toISOString() }),
      1500,
    )
    return () => clearTimeout(timer)
  }, [processing, method, onPaid])

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
        Demo payment: no money is charged. Use it to try the payment flow.
      </div>
      <div className="rounded-xl bg-slate-50 p-4">
        <div className="flex justify-between text-sm text-slate-600">
          <span>Course fee ({due.payment_type === 'full' ? 'Full Payment' : 'EMI installment'})</span>
          <span className="tabular-nums">{formatExactCurrency(due.amount)}</span>
        </div>
        <div className="mt-1 flex justify-between text-sm text-slate-600">
          <span>GST (18%)</span>
          <span className="tabular-nums">{formatExactCurrency(due.gst_amount)}</span>
        </div>
        <div className="mt-2 flex justify-between border-t border-slate-200 pt-2 text-base font-semibold text-slate-900">
          <span>Total</span>
          <span className="tabular-nums">{formatExactCurrency(due.total)}</span>
        </div>
      </div>
      <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Payment method">
        {PAY_METHODS.map(({ value, label, icon: Icon }) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={method === value}
            onClick={() => setMethod(value)}
            className={`flex flex-col items-center gap-1 rounded-lg border px-2 py-3 text-xs font-medium ${
              method === value ? 'border-brand-500 bg-brand-50 text-brand-700 ring-1 ring-brand-500' : 'border-slate-200 text-slate-600'
            }`}
          >
            <Icon className="h-5 w-5" strokeWidth={2} aria-hidden="true" />
            {label}
          </button>
        ))}
      </div>
      <Button className="w-full" onClick={() => setProcessing(true)} disabled={processing}>
        {processing ? 'Processing payment…' : `Pay ${formatExactCurrency(due.total)}`}
      </Button>
    </div>
  )
}

function SuccessStep({ due, receipt, page, onSubmitted }) {
  const queryClient = useQueryClient()
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)

  useEffect(() => {
    if (!file) {
      setPreview(null)
      return undefined
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const submit = useMutation({
    mutationFn: () => myPortalService.pay({ mode: receipt.method, transactionId: receipt.transactionId, file }),
    onSuccess: (updated) => {
      queryClient.setQueryData(QUERY_KEY, updated)
      onSubmitted()
    },
  })
  const methodLabel = PAY_METHODS.find((m) => m.value === receipt.method)?.label

  return (
    <div className="space-y-4">
      {/* The message the student takes a screenshot of. */}
      <div className="rounded-xl border-2 border-emerald-300 bg-emerald-50 p-5 text-center">
        <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" strokeWidth={2} aria-hidden="true" />
        <p className="mt-2 text-lg font-bold text-emerald-800">Payment Successful</p>
        <p className="text-2xl font-bold tabular-nums text-slate-900">{formatExactCurrency(due.total)}</p>
        <dl className="mx-auto mt-3 max-w-xs space-y-1 text-left text-xs text-slate-700">
          {[
            ['Student', page.name],
            ['Student ID', page.student_code],
            ['Course', page.payments?.course_name],
            ['Payment', due.payment_type === 'full' ? 'Full Payment' : 'EMI installment'],
            ['Paid by', methodLabel],
            ['Transaction ID', receipt.transactionId],
            ['Date', formatDateTime(receipt.paidAt)],
          ]
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label} className="flex justify-between gap-3">
                <dt className="text-slate-500">{label}</dt>
                <dd className="font-medium">{value}</dd>
              </div>
            ))}
        </dl>
      </div>

      <div className="rounded-lg border border-brand-200 bg-brand-50 p-3 text-sm text-brand-800">
        <p className="font-semibold">Next: take a screenshot of the message above and upload it.</p>
        <p className="mt-1 text-xs">
          It goes to the Finance team and the HR Coordinator to approve. Your invoice is ready to download once both have
          approved it.
        </p>
      </div>

      <label className="block">
        <span className="mb-1 block text-xs font-medium text-slate-600">
          Payment screenshot <span className="text-red-500">*</span>
        </span>
        <input
          type="file"
          accept={SCREENSHOT_TYPES}
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700 hover:file:bg-slate-200"
        />
      </label>
      {preview && (
        <img
          src={preview}
          alt="Preview of your payment screenshot"
          className="max-h-64 rounded-md border border-slate-200 bg-white object-contain"
        />
      )}
      <ErrorMessage message={submit.error && getApiErrorMessage(submit.error)} />
      <Button className="w-full" onClick={() => submit.mutate()} disabled={!file || submit.isPending}>
        <Upload className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        {submit.isPending ? 'Uploading…' : 'Upload screenshot for approval'}
      </Button>
    </div>
  )
}

function SubmittedStep({ onClose }) {
  return (
    <div className="space-y-4 text-center">
      <ShieldCheck className="mx-auto h-12 w-12 text-brand-600" strokeWidth={2} aria-hidden="true" />
      <p className="text-base font-semibold text-slate-900">Sent for approval</p>
      <p className="text-sm text-slate-600">
        The Finance team and the HR Coordinator have been notified. You can follow it under My Payments, and download
        your invoice there once both have approved it.
      </p>
      <Button onClick={onClose}>Done</Button>
    </div>
  )
}

function PaymentModal({ page, onClose }) {
  // The amount is fixed when the modal opens, so a refetch behind it can't
  // change what the confirmation says was paid.
  const [due] = useState(page.next_payment)
  const [receipt, setReceipt] = useState(null)
  const [submitted, setSubmitted] = useState(false)
  // Closing before the screenshot is uploaded loses the receipt; say so.
  const step = submitted ? 'done' : receipt ? 'success' : 'gateway'
  const titles = { gateway: 'Payment', success: 'Payment confirmation', done: 'Payment submitted' }

  function close() {
    if (step === 'success' && !window.confirm('Your screenshot has not been uploaded yet. Close anyway?')) return
    onClose()
  }

  return (
    <Modal isOpen title={titles[step]} onClose={close} maxWidth="max-w-md">
      {step === 'gateway' && <GatewayStep due={due} onPaid={setReceipt} />}
      {step === 'success' && (
        <SuccessStep due={due} receipt={receipt} page={page} onSubmitted={() => setSubmitted(true)} />
      )}
      {step === 'done' && <SubmittedStep onClose={onClose} />}
    </Modal>
  )
}

// ---------- The page ----------

function CourseCard({ course, canBuy, onBuy }) {
  return (
    <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-4">
      <p className="text-sm font-semibold text-slate-900">{course.title}</p>
      <ul className="mt-1 space-y-0.5 text-xs text-slate-500">
        {course.programs.map((program) => (
          <li key={program.value}>{program.name}</li>
        ))}
      </ul>
      <div className="mt-3 space-y-1 text-sm">
        {course.full && (
          <p className="flex justify-between gap-2">
            <span className="text-slate-600">Full Payment</span>
            <span className="font-semibold tabular-nums text-slate-900">{formatExactCurrency(course.full.total)}</span>
          </p>
        )}
        {course.emi && (
          <p className="flex justify-between gap-2">
            <span className="text-slate-600">EMI</span>
            <span className="font-semibold tabular-nums text-slate-900">
              {formatExactCurrency(course.emi.installments[0])}/week
            </span>
          </p>
        )}
        <p className="text-[11px] text-slate-400">After placement: {course.after_placement_fee}</p>
      </div>
      <Button className="mt-4 w-full" onClick={onBuy} disabled={!canBuy}>
        Buy
      </Button>
    </div>
  )
}

export function StudentHomePage() {
  const query = useQuery({ queryKey: QUERY_KEY, queryFn: myPortalService.student })
  const [buying, setBuying] = useState(null)
  const [paying, setPaying] = useState(false)
  const invoice = useMutation({
    mutationFn: (entry) => myPortalService.invoicePdf(entry.index),
    onSuccess: saveBlob,
  })

  if (query.isLoading) {
    return (
      <div className="py-12">
        <LoadingSpinner />
      </div>
    )
  }
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const payments = page.payments
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold text-slate-900">Hi, {page.name}</h1>
        {page.student_code && (
          <span className="inline-flex items-center gap-1.5 rounded-md bg-brand-50 px-2.5 py-1 text-sm text-brand-800">
            <IdCard className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
            <span className="font-mono font-semibold">{page.student_code}</span>
          </span>
        )}
        {page.batch_name && <Badge tone="blue">{page.batch_name}</Badge>}
      </div>

      {payments && (
        <Section
          title="My Payments"
          icon={Clock}
          aside={
            page.next_payment && (
              <Button onClick={() => setPaying(true)}>
                Pay {formatExactCurrency(page.next_payment.total)}
              </Button>
            )
          }
        >
          <StudentPaymentsPanel
            payments={payments}
            onDownloadInvoice={(entry) => invoice.mutate(entry)}
            busyIndex={invoice.isPending ? invoice.variables?.index : null}
          />
          <ErrorMessage message={invoice.error && getApiErrorMessage(invoice.error)} />
          {!page.next_payment && payments.blocked_reason && (
            <p className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-600">
              {payments.blocked_reason}
            </p>
          )}
          <p className="mt-3 text-xs text-slate-500">
            Each payment is approved by the Finance team and the HR Coordinator. Its invoice can be downloaded once both
            have approved it.
          </p>
        </Section>
      )}

      <Section title="Courses" icon={BookOpen}>
        {!page.can_buy && (
          <p className="mb-3 text-sm text-slate-600">You have bought a course. Pay for it from My Payments above.</p>
        )}
        {page.courses.length ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {page.courses.map((course) => (
              <CourseCard key={course.code} course={course} canBuy={page.can_buy} onBuy={() => setBuying(course)} />
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">No courses are open right now.</p>
        )}
      </Section>

      {buying && (
        <BuyModal
          course={buying}
          onClose={() => setBuying(null)}
          onBought={(updated) => {
            setBuying(null)
            if (updated.next_payment) setPaying(true)
          }}
        />
      )}
      {/* Opened only while a payment is due; kept open after the upload clears
          it, so the student sees that it was sent. */}
      {paying && <PaymentModal page={page} onClose={() => setPaying(false)} />}
    </div>
  )
}
