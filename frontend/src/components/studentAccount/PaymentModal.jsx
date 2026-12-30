import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { BadgeCheck, CheckCircle2, ShieldCheck } from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { myPortalService } from '@/services/myPortalService'
import { getApiErrorMessage } from '@/services/apiClient'
import { MY_STUDENT_QUERY_KEY as QUERY_KEY } from '@/hooks/useMyStudent'
import { formatDateTime, formatExactCurrency } from '@/utils/formatters'

// Screenshots only: Finance opens the proof as an image.
const SCREENSHOT_TYPES = 'image/jpeg,image/png,image/webp'

function demoTransactionId() {
  const random = crypto.getRandomValues(new Uint32Array(2))
  return `DEMO${Array.from(random, (n) => n.toString(36).toUpperCase()).join('')}`.slice(0, 18)
}


function GatewayStep({ due, onPaid }) {
  const [processing, setProcessing] = useState(false)

  // A demo gateway: nothing is charged. A short pause stands in for the bank.
  useEffect(() => {
    if (!processing) return undefined
    const timer = setTimeout(
      () => onPaid({ method: 'upi', transactionId: demoTransactionId(), paidAt: new Date().toISOString() }),
      1500,
    )
    return () => clearTimeout(timer)
  }, [processing, onPaid])

  // Plain text, not a upi:// link: a real UPI app that scans it finds no payee.
  const payee = due.qr_code || 'HRNAVINOS'
  const qrText = `HRNAVINOS DEMO PAYMENT - ${payee} - ${due.label} - Rs ${due.total} - nothing is charged`

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
        Demo payment: no money is charged. Use it to try the payment flow.
      </div>
      <div className="flex flex-col items-center rounded-xl border border-slate-200 p-4">
        <p className="text-sm font-semibold text-slate-900">Scan &amp; pay with any UPI app</p>
        <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
          <QRCodeSVG value={qrText} size={176} level="M" title="Demo payment QR code" />
        </div>
        {/* The account it pays into - the QR Code Finance sees on the payment. */}
        <p className="mt-2 text-xs text-slate-500">
          Pay to <span className="font-semibold text-slate-700">{payee}</span> · {due.label}
        </p>
      </div>
      <div className="rounded-xl bg-slate-50 p-4">
        <div className="flex justify-between text-sm text-slate-600">
          <span>Course fee ({due.label})</span>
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
      <Button className="w-full" onClick={() => setProcessing(true)} disabled={processing}>
        {processing ? 'Processing payment…' : `Pay Now · ${formatExactCurrency(due.total)}`}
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
            ['Payment', due.label],
            ['Paid by', 'UPI'],
            ['Paid to', due.qr_code],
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
        <p className="font-semibold">Next: take a screenshot of the message above, upload it and press Verify Confirmation.</p>
        <p className="mt-1 text-xs">
          It goes to the Finance team and the Operation Coordinator to approve. Once both have approved it, your course opens
          in My Courses and your invoice is ready to download.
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
        <BadgeCheck className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        {submit.isPending ? 'Sending…' : 'Verify Confirmation'}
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
        The Finance team and the Operation Coordinator have been notified. Your course moves to My Courses once both have
        approved it. Until then you can follow it under Orders.
      </p>
      <Button onClick={onClose}>Done</Button>
    </div>
  )
}

export function PaymentModal({ page, onClose }) {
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
