import { useContext, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, CirclePlay, IdCard, Lock, ShieldCheck, Video } from 'lucide-react'
import { PublicFormShell } from '@/components/public/PublicFormShell'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Input'
import { Badge } from '@/components/ui/Badge'
import { Select } from '@/components/ui/Select'
import { StudentPaymentsPanel } from '@/components/studentPortal/StudentPaymentsPanel'
import {
  INSTALLMENT_MODE_OPTIONS,
  STUDENT_PAYMENT_TYPE_LABELS as PAYMENT_TYPE_LABELS,
} from '@/constants/installmentPaymentModes'
import { gstOn } from '@/utils/leadPayment'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { StudentLinkServiceContext } from '@/pages/public/studentLinkServiceContext'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatDate, formatDateTime, formatExactCurrency } from '@/utils/formatters'
import { saveBlob } from '@/utils/saveBlob'

function TermsStep({ token, page }) {
  const queryClient = useQueryClient()
  const service = useContext(StudentLinkServiceContext)
  const [signedName, setSignedName] = useState('')
  const [agreed, setAgreed] = useState(false)
  const [file, setFile] = useState(null)
  const accept = useMutation({
    mutationFn: () => service.acceptTerms(token, { signedName, agreed, file }),
    onSuccess: (updated) => queryClient.setQueryData(['student-link', token], updated),
  })

  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-brand-600">Step 1 · Before your classes</p>
        <h2 className="mt-1 text-lg font-semibold text-slate-900">{page.terms_title}</h2>
        <p className="mt-1 text-sm text-slate-500">
          Please read the terms below. Your live classes and recordings open as soon as you agree.
        </p>
      </div>
      {/* Plain text, shown as written: the terms are stored as text, not markup. */}
      <div className="max-h-80 overflow-y-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed text-slate-700">
        {page.terms_body || 'The terms have not been published yet. Please contact the institute.'}
      </div>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          accept.mutate()
        }}
      >
        <Input
          label="Type your full name as your signature"
          required
          maxLength={150}
          autoComplete="name"
          value={signedName}
          onChange={(event) => setSignedName(event.target.value)}
        />
        <label className="block">
          <span className="mb-1 block text-xs font-medium text-slate-600">Signed copy (optional)</span>
          <input
            type="file"
            accept="application/pdf,image/jpeg,image/png,image/webp"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700 hover:file:bg-slate-200"
          />
          <span className="mt-1 block text-[11px] text-slate-500">
            If you were sent a printed copy to sign, attach a photo or scan of it here.
          </span>
        </label>
        <label className="flex items-start gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={agreed}
            onChange={(event) => setAgreed(event.target.checked)}
            className="mt-0.5 h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
          />
          I have read and agree to the {page.terms_title}.
        </label>
        <ErrorMessage message={accept.error && getApiErrorMessage(accept.error)} />
        <Button type="submit" className="w-full" disabled={!agreed || signedName.trim().length < 2 || accept.isPending}>
          {accept.isPending ? 'Submitting…' : 'I agree'}
        </Button>
      </form>
    </div>
  )
}

function ClassRow({ token, entry, onWatched }) {
  const [error, setError] = useState(null)
  const service = useContext(StudentLinkServiceContext)
  const open = useMutation({
    mutationFn: () => service.openRecording(token, entry.id),
  })

  async function watch() {
    setError(null)
    // Opened before the request, while the click still counts as the user's:
    // a window opened after an await is a popup, and browsers block those.
    const tab = window.open('', '_blank')
    // What noopener would have done, had it not also taken away the handle
    // this needs: the recording's page gets no way back into this one.
    if (tab) tab.opener = null
    try {
      const url = await open.mutateAsync()
      if (tab) tab.location.href = url
      else window.location.assign(url)
      onWatched()
    } catch (exc) {
      tab?.close()
      setError(getApiErrorMessage(exc))
    }
  }

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-900">
            <span className="mr-1.5 text-slate-400">{entry.sequence}.</span>
            {entry.title}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            {formatDate(entry.held_on)}
            {entry.start_time && ` · ${entry.start_time}`}
            {entry.watched && (
              <span className="ml-2">
                <Badge tone="green">Watched</Badge>
              </span>
            )}
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          {entry.meet_url && (
            <a
              href={entry.meet_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-9 items-center gap-1.5 rounded-md bg-brand-600 px-3.5 text-sm font-medium text-white hover:bg-brand-700"
            >
              <Video className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              Join class
            </a>
          )}
          {entry.has_recording ? (
            <Button variant="secondary" onClick={watch} disabled={open.isPending}>
              <CirclePlay className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
              {entry.watched ? 'Watch again' : 'Watch recording'}
            </Button>
          ) : (
            !entry.meet_url && <span className="text-xs text-slate-400">Recording coming soon</span>
          )}
        </div>
      </div>
      {error && (
        <div className="mt-2">
          <ErrorMessage message={error} />
        </div>
      )}
    </li>
  )
}

