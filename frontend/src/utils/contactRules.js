// What a name, a mobile number, an email and a date have to look like before a
// form goes on. The API checks the same (backend app/utils/contact_rules.py),
// so a change here needs one there. Each check is a react-hook-form `validate`:
// true, or the message to show. Empty passes - `required` is its own rule.

export function checkName(value) {
  const name = String(value ?? '').trim()
  if (!name) return true
  if (/\d/.test(name)) return 'Enter a name, without numbers in it'
  if ((name.match(/\p{L}/gu) ?? []).length < 2) return 'Enter the full name'
  return true
}

export function checkMobile(value) {
  const typed = String(value ?? '').trim()
  if (!typed) return true
  const message = 'Enter a valid 10-digit mobile number'
  if (/[^\d\s()+\-.]/.test(typed)) return message
  let digits = typed.replace(/\D/g, '')
  // An overseas number, written with its country code.
  if (typed.startsWith('+') && !digits.startsWith('91')) {
    return (digits.length >= 8 && digits.length <= 15) || 'Enter a valid mobile number with its country code'
  }
  if (digits.length === 12 && digits.startsWith('91')) digits = digits.slice(2)
  else if (digits.length === 11 && digits.startsWith('0')) digits = digits.slice(1)
  return (/^[6-9]\d{9}$/.test(digits) && new Set(digits).size > 1) || message
}

export function checkEmail(value) {
  const typed = String(value ?? '').trim()
  return !typed || /^[^\s@]+@[^\s@]+\.[^\s@.]{2,}$/.test(typed) || 'Enter a valid email address, like name@gmail.com'
}

// Today where the reader is, as a date input spells it.
export function todayInput() {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

export function checkPastDate(value) {
  if (!value) return true
  if (value > todayInput()) return "The date can't be in the future"
  return value >= '2015-01-01' || 'Check the year of the date'
}

// Slips of the big mail providers' names, and the ending of any address.
const DOMAIN_SLIPS = {
  'gamil.com': 'gmail.com',
  'gmial.com': 'gmail.com',
  'gmai.com': 'gmail.com',
  'gmal.com': 'gmail.com',
  'gmali.com': 'gmail.com',
  'gmaill.com': 'gmail.com',
  'gnail.com': 'gmail.com',
  'gimail.com': 'gmail.com',
  'gemail.com': 'gmail.com',
  'gmail.co': 'gmail.com',
  'gmail.in': 'gmail.com',
  'gmail.con': 'gmail.com',
  'gmail.cm': 'gmail.com',
  'gmail.om': 'gmail.com',
  'yaho.com': 'yahoo.com',
  'yahooo.com': 'yahoo.com',
  'yhaoo.com': 'yahoo.com',
  'hotmial.com': 'hotmail.com',
  'hotmai.com': 'hotmail.com',
  'outlok.com': 'outlook.com',
  'outloook.com': 'outlook.com',
}

/** The address this one was probably meant to be, or null. A question for the
 * person typing, never a refusal: the odd domain may be real. */
export function suggestEmail(value) {
  const match = String(value ?? '').trim().match(/^([^\s@]+)@([^\s@]+)$/)
  if (!match) return null
  const domain = match[2].toLowerCase()
  const meant = DOMAIN_SLIPS[domain] ?? (/\.con$/.test(domain) ? domain.replace(/\.con$/, '.com') : null)
  return meant ? `${match[1]}@${meant}` : null
}
