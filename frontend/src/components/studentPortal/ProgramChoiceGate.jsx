import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Award, BarChart3, Check, Cpu, Lock, MessageSquareText, Sparkles, TrendingUp } from 'lucide-react'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { MY_STUDENT_QUERY_KEY } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { myPortalService } from '@/services/myPortalService'

// One icon per option and per course the server offers
// (app/services/program_choices.py); anything added there later falls back
// to a generic icon.
const OPTION_ICONS = { certification: Award, value_added: Sparkles }
const COURSE_ICONS = {
  'AI in Recruitment': Cpu,
  'Strategic HR Analytics': BarChart3,
  'Specialized Communication Program': MessageSquareText,
  'Experienced Professional Career Support': TrendingUp,
}

function OptionCard({ option, checked, onPick }) {
  const Icon = OPTION_ICONS[option.code] ?? Award
  return (
    <label
      className={`relative flex cursor-pointer flex-col overflow-hidden rounded-3xl border-2 bg-white shadow-[0_18px_40px_-28px] shadow-brand-900/40 transition focus-within:ring-4 focus-within:ring-brand-200 ${
        checked ? 'border-brand-600 ring-4 ring-brand-100' : 'border-slate-200 hover:border-brand-300'
      }`}
    >
      <input
        type="radio"
        name="program_choice"
        value={option.code}
        checked={checked}
        onChange={() => onPick(option.code)}
        className="sr-only"
      />
      <span className="flex items-center gap-4 bg-linear-to-r from-brand-700 to-indigo-800 px-5 py-4 text-white">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white text-brand-700">
          <Icon className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="font-display block text-lg font-bold leading-tight">{option.title}</span>
          <span className="block text-xs text-white/80">{option.description}</span>
        </span>
        <span
          aria-hidden="true"
          className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 ${
            checked ? 'border-white bg-white text-brand-700' : 'border-white/60'
          }`}
        >
          {checked && <Check className="h-4 w-4" strokeWidth={3} />}
        </span>
      </span>
      <span className="block flex-1 p-4 sm:p-5">
        <span className="mb-3 block text-[11px] font-semibold uppercase tracking-wide text-slate-400">Includes</span>
        <span className="block space-y-3">
          {option.includes.map((course) => {
            const CourseIcon = COURSE_ICONS[course.title] ?? Icon
            return (
              <span
                key={course.title}
                className={`flex items-center gap-4 rounded-2xl p-4 ${checked ? 'bg-brand-50' : 'bg-slate-100/80'}`}
              >
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-700 text-white">
                  <CourseIcon className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold text-brand-800">{course.title}</span>
                  <span className="mt-0.5 block text-sm text-slate-600">{course.description}</span>
                </span>
              </span>
            )
          })}
        </span>
      </span>
    </label>
  )
}

/**
 * Shown in place of the whole Student portal to a student whose course
 * (Recruitment + Internship, or Recruitment + Generalist) comes with the
 * Certification Course or the Value-Added Program of their choice, until
 * they pick one of the two. The pick is final; staff can clear it from the CRM.
 */
export function ProgramChoiceGate({ choice }) {
  const queryClient = useQueryClient()
  const [track, setTrack] = useState(null)

  const save = useMutation({
    mutationFn: myPortalService.chooseProgramChoice,
    onSuccess: (page) => queryClient.setQueryData(MY_STUDENT_QUERY_KEY, page),
  })

  function submit(event) {
    event.preventDefault()
    if (track) save.mutate(track)
  }

  return (
    <form onSubmit={submit} className="mx-auto max-w-5xl">
      <div className="mb-7">
        <p className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          One step before you start
        </p>
        <h1 className="font-display mt-3 text-2xl font-extrabold text-slate-900 sm:text-3xl">Choose your program</h1>
        <p className="mt-1.5 max-w-2xl text-sm text-slate-500">
          Your course comes with a Certification Course or a Value-Added Program, whichever you choose. Pick one of
          the two to open your portal.
        </p>
      </div>

      <fieldset>
        <legend className="sr-only">Certification Course or Value-Added Program: choose one</legend>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {choice.options.map((option) => (
            <OptionCard key={option.code} option={option} checked={track === option.code} onPick={setTrack} />
          ))}
        </div>
      </fieldset>

      <div className="mt-6 space-y-3">
        <ErrorMessage message={save.isError ? getApiErrorMessage(save.error) : null} />
        <div className="flex flex-col items-start justify-between gap-4 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 sm:flex-row sm:items-center">
          <p className="flex items-start gap-2 text-sm text-amber-800">
            <Lock className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            You can't change your choice later. To change it, contact the institute.
          </p>
          <button
            type="submit"
            disabled={!track || save.isPending}
            className="inline-flex h-11 shrink-0 items-center justify-center rounded-full bg-brand-600 px-6 text-sm font-semibold text-white shadow-[0_10px_24px_-10px] shadow-brand-600 transition-colors hover:bg-brand-700 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-200 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {save.isPending ? 'Saving…' : 'Confirm and continue'}
          </button>
        </div>
      </div>
    </form>
  )
}
