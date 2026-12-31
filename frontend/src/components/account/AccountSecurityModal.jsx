import { useState } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import { CheckCircle2 } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { authService } from '@/services/authService'
import { getApiErrorMessage } from '@/services/apiClient'
import { ChangePasswordForm } from '@/components/account/ChangePasswordForm'
import { Modal } from '@/components/ui/Modal'
import { TabStrip } from '@/components/ui/TabStrip'
import { Input } from '@/components/ui/Input'
import { PasswordInput } from '@/components/ui/PasswordInput'
import { Button } from '@/components/ui/Button'
import { ErrorMessage } from '@/components/ui/ErrorMessage'

const TABS = [
  { key: 'password', label: 'Change password' },
  { key: 'two-step', label: 'Two-step sign-in' },
]

function Done({ children }) {
  return (
    <p className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2.5} aria-hidden="true" />
      <span>{children}</span>
    </p>
  )
}

function CodeInput(props) {
  return <Input label="6-digit code" inputMode="numeric" autoComplete="one-time-code" maxLength={40} {...props} />
}

// Off -> scan the QR code -> type a code to turn it on -> the recovery codes,
// shown this once. On -> turn it off with the password and a code.
function TwoStep() {
  const { user, reloadUser } = useAuth()
  const [setup, setSetup] = useState(null)
  const [recovery, setRecovery] = useState(null)
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function run(action) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (failure) {
      setError(getApiErrorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  const enable = () =>
    run(async () => {
      const { recovery_codes: codes } = await authService.enableTwoFactor(code)
      setRecovery(codes)
      setSetup(null)
      setCode('')
      await reloadUser()
    })
  const disable = () =>
    run(async () => {
      await authService.disableTwoFactor(password, code)
      setPassword('')
      setCode('')
      await reloadUser()
    })

  if (recovery) {
    return (
      <div className="space-y-3">
        <Done>Two-step sign-in is on.</Done>
        <p className="text-sm text-slate-600">
          Keep these recovery codes somewhere safe. If you lose your phone, each one signs you in once. They are not
          shown again.
        </p>
        <ul className="grid gap-x-4 gap-y-1 rounded-lg bg-slate-50 p-3 font-mono text-sm text-slate-800 sm:grid-cols-2">
          {recovery.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        <Button onClick={() => setRecovery(null)}>I have saved them</Button>
      </div>
    )
  }

  if (user?.two_factor_enabled) {
    return (
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          disable()
        }}
      >
        <Done>Two-step sign-in is on. Signing in asks for a code from your authenticator app.</Done>
        <ErrorMessage message={error} />
        <PasswordInput
          label="Password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <CodeInput value={code} onChange={(event) => setCode(event.target.value)} />
        <Button type="submit" variant="danger" disabled={busy || !password || code.trim().length < 6}>
          Turn off
        </Button>
      </form>
    )
  }

  if (setup) {
    return (
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          enable()
        }}
      >
        <p className="text-sm text-slate-600">
          Scan this with Google Authenticator or a similar app, then type the code it shows.
        </p>
        <div className="flex flex-col items-center gap-2 rounded-lg border border-slate-200 p-4">
          <QRCodeSVG value={setup.uri} size={176} />
          <p className="text-xs text-slate-500">Can&apos;t scan? Type this key into the app:</p>
          <p className="break-all text-center font-mono text-xs text-slate-800">{setup.secret}</p>
        </div>
        <ErrorMessage message={error} />
        <CodeInput value={code} onChange={(event) => setCode(event.target.value)} />
        <Button type="submit" disabled={busy || code.trim().length < 6}>
          Turn on
        </Button>
      </form>
    )
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Signing in then needs your password and a code from an app on your phone, so a leaked password alone opens
        nothing.
      </p>
      <ErrorMessage message={error} />
      <Button disabled={busy} onClick={() => run(async () => setSetup(await authService.startTwoFactor()))}>
        Set up
      </Button>
    </div>
  )
}

/** Your own login: change the password and, for staff, two-step sign-in. */
export function AccountSecurityModal({ onClose, passwordOnly = false }) {
  const [tab, setTab] = useState('password')
  const [changed, setChanged] = useState(false)
  return (
    <Modal title={passwordOnly ? 'Change password' : 'Your login'} isOpen onClose={onClose} maxWidth="max-w-md">
      {!passwordOnly && (
        <div className="mb-5">
          <TabStrip tabs={TABS} value={tab} onChange={setTab} />
        </div>
      )}
      {tab === 'two-step' ? (
        <TwoStep />
      ) : changed ? (
        <Done>Password changed. Any other device you were signed in on has been logged out.</Done>
      ) : (
        <ChangePasswordForm onDone={() => setChanged(true)} />
      )}
    </Modal>
  )
}
