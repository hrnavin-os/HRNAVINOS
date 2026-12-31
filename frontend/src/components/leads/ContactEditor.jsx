import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useMutation } from '@tanstack/react-query'
import { Pencil } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { EmailSuggestion } from '@/components/ui/EmailSuggestion'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { Input } from '@/components/ui/Input'
import { leadService } from '@/services/leadService'
import { getApiErrorMessage } from '@/services/apiClient'
import { checkEmail, checkMobile, checkName } from '@/utils/contactRules'

const FIELDS = ['name', 'phone', 'email']

/** Puts a lead's name, mobile number or email right. The student signs in to
 * the portal with this email, so a typo in it has to be fixable here. */
export function ContactEditor({ lead, onSaved }) {
  const [isOpen, setIsOpen] = useState(false)
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    reset,
    formState: { errors, isDirty },
  } = useForm()

  const mutation = useMutation({
    mutationFn: (values) => {
      const changed = {}
      for (const field of FIELDS) {
        const value = values[field].trim()
        if (value !== (lead[field] ?? '')) changed[field] = value || null
      }
      return leadService.update(lead.id, changed)
    },
    onSuccess: (updatedLead) => {
      onSaved(updatedLead)
      setIsOpen(false)
    },
  })

  function open() {
    reset(Object.fromEntries(FIELDS.map((field) => [field, lead[field] ?? ''])))
    mutation.reset()
    setIsOpen(true)
  }

  // Only what is being changed is checked, as the API does.
  const ifChanged = (field, check) => (value) => value.trim() === (lead[field] ?? '') || check(value)

  if (!isOpen) {
    return (
      <button
        type="button"
        onClick={open}
        className="mr-4 inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
      >
        <Pencil className="h-3 w-3" strokeWidth={2} aria-hidden="true" />
        Edit name, mobile or email
      </button>
    )
  }

  return (
    <form
      onSubmit={handleSubmit((values) => mutation.mutate(values))}
      className="space-y-3 rounded-lg border border-slate-200 p-3"
    >
      <ErrorMessage message={mutation.error ? getApiErrorMessage(mutation.error) : null} />
      <div className="grid gap-3 sm:grid-cols-3">
        <Input
          label="Name"
          required
          error={errors.name?.message}
          {...register('name', { required: 'Name is required', validate: ifChanged('name', checkName) })}
        />
        <Input
          label="Mobile number"
          type="tel"
          required
          error={errors.phone?.message}
          {...register('phone', { required: 'Mobile number is required', validate: ifChanged('phone', checkMobile) })}
        />
        <div>
          <Input
            label="Email"
            type="email"
            error={errors.email?.message}
            {...register('email', { validate: ifChanged('email', checkEmail) })}
          />
          <EmailSuggestion
            value={watch('email')}
            onUse={(email) => setValue('email', email, { shouldValidate: true, shouldDirty: true })}
          />
        </div>
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={() => setIsOpen(false)}>
          Cancel
        </Button>
        <Button type="submit" disabled={mutation.isPending || !isDirty}>
          {mutation.isPending ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </form>
  )
}
