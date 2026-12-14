import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AlertTriangle } from 'lucide-react'
import { Button } from '@/components/ui/Button'

/**
 * A small "are you sure?" popup, in place of window.confirm.
 *
 * Rendered into document.body so it sits above any modal it is opened from.
 * Escape is caught on window in the capture phase, before the Modal under it
 * (which listens on document) sees it: Escape closes this popup only, not the
 * form it was opened from.
 */
export function ConfirmDialog({
  isOpen,
  title,
  message,
  confirmLabel = 'Delete',
  cancelLabel = 'Cancel',
  tone = 'danger',
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!isOpen) return undefined
    function onKeyDown(event) {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      onCancel()
    }
    window.addEventListener('keydown', onKeyDown, true)
    return () => window.removeEventListener('keydown', onKeyDown, true)
  }, [isOpen, onCancel])

  if (!isOpen) return null

  return createPortal(
    <div
      onClick={(event) => {
        if (event.target === event.currentTarget) onCancel()
      }}
      className="fixed inset-0 z-60 flex items-center justify-center bg-slate-900/50 p-4"
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
        className="w-full max-w-sm rounded-lg bg-white p-5 shadow-xl ring-1 ring-slate-900/5"
      >
        <div className="flex gap-3">
          <span
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${
              tone === 'danger' ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-600'
            }`}
          >
            <AlertTriangle className="h-5 w-5" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <h2 id="confirm-dialog-title" className="text-base font-semibold text-slate-900">
              {title}
            </h2>
            {message && <div className="mt-1 text-sm text-slate-600">{message}</div>}
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onCancel} autoFocus>
            {cancelLabel}
          </Button>
          <Button type="button" variant={tone === 'danger' ? 'danger' : 'primary'} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>,
    document.body,
  )
}

/**
 * The popup as a promise, for the places that used `if (window.confirm(…))`:
 *
 *   const [confirm, confirmDialog] = useConfirm()
 *   if (await confirm({ title: 'Delete form?', message: '…' })) remove()
 *   …and render {confirmDialog} somewhere in the component.
 */
export function useConfirm() {
  const [options, setOptions] = useState(null)
  const resolver = useRef(null)

  const confirm = useCallback(
    (next) =>
      new Promise((resolve) => {
        resolver.current?.(false)
        resolver.current = resolve
        setOptions(next)
      }),
    [],
  )

  const settle = useCallback((answer) => {
    resolver.current?.(answer)
    resolver.current = null
    setOptions(null)
  }, [])
  const cancel = useCallback(() => settle(false), [settle])

  const dialog = (
    <ConfirmDialog
      isOpen={Boolean(options)}
      {...options}
      onConfirm={() => settle(true)}
      onCancel={cancel}
    />
  )

  return [confirm, dialog]
}
