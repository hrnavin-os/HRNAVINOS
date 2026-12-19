import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Award, BarChart3, Check, Cpu, Lock, MessageSquareText, Sparkles, TrendingUp } from 'lucide-react'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { MY_STUDENT_QUERY_KEY } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { myPortalService } from '@/services/myPortalService'

// One icon per option the server offers (app/services/program_choices.py);
// an option added there later falls back to the group's own icon.
const ICONS = {
  ai_in_recruitment: Cpu,
  strategic_hr_analytics: BarChart3,
  specialized_communication: MessageSquareText,
  experienced_career_support: TrendingUp,
}

function OptionCard({ name, option, checked, onPick, fallbackIcon }) {
  const Icon = ICONS[option.code] ?? fallbackIcon
  return (
    <label
      className={`relative flex cursor-pointer items-center gap-4 rounded-2xl border-2 p-4 transition-colors focus-within:ring-4 focus-within:ring-brand-200 ${
        checked ? 'border-brand-600 bg-brand-50' : 'border-transparent bg-slate-100/80 hover:border-brand-200 hover:bg-brand-50/60'
      }`}
    >
      <input
        type="radio"
        name={name}
        value={option.code}
        checked={checked}
        onChange={() => onPick(option.code)}
        className="sr-only"
      />
      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-brand-700 text-white">
        <Icon className="h-5 w-5" strokeWidth={2.25} aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-semibold text-brand-800">{option.title}</span>
        <span className="mt-0.5 block text-sm text-slate-600">{option.description}</span>
      </span>
      <span
        aria-hidden="true"
        className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border-2 ${
          checked ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-300 bg-white'
        }`}
      >
        {checked && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
      </span>
    </label>
  )
}

function ChoiceGroup({ name, title, subtitle, icon, options, value, onPick }) {
  return (
    <fieldset className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-[0_18px_40px_-28px] shadow-brand-900/40">
      <legend className="sr-only">{title}: choose one</legend>
      <div className="flex items-center gap-4 bg-linear-to-r from-brand-700 to-indigo-800 px-5 py-4 text-white">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-white text-lg font-extrabold text-brand-700">
          1
        </span>
        <div>
          <p className="font-display text-lg font-bold leading-tight">{title}</p>
          <p className="text-xs text-white/80">{subtitle}</p>
        </div>
      </div>
      <div className="space-y-3 p-4 sm:p-5">
        {options.map((option) => (
          <OptionCard
            key={option.code}
            name={name}
            option={option}
            checked={value === option.code}
            onPick={onPick}
            fallbackIcon={icon}
          />
        ))}
      </div>
    </fieldset>
  )
}

/**
 * Shown in place of the whole Student portal to a student whose course
 * (Recruitment + Internship, or Recruitment + Generalist) comes with one
 * Certification Course and one Value-Added Program of their choice, until
 * they pick. The pick is final; staff can clear it from the CRM.
 */
export function ProgramChoiceGate({ choice }) {
  const queryClient = useQueryClient()
  const [certification, setCertification] = useState(null)
  const [valueAdded, setValueAdded] = useState(null)

  const save = useMutation({
    mutationFn: myPortalService.chooseProgramChoices,
    onSuccess: (page) => queryClient.setQueryData(MY_STUDENT_QUERY_KEY, page),
  })

  const ready = certification && valueAdded

  function submit(event) {
    event.preventDefault()
    if (ready) save.mutate({ certification, valueAdded })
  }

  return (
    <form onSubmit={submit} className="mx-auto max-w-5xl">
      <div className="mb-7">
        <p className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          One step before you start
        </p>
        <h1 className="font-display mt-3 text-2xl font-extrabold text-slate-900 sm:text-3xl">Choose your programs</h1>
        <p className="mt-1.5 max-w-2xl text-sm text-slate-500">
          Your course comes with 1 Certification Course and 1 Value-Added Program of your choice. Pick one from each
          list to open your portal.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ChoiceGroup
          name="certification"
          title="Certification Course"
          subtitle="Industry-focused courses with certification"
          icon={Award}
          options={choice.certification_options}
          value={certification}
          onPick={setCertification}
        />
        <ChoiceGroup
          name="value_added"
          title="Value-Added Program"
          subtitle="Skill-building and career-growth support"
          icon={Sparkles}
          options={choice.value_added_options}
          value={valueAdded}
          onPick={setValueAdded}
        />
      </div>

      <div className="mt-6 space-y-3">
        <ErrorMessage message={save.isError ? getApiErrorMessage(save.error) : null} />
        <div className="flex flex-col items-start justify-between gap-4 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 sm:flex-row sm:items-center">
          <p className="flex items-start gap-2 text-sm text-amber-800">
            <Lock className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            You can't change your choice later. To change it, contact the institute.
          </p>
          <button
            type="submit"
            disabled={!ready || save.isPending}
            className="inline-flex h-11 shrink-0 items-center justify-center rounded-full bg-brand-600 px-6 text-sm font-semibold text-white shadow-[0_10px_24px_-10px] shadow-brand-600 transition-colors hover:bg-brand-700 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-200 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {save.isPending ? 'Saving…' : 'Confirm and continue'}
          </button>
        </div>
      </div>
    </form>
  )
}