// Screenshots only: Finance opens the proof as an image.
const SCREENSHOT_TYPES = 'image/jpeg,image/png,image/webp'

function PaymentForm({ token, payments }) {
  const queryClient = useQueryClient()
  const service = useContext(StudentLinkServiceContext)
  const [paymentType, setPaymentType] = useState('emi')
  const [amount, setAmount] = useState('')
  const [mode, setMode] = useState('upi')
  const [transactionId, setTransactionId] = useState('')
  const [balanceDueAt, setBalanceDueAt] = useState('')
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)

  // The preview is a blob URL for the picked file, let go of when it changes.
  useEffect(() => {
    if (!file) {
      setPreview(null)
      return undefined
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const pending = Number(payments.pending_amount)
  const paying = paymentType === 'full' ? pending : Number(amount || 0)
  const gst = gstOn(paying, payments.gst_rate)
  // A date for the rest is asked for only when this leaves some owing and no
  // date has been promised yet - the server asks for it in that case too.
  const leavesBalance = paying > 0 && paying < pending
  const needsDate = leavesBalance && !payments.balance_due_at
  const valid = file && mode && paying > 0 && paying <= pending && (!needsDate || balanceDueAt)

  const submit = useMutation({
    mutationFn: () =>
      service.submitPayment(token, { paymentType, amount, mode, transactionId, balanceDueAt, file }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['student-link', token], updated)
      setAmount('')
      setTransactionId('')
      setBalanceDueAt('')
      setFile(null)
    },
  })

  return (
    <form
      className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4"
      onSubmit={(event) => {
        event.preventDefault()
        submit.mutate()
      }}
    >
      <p className="text-sm font-semibold text-slate-900">Make a payment</p>
      <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Payment option">
        {['full', 'emi'].map((value) => (
          <label
            key={value}
            className={`flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm ${
              paymentType === value ? 'border-brand-500 bg-white ring-1 ring-brand-500' : 'border-slate-300 bg-white'
            }`}
          >
            <input
              type="radio"
              name="payment_type"
              value={value}
              checked={paymentType === value}
              onChange={() => setPaymentType(value)}
              className="h-4 w-4 text-brand-600 focus:ring-brand-500"
            />
            {PAYMENT_TYPE_LABELS[value]}
          </label>
        ))}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {paymentType === 'full' ? (
          <Input label="Amount (whole balance)" value={formatExactCurrency(pending)} readOnly />
        ) : (
          <Input
            label="Installment amount paid"
            required
            type="number"
            min="1"
            step="0.01"
            max={pending}
            inputMode="decimal"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
          />
        )}
        <Select label="Paid by" required value={mode} onChange={(event) => setMode(event.target.value)}>
          {INSTALLMENT_MODE_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
        <Input
          label="Transaction / UTR number (optional)"
          maxLength={100}
          value={transactionId}
          onChange={(event) => setTransactionId(event.target.value)}
        />
        {leavesBalance && (
          <Input
            label="When will you pay the rest?"
            required={needsDate}
            type="date"
            value={balanceDueAt}
            onChange={(event) => setBalanceDueAt(event.target.value)}
          />
        )}
      </div>
      {paying > 0 && (
        <p className="text-xs text-slate-600">
          {formatExactCurrency(paying)} towards your fee + {formatExactCurrency(gst)} GST ({Number(payments.gst_rate)}%)
          = <span className="font-semibold text-slate-900">{formatExactCurrency(paying + gst)}</span> in all. Your
          screenshot should show this amount.
        </p>
      )}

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
          className="max-h-72 rounded-md border border-slate-200 bg-white object-contain"
        />
      )}

      <ErrorMessage message={submit.error && getApiErrorMessage(submit.error)} />
      <Button type="submit" className="w-full" disabled={!valid || submit.isPending}>
        <ShieldCheck className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
        {submit.isPending ? 'Submitting…' : 'Verify Payment'}
      </Button>
    </form>
  )
}

