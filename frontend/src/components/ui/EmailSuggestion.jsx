import { suggestEmail } from '@/utils/contactRules'

/** "Did you mean …@gmail.com?" under an email field, when the address looks
 * like a slip of the keyboard. Clicking it puts the address right. */
export function EmailSuggestion({ value, onUse }) {
  const suggestion = suggestEmail(value)
  if (!suggestion) return null
  return (
    <p className="mt-1 text-xs text-amber-700">
      Did you mean{' '}
      <button type="button" onClick={() => onUse(suggestion)} className="font-semibold underline underline-offset-2">
        {suggestion}
      </button>
      ?
    </p>
  )
}
