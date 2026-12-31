import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/services/apiClient'
import { PasswordInput } from '@/components/ui/PasswordInput'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'

// The same rules the API checks (ChangePasswordRequest). It also refuses a
// guessable one - a name, a mobile number, "Hrnavinos1" - and says why.
const RULES = {
  required: 'New password is required',
  minLength: { value: 8, message: 'At least 8 characters' },
  validate: (value) => (/[A-Z]/.test(value) && /\d/.test(value)) || 'Add a capital letter and a number',
}

/** Current password, the new one, and the new one again. */
export function ChangePasswordForm({ currentLabel = 'Current password', submitLabel = 'Change password', onDone }) {
  const { changePassword } = useAuth()
  const [error, setError] = useState(null)
  const {
    register,
    handleSubmit,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm({ defaultValues: { current: '', next: '', again: '' } })

  async function onSubmit(values) {
    setError(null)
    try {
      await changePassword(values.current, values.next)
      onDone?.()
    } catch (failure) {
      setError(getApiErrorMessage(failure))
    }
  }

  return (
    <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
      <ErrorMessage message={error} />
      <PasswordInput
        label={currentLabel}
        autoComplete="current-password"
        error={errors.current?.message}
        {...register('current', { required: `${currentLabel} is required` })}
      />
      <div>
        <PasswordInput
          label="New password"
          autoComplete="new-password"
          error={errors.next?.message}
          {...register('next', RULES)}
        />
        <p className="mt-1 text-xs text-slate-500">
          At least 8 characters with a capital letter and a number. Leave out your name and mobile number.
        </p>
      </div>
      <PasswordInput
        label="New password again"
        autoComplete="new-password"
        error={errors.again?.message}
        {...register('again', { validate: (value) => value === getValues('next') || "The two passwords don't match" })}
      />
      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? 'Saving…' : submitLabel}
      </Button>
    </form>
  )
}