function PaymentsStep({ token, payments }) {
  const service = useContext(StudentLinkServiceContext)
  const invoice = useMutation({
    mutationFn: (entry) => service.invoicePdf(token, entry.index),
    onSuccess: saveBlob,
  })
  if (!payments) return null
  return (
    <section className="space-y-3 border-t border-slate-100 pt-5">
      <h2 className="text-base font-semibold text-slate-900">Payments</h2>
      <StudentPaymentsPanel
        payments={payments}
        onDownloadInvoice={service.invoicePdf ? (entry) => invoice.mutate(entry) : undefined}
        busyIndex={invoice.isPending ? invoice.variables?.index : null}
      />
      <ErrorMessage message={invoice.error && getApiErrorMessage(invoice.error)} />
      {payments.can_submit ? (
        <PaymentForm token={token} payments={payments} />
      ) : (
        payments.blocked_reason && (
          <p className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-600">
            {payments.blocked_reason}
          </p>
        )
      )}
    </section>
  )
}

function ClassesStep({ token, page, onWatched }) {
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} aria-hidden="true" />
        <p>
          Terms &amp; Conditions accepted on {formatDateTime(page.terms_accepted_at)}. Your classes are below.
        </p>
      </div>
      {page.classes.length ? (
        <ul className="divide-y divide-slate-100">
          {page.classes.map((entry) => (
            <ClassRow key={entry.id} token={token} entry={entry} onWatched={onWatched} />
          ))}
        </ul>
      ) : (
        <p className="py-6 text-center text-sm text-slate-500">
          Your classes haven&rsquo;t been scheduled yet. Check back soon.
        </p>
      )}
      <PaymentsStep token={token} payments={page.payments} />
    </div>
  )
}

function StudentIdBadge({ code }) {
  return (
    <p className="mb-4 inline-flex items-center gap-2 rounded-md bg-brand-50 px-3 py-1.5 text-sm text-brand-800">
      <IdCard className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
      Student ID <span className="font-mono font-semibold tracking-wide">{code}</span>
    </p>
  )
}

/**
 * A student's private page, opened from the link they were sent. No login:
 * the token in the address is who they are. The terms come first, and until
 * they are agreed nothing else is shown - the API returns no classes before
 * then, so this is not just the page hiding them.
 */
export function StudentLinkPage() {
  const { token } = useParams()
  return <StudentLinkView token={token} />
}

/** The page itself, for a given token; `banner` is shown above the card's content. */
export function StudentLinkView({ token, banner = null }) {
  const service = useContext(StudentLinkServiceContext)
  const query = useQuery({
    queryKey: ['student-link', token],
    queryFn: () => service.get(token),
    retry: false,
  })

  const page = query.data
  return (
    <PublicFormShell
      title={page ? `Hi, ${page.name}` : 'Student Portal'}
      subtitle={page ? [page.course_name, page.batch_name].filter(Boolean).join(' · ') || 'HRNAVINOS' : 'HRNAVINOS'}
      wide
    >
      {banner}
      {query.isLoading ? (
        <div className="py-6">
          <LoadingSpinner />
        </div>
      ) : query.isError ? (
        <div className="flex flex-col items-center py-6 text-center">
          <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">
            <Lock className="h-6 w-6" strokeWidth={2} aria-hidden="true" />
          </span>
          <p className="max-w-sm text-sm text-slate-600">{getApiErrorMessage(query.error)}</p>
        </div>
      ) : page.terms_signed ? (
        <>
          {page.student_code && <StudentIdBadge code={page.student_code} />}
          <ClassesStep token={token} page={page} onWatched={() => query.refetch()} />
        </>
      ) : (
        <TermsStep token={token} page={page} />
      )}
    </PublicFormShell>
  )
}
