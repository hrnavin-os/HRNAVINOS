import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ScrollText } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { myPortalService } from '@/services/myPortalService'
import { getApiErrorMessage } from '@/services/apiClient'
import { MY_STUDENT_QUERY_KEY as QUERY_KEY } from '@/hooks/useMyStudent'
import { formatExactCurrency } from '@/utils/formatters'

const OPTION_LABELS = { full: 'Full Payment', two_shot: '2 Shot', emi: 'EMI' }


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

/** The Terms & Conditions, read and agreed to before a student's first
 * purchase. Their typed full name is the signature. */
function TermsStep({ page, agreed, setAgreed, signedName, setSignedName }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
      <p className="flex items-center gap-2 text-sm font-bold text-slate-900">
        <ScrollText className="h-4 w-4 text-brand-600" aria-hidden="true" />
        Step 1 · {page.terms_title || 'Terms & Conditions'}
      </p>
      <div
        className="mt-3 max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-700"
        tabIndex={0}
        aria-label="Terms & Conditions text"
      >
        {page.terms_body?.trim() || 'The institute has not published its Terms & Conditions text yet.'}
      </div>
      <label className="mt-3 flex items-start gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={agreed}
          onChange={(event) => setAgreed(event.target.checked)}
          className="mt-0.5 h-4 w-4 rounded text-brand-600 focus:ring-brand-500"
        />
        I have read and agree to the Terms & Conditions.
      </label>
      <label className="mt-3 block text-xs font-medium text-slate-600">
        Your full name (your signature)
        <input
          type="text"
          value={signedName}
          maxLength={150}
          onChange={(event) => setSignedName(event.target.value)}
          className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:ring-brand-500"
        />
      </label>
    </section>
  )
}

export function BuyModal({ course, page, initialOption, onClose, onBought }) {
  const queryClient = useQueryClient()
  const [programValue, setProgramValue] = useState(course.programs[0]?.value ?? '')
  const [option, setOption] = useState(
    initialOption && course[initialOption] ? initialOption : course.full ? 'full' : course.two_shot ? 'two_shot' : 'emi',
  )
  // The terms come first, once: a student who has agreed already goes straight
  // to choosing how to pay.
  const needsTerms = !page?.terms_signed_at
  const [agreed, setAgreed] = useState(false)
  const [signedName, setSignedName] = useState(page?.name ?? '')
  const termsReady = !needsTerms || (agreed && signedName.trim().length >= 2)
  const buy = useMutation({
    mutationFn: () =>
      myPortalService.purchase({
        courseCode: course.code,
        programValue,
        option,
        agreeTerms: needsTerms && agreed,
        signedName: needsTerms ? signedName.trim() : undefined,
      }),
    onSuccess: (page) => {
      queryClient.setQueryData(QUERY_KEY, page)
      onBought(page)
    },
  })

  return (
    <Modal isOpen title={`Buy: ${course.title}`} onClose={onClose} maxWidth="max-w-3xl">
      <div className="space-y-4">
        {needsTerms && (
          <TermsStep
            page={page}
            agreed={agreed}
            setAgreed={setAgreed}
            signedName={signedName}
            setSignedName={setSignedName}
          />
        )}
        {needsTerms && <p className="text-sm font-bold text-slate-900">Step 2 · Choose your plan</p>}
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
          <div className="grid gap-3 sm:grid-cols-3">
            {course.full && (
              <OptionCard
                selected={option === 'full'}
                onSelect={() => setOption('full')}
                title="Full Payment"
                price={formatExactCurrency(course.full.total)}
                detail={`Pay once. After placement: ${course.full.after_placement}`}
              />
            )}
            {course.two_shot && (
              <OptionCard
                selected={option === 'two_shot'}
                onSelect={() => setOption('two_shot')}
                title="2 Shot (Half & Half)"
                price={`${formatExactCurrency(course.two_shot.installments[0])} × ${course.two_shot.installments.length}`}
                detail={`Half now, half a month later · ${formatExactCurrency(course.two_shot.total)} in all. After placement: ${course.two_shot.after_placement}`}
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
          <Button onClick={() => buy.mutate()} disabled={!programValue || !termsReady || buy.isPending}>
            {buy.isPending
              ? 'Please wait…'
              : needsTerms
                ? `Agree & continue with ${OPTION_LABELS[option]}`
                : `Continue with ${OPTION_LABELS[option]}`}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
