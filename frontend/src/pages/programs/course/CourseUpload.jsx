import { useEffect, useRef, useState } from 'react'
import { Link2, Plus, Trash2, Upload, X } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { FIELD, FIELD_LABEL } from '@/components/ui/Input'
import { TabStrip } from '@/components/ui/TabStrip'
import { programService } from '@/services/programService'
import { getApiErrorMessage } from '@/services/apiClient'
import { isUnplayableLink, mediaUrl, videoEmbedUrl } from '@/constants/courseVideo'
import { ACCEPT, readVideoDuration } from '@/pages/programs/course/courseDraft'

/**
 * A button that picks one file and uploads it to the program's course at
 * once, with a progress bar and a Cancel while it goes. `onUploaded` gets
 * { url, file_name, size } and the File itself. `onBusy(+1 / -1)` lets the
 * editor hold its Save button while an upload is still running.
 */
export function UploadButton({ programId, kind, label, icon: Icon = Upload, onUploaded, onBusy, variant = 'secondary' }) {
  const input = useRef(null)
  const abort = useRef(null)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState(null)

  // A modal closed mid-upload stops sending the file.
  useEffect(() => () => abort.current?.abort(), [])

  async function pick(event) {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setError(null)
    setProgress(0)
    abort.current = new AbortController()
    onBusy?.(1)
    try {
      const uploaded = await programService.uploadCourseFile(programId, {
        kind,
        file,
        onProgress: setProgress,
        signal: abort.current.signal,
      })
      await onUploaded(uploaded, file)
    } catch (exc) {
      if (exc?.code !== 'ERR_CANCELED') setError(getApiErrorMessage(exc))
    } finally {
      abort.current = null
      setProgress(null)
      onBusy?.(-1)
    }
  }

  return (
    <div className="space-y-1.5">
      <input ref={input} type="file" accept={ACCEPT[kind]} className="hidden" onChange={pick} />
      {progress === null ? (
        <Button type="button" variant={variant} onClick={() => input.current?.click()}>
          <Icon className="h-4 w-4" strokeWidth={2} aria-hidden="true" />
          {label}
        </Button>
      ) : (
        <div className="flex items-center gap-3 rounded-md border border-brand-200 bg-brand-50/60 px-3 py-2">
          <div className="min-w-0 flex-1">
            <div className="flex justify-between text-xs font-medium text-brand-700">
              <span>{progress < 100 ? 'Uploading…' : 'Processing…'}</span>
              <span>{progress}%</span>
            </div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-brand-100">
              <div className="h-full rounded-full bg-brand-600 transition-[width]" style={{ width: `${progress}%` }} />
            </div>
          </div>
          <button
            type="button"
            onClick={() => abort.current?.abort()}
            className="rounded p-1 text-slate-400 hover:bg-white hover:text-slate-600"
            aria-label="Cancel upload"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      )}
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  )
}

/**
 * A lesson or introduction video: an uploaded MP4/WEBM, or a YouTube / Vimeo
 * link. Shows the video itself once there is one, so the editor sees what a
 * student will. `onChange(url, seconds)`: an uploaded file's length comes
 * with it, read from the file, so it is one change and not two.
 */
