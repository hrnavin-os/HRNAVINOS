import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Copy, KeyRound } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { getApiErrorMessage } from '@/services/apiClient'

/**
 * Makes a random password for somebody else's login and shows it, this once.
 * Asks first: the password they use now stops working and they are logged out
 * everywhere.
 */
export function TemporaryPasswordAction({ give, name, onGiven }) {
  const [asking, setAsking] = useState(false)
  const [copied, setCopied] = useState(false)
  const mutation = useMutation({
    mutationFn: give,
    onSuccess: (result) => {
      setAsking(false)
      onGiven?.(result)
    },
  })
  const password = mutation.data?.password

  async function copy() {
    try {
      await navigator.clipboard.writeText(password)
      setCopied(true)
    } catch {
      window.prompt('Copy the temporary password:', password)
    }
  }

  if (password) {
    return (
      <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
        <p>
          Temporary password for {name}. It is shown only now. They choose their own when they sign in.
        </p>
        <div className="mt-2 flex items-center gap-3">
          <span className="font-mono text-base font-semibold select-all">{password}</span>
          <Button type="button" variant="secondary" className="h-7 px-2.5 text-xs" onClick={copy}>
            <Copy className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
            {copied ? 'Copied' : 'Copy'}
          </Button>
        </div>
      </div>
    )
  }

  if (asking) {
    return (
      <div className="space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
        <p>
          The password {name} uses now stops working, and they are logged out everywhere. You will see the new one once.
        </p>
        <ErrorMessage message={mutation.error ? getApiErrorMessage(mutation.error) : null} />
        <div className="flex gap-2">
          <Button type="button" onClick={() => mutation.mutate()} disabled={mutation.isPending}>
            {mutation.isPending ? 'Making…' : 'Make a temporary password'}
          </Button>
          <Button type="button" variant="secondary" onClick={() => setAsking(false)}>
            Cancel
          </Button>
        </div>
      </div>
    )
  }

  return (
    <Button type="button" variant="secondary" onClick={() => setAsking(true)}>
      <KeyRound className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
      Give a temporary password
    </Button>
  )
}
