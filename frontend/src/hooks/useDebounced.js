import { useEffect, useState } from 'react'

// `value`, once it has stopped changing for `delay` ms - so a search box asks
// the server about the word typed, not about every letter of it.
export function useDebounced(value, delay = 250) {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return settled
}