export function VideoField({ programId, label, value, onChange, onBusy }) {
  const [mode, setMode] = useState(value && !value.startsWith('/uploads/') ? 'link' : 'upload')
  const embed = videoEmbedUrl(value)
  const uploaded = value?.startsWith('/uploads/')
  const [confirm, confirmDialog] = useConfirm()

  async function deleteVideo() {
    const confirmed = await confirm({
      title: `Delete ${label.toLowerCase()}?`,
      message: (
        <>
          <p>{uploaded ? 'The uploaded video' : 'The video link'} will be deleted. Students will no longer see it.</p>
          <p className="mt-2 text-xs text-slate-500">Takes effect when you click Save Changes.</p>
        </>
      ),
      confirmLabel: 'Delete video',
    })
    if (confirmed) onChange(null)
  }

  return (
    <div>
      {confirmDialog}
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-600">{label}</span>
        <TabStrip
          value={mode}
          onChange={setMode}
          tabs={[
            { key: 'upload', label: 'Upload video', icon: Upload },
            { key: 'link', label: 'YouTube / Vimeo', icon: Link2 },
          ]}
        />
      </div>

      {value && (uploaded || embed) && (
        <div className="mb-2 overflow-hidden rounded-lg bg-slate-950">
          {uploaded ? (
            <video key={value} src={mediaUrl(value)} controls preload="metadata" className="aspect-video w-full bg-black" />
          ) : (
            <iframe
              key={embed}
              src={embed}
              title={label}
              className="aspect-video w-full"
              allow="encrypted-media; picture-in-picture; fullscreen"
              allowFullScreen
            />
          )}
        </div>
      )}
      {value && (
        <div className="mb-2 flex justify-end">
          <Button type="button" variant="reject" onClick={deleteVideo}>
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Delete video
          </Button>
        </div>
      )}

      {mode === 'upload' ? (
        <div className="flex flex-wrap items-start gap-2">
          <UploadButton
            programId={programId}
            kind="video"
            label={uploaded ? 'Replace video' : 'Choose video file'}
            onBusy={onBusy}
            onUploaded={async (result, file) => onChange(result.url, await readVideoDuration(file))}
          />
          {!value && <p className="basis-full text-xs text-slate-400">MP4 or WEBM, up to 500 MB.</p>}
        </div>
      ) : (
        <div>
          <input
            type="url"
            className={`${FIELD} h-9`}
            placeholder="https://www.youtube.com/watch?v=… or https://vimeo.com/…"
            value={uploaded ? '' : (value ?? '')}
            onChange={(event) => onChange(event.target.value || null)}
          />
          {isUnplayableLink(value) && (
            <p className="mt-1 text-xs text-red-600">Paste a https YouTube or Vimeo link (unlisted is fine).</p>
          )}
          {!value && (
            <p className="mt-1 text-xs text-slate-400">Use an unlisted YouTube or Vimeo video so only students see it.</p>
          )}
        </div>
      )}
    </div>
  )
}

/** A list of short points: "What students will learn", "Requirements". */
export function PointsEditor({ label, hint, values, onChange, placeholder, addLabel = 'Add point' }) {
  const set = (index, text) => onChange(values.map((value, i) => (i === index ? text : value)))
  const [confirm, confirmDialog] = useConfirm()

  // An empty point goes at once; one with text asks first.
  async function remove(index) {
    const text = values[index].trim()
    if (text) {
      const confirmed = await confirm({
        title: 'Delete this point?',
        message: (
          <>
            <p>
              <span className="font-medium text-slate-800">“{text}”</span> will be deleted from {label}.
            </p>
            <p className="mt-2 text-xs text-slate-500">Takes effect when you click Save Changes.</p>
          </>
        ),
        confirmLabel: 'Delete point',
      })
      if (!confirmed) return
    }
    onChange(values.filter((_, i) => i !== index))
  }

  return (
    <div>
      {confirmDialog}
      <span className={FIELD_LABEL}>{label}</span>
      {hint && <p className="-mt-0.5 mb-2 text-xs text-slate-400">{hint}</p>}
      <ul className="space-y-2">
        {values.map((value, index) => (
          <li key={index} className="flex items-center gap-2">
            <input
              className={`${FIELD} h-9`}
              value={value}
              maxLength={300}
              placeholder={placeholder}
              onChange={(event) => set(index, event.target.value)}
            />
            <button
              type="button"
              onClick={() => remove(index)}
              className="rounded-md p-2 text-red-500 hover:bg-red-50 hover:text-red-700"
              title="Delete"
              aria-label={`Delete "${value || 'empty point'}"`}
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
      <Button type="button" variant="ghost" className="mt-1 -ml-2" onClick={() => onChange([...values, ''])}>
        <Plus className="h-4 w-4" aria-hidden="true" />
        {addLabel}
      </Button>
    </div>
  )
}
