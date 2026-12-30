import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Award, RotateCcw } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { DetailPanel } from '@/components/leads/InductionEntryDetail'
import { getApiErrorMessage } from '@/services/apiClient'
import { leadService } from '@/services/leadService'
import { formatDateTime } from '@/utils/formatters'

function Choice({ label, value }) {
  return (
    <div className="min-w-0">
      <dt className="text-[10px] font-medium uppercase tracking-wide text-slate-400">{label}</dt>
      <dd className="mt-0.5 text-sm font-semibold text-slate-900">{value}</dd>
    </div>
  )
}

/**
 * The Certification Course and Value-Added Program the lead's student picked
 * in the Student portal. Shown only on a plan that comes with that choice
 * (Recruitment + Internship, Recruitment + Generalist), or when an earlier
 * pick is still on record. Reset clears it, so the portal asks again.
 */
export function LeadProgramChoicesPanel({ leadId, canReset }) {
  const queryClient = useQueryClient()
  const queryKey = ['lead-program-choices', leadId]
  const [confirming, setConfirming] = useState(false)

  const query = useQuery({ queryKey, queryFn: () => leadService.getProgramChoices(leadId) })
  const reset = useMutation({
    mutationFn: () => leadService.resetProgramChoices(leadId),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKey, data)
      queryClient.invalidateQueries({ queryKey: ['students'] })
      setConfirming(false)
    },
  })

  const data = query.data
  if (!data || (!data.asks && !data.chosen)) return null
  const chosen = data.chosen

  return (
    <DetailPanel
      title="Programs of choice"
      icon={Award}
      tone="cyan"
      action={
        chosen && canReset ? (
          <Button variant="ghost" className="h-7 px-2 text-xs" onClick={() => setConfirming(true)}>
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset
          </Button>
        ) : null
      }
    >
      {chosen ? (
        <>
          {chosen.track ? (
            // A pick made under the earlier rule: a whole option.
            <dl className="grid grid-cols-1 gap-x-4 gap-y-2.5 sm:grid-cols-2">
              <Choice label="Chosen" value={chosen.track_title} />
              <Choice label="Includes" value={chosen.includes.join(', ')} />
            </dl>
          ) : (
            <dl className="grid grid-cols-1 gap-x-4 gap-y-2.5 sm:grid-cols-2">
              <Choice label="Certification Course" value={chosen.certification_title} />
              <Choice label="Value-Added Program" value={chosen.value_added_title} />
            </dl>
          )}
          <p className="mt-2.5 text-xs text-slate-500">Chosen by the student on {formatDateTime(chosen.chosen_at)}.</p>
        </>
      ) : (
        <p className="text-sm text-slate-600">
          Not chosen yet. The student picks 1 Certification Course and 1 Value-Added Program when they next open the
          Student Portal.
        </p>
      )}
      {reset.isError && (
        <div className="mt-2.5">
          <ErrorMessage message={getApiErrorMessage(reset.error)} />
        </div>
      )}
      <ConfirmDialog
        isOpen={confirming}
        title="Reset programs of choice?"
        message="This clears the student's Certification Course and Value-Added Program. They will be asked to choose again the next time they open the Student Portal."
        confirmLabel={reset.isPending ? 'Resetting…' : 'Reset'}
        onConfirm={() => reset.mutate()}
        onCancel={() => setConfirming(false)}
      />
    </DetailPanel>
  )
}
