import { useCallback, useEffect, useState } from 'react'
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronRight,
  CirclePlay,
  FileText,
  Layers,
  Link2,
  Paperclip,
  Pencil,
  Plus,
  Trash2,
  MonitorPlay,
  VideoOff,
} from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { FIELD, FIELD_LABEL, Input } from '@/components/ui/Input'
import { Textarea } from '@/components/ui/Textarea'
import { formatDuration, formatTotalDuration, mediaUrl, parseDuration } from '@/constants/courseVideo'
import { UploadButton, VideoField } from '@/pages/programs/course/CourseUpload'
import { newLesson, newModule, newResource, summarise } from '@/pages/programs/course/courseDraft'

function IconButton({ label, onClick, disabled, danger, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={label}
      aria-label={label}
      className={`rounded-md p-1.5 text-slate-400 transition-colors disabled:pointer-events-none disabled:opacity-30 ${
        danger ? 'hover:bg-red-50 hover:text-red-600' : 'hover:bg-slate-100 hover:text-slate-700'
      }`}
    >
      {children}
    </button>
  )
}

/** A red "Delete" button: icon and word, the word hidden on narrow screens. */
function DeleteButton({ label, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      aria-label={label}
      className="inline-flex shrink-0 items-center gap-1 rounded-md px-2 py-1.5 text-xs font-medium text-red-600 transition-colors hover:bg-red-50 hover:text-red-700"
    >
      <Trash2 className="h-4 w-4" aria-hidden="true" />
      <span className="hidden sm:inline">Delete</span>
    </button>
  )
}

const move = (list, from, to) => {
  const next = [...list]
  const [item] = next.splice(from, 1)
  next.splice(to, 0, item)
  return next
}

/** The lesson's video kind, as a small icon in its row. */
function VideoKind({ url }) {
  if (!url) return <VideoOff className="h-4 w-4 shrink-0 text-slate-300" aria-label="No video" />
  if (url.startsWith('/uploads/')) return <CirclePlay className="h-4 w-4 shrink-0 text-brand-600" aria-label="Uploaded video" />
  return <MonitorPlay className="h-4 w-4 shrink-0 text-red-500" aria-label="YouTube or Vimeo video" />
}

/** Duration typed as mm:ss (or minutes), kept as text until it parses. */
function DurationInput({ seconds, onChange }) {
  const [text, setText] = useState(formatDuration(seconds))
  const [invalid, setInvalid] = useState(false)
  // An uploaded video fills the duration in from its metadata.
  useEffect(() => setText(formatDuration(seconds)), [seconds])

  return (
    <Input
      label="Duration"
      placeholder="mm:ss"
      value={text}
      error={invalid ? 'Use mm:ss, e.g. 12:30' : null}
      onChange={(event) => setText(event.target.value)}
      onBlur={() => {
        const parsed = parseDuration(text)
        setInvalid(parsed === undefined)
        if (parsed !== undefined) onChange(parsed)
      }}
    />
  )
}

// `update(fn)` takes a function of the lesson's current resources, so an
// upload finishing late lands on the list as it is then, not as it was when
// the file was picked.
function Resources({ programId, resources, update, onBusy }) {
  const set = (key, patch) => update((list) => list.map((resource) => (resource._key === key ? { ...resource, ...patch } : resource)))

  return (
    <div>
      <span className={FIELD_LABEL}>Attachments &amp; links</span>
      {resources.length > 0 && (
        <ul className="mb-2 divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
          {resources.map((resource) => (
            <li key={resource._key} className="flex flex-wrap items-center gap-2 px-3 py-2 sm:flex-nowrap">
              {resource.kind === 'file' ? (
                <FileText className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              ) : (
                <Link2 className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              )}
              <input
                className={`${FIELD} h-8 sm:w-48`}
                value={resource.title}
                maxLength={200}
                placeholder={resource.kind === 'file' ? 'File name' : 'Link name'}
                onChange={(event) => set(resource._key, { title: event.target.value })}
                aria-label="Name"
              />
              {resource.kind === 'link' ? (
                <input
                  type="url"
                  className={`${FIELD} h-8 min-w-0 flex-1`}
                  value={resource.url}
                  maxLength={1000}
                  placeholder="https://…"
                  onChange={(event) => set(resource._key, { url: event.target.value })}
                  aria-label="Address"
                />
              ) : (
                <a
                  href={mediaUrl(resource.url)}
                  target="_blank"
                  rel="noreferrer"
                  className="min-w-0 flex-1 truncate text-xs text-brand-700 hover:underline"
                >
                  Open file
                </a>
              )}
              <IconButton label="Remove" danger onClick={() => update((list) => list.filter((entry) => entry._key !== resource._key))}>
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </IconButton>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-start gap-2">
        <UploadButton
          programId={programId}
          kind="file"
          label="Attach file"
          icon={Paperclip}
          onBusy={onBusy}
          onUploaded={(result) =>
            update((list) => [
              ...list,
              newResource('file', { title: (result.file_name ?? 'File').replace(/\.[^.]+$/, ''), url: result.url }),
            ])
          }
        />
        <Button type="button" variant="secondary" onClick={() => update((list) => [...list, newResource('link')])}>
          <Link2 className="h-4 w-4" aria-hidden="true" />
          Add link
        </Button>
      </div>
      <p className="mt-1 text-xs text-slate-400">Notes, slides or templates (PDF, Word, PowerPoint, Excel), up to 10 MB each.</p>
    </div>
  )
}

// `update(patch | fn)` changes this lesson in the draft as it is when it runs.
function LessonEditor({ programId, lesson, update, onBusy }) {
  const set = update
  return (
    <div className="space-y-4 border-t border-slate-100 bg-slate-50/70 px-4 py-4">
      <Input
        label="Lesson title"
        required
        autoFocus={!lesson.title}
        maxLength={200}
        placeholder="e.g. Writing a job description"
        value={lesson.title}
        onChange={(event) => set({ title: event.target.value })}
      />
      <Textarea
        label="Description"
        rows={3}
        maxLength={5000}
        placeholder="What this lesson covers"
        value={lesson.description}
        onChange={(event) => set({ description: event.target.value })}
      />
      <VideoField
        programId={programId}
        label="Lesson video"
        value={lesson.video_url}
        onChange={(url, seconds) => set(seconds != null ? { video_url: url, duration_seconds: seconds } : { video_url: url })}
        onBusy={onBusy}
      />
      <div className="grid grid-cols-1 items-end gap-3 sm:grid-cols-2">
        <DurationInput seconds={lesson.duration_seconds} onChange={(seconds) => set({ duration_seconds: seconds })} />
        <label className="flex h-9 cursor-pointer items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            checked={lesson.is_published}
            onChange={(event) => set({ is_published: event.target.checked })}
          />
          Published - students can see it
        </label>
      </div>
      <Resources
        programId={programId}
        resources={lesson.resources}
        update={(fn) => set((current) => ({ resources: fn(current.resources) }))}
        onBusy={onBusy}
      />
    </div>
  )
}

/**
 * The course's curriculum: modules, each an ordered list of recorded
 * lessons. A lesson opens in place to edit; the arrows reorder, and moving
 * the first lesson of a module up takes it to the end of the one before.
 */
export function CurriculumTab({ programId, draft, onChange, onBusy, openLesson, onOpenLesson }) {
  const [collapsed, setCollapsed] = useState(() => new Set())
  const modules = draft.modules
  const totals = summarise(draft)

  // Every change goes through onChange(fn) on the draft as it is when the
  // change runs, and finds its module or lesson by key rather than position:
  // an upload can finish after the list has been edited or reordered.
  const setModules = (fn) => onChange((current) => ({ ...current, modules: fn(current.modules) }))
  const setModule = (key, patch) =>
    setModules((list) =>
      list.map((module) =>
        module._key === key ? { ...module, ...(typeof patch === 'function' ? patch(module) : patch) } : module,
      ),
    )
  const updateLesson = (key, patch) =>
    setModules((list) =>
      list.map((module) => ({
        ...module,
        lessons: module.lessons.map((lesson) =>
          lesson._key === key ? { ...lesson, ...(typeof patch === 'function' ? patch(lesson) : patch) } : lesson,
        ),
      })),
    )

  function addModule() {
    setModules((list) => [...list, newModule(list.length + 1)])
  }

  function addLesson(moduleKey) {
    const lesson = newLesson()
    setModule(moduleKey, (module) => ({ lessons: [...module.lessons, lesson] }))
    onOpenLesson(lesson._key)
    setCollapsed((current) => {
      const next = new Set(current)
      next.delete(moduleKey)
      return next
    })
  }

  function moveModule(mi, step) {
    setModules((list) => move(list, mi, mi + step))
  }

  function moveLesson(mi, li, step) {
    setModules((list) => {
      const lessons = list[mi].lessons
      const target = li + step
      if (target >= 0 && target < lessons.length) {
        return list.map((module, i) => (i === mi ? { ...module, lessons: move(lessons, li, target) } : module))
      }
      // Off the end of its module: into the neighbouring one.
      const other = mi + step
      if (other < 0 || other >= list.length) return list
      const lesson = lessons[li]
      return list.map((module, i) => {
        if (i === mi) return { ...module, lessons: lessons.filter((_, j) => j !== li) }
        if (i === other) return { ...module, lessons: step < 0 ? [...module.lessons, lesson] : [lesson, ...module.lessons] }
        return module
      })
    })
  }

  // What the confirm popup is asking about: { kind: 'module', module } or
  // { kind: 'lesson', module, lesson }. Nothing is deleted until it is confirmed.
  const [pendingRemove, setPendingRemove] = useState(null)
  const closeConfirm = useCallback(() => setPendingRemove(null), [])

  function confirmRemove() {
    const target = pendingRemove
    setPendingRemove(null)
    if (!target) return
    if (target.kind === 'module') {
      setModules((list) => list.filter((entry) => entry._key !== target.module._key))
      return
    }
    if (openLesson === target.lesson._key) onOpenLesson(null)
    setModule(target.module._key, (current) => ({
      lessons: current.lessons.filter((entry) => entry._key !== target.lesson._key),
    }))
  }

  const confirmCopy = (() => {
    if (!pendingRemove) return {}
    if (pendingRemove.kind === 'module') {
      const { module } = pendingRemove
      const count = module.lessons.length
      return {
        title: 'Delete module?',
        message: (
          <>
            <p>
              <span className="font-medium text-slate-800">“{module.title || 'Untitled module'}”</span>
              {count ? ` and its ${count} lesson${count === 1 ? '' : 's'} will be deleted.` : ' will be deleted.'}
            </p>
            <p className="mt-2 text-xs text-slate-500">Takes effect when you click Save Changes.</p>
          </>
        ),
        confirmLabel: 'Delete module',
      }
    }
    return {
      title: 'Delete lesson?',
      message: (
        <>
          <p>
            <span className="font-medium text-slate-800">“{pendingRemove.lesson.title || 'Untitled lesson'}”</span> will be
            deleted, and students’ progress on it is lost.
          </p>
          <p className="mt-2 text-xs text-slate-500">Takes effect when you click Save Changes.</p>
        </>
      ),
      confirmLabel: 'Delete lesson',
    }
  })()

  const toggle = (key) =>
    setCollapsed((current) => {
      const next = new Set(current)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  // Lessons are numbered through the whole course, as students see them.
  const offsets = modules.reduce((acc, module, i) => [...acc, i ? acc[i - 1] + modules[i - 1].lessons.length : 0], [])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-800">Curriculum</h2>
          <p className="text-xs text-slate-500">
            {totals.lessons
              ? [
                  `${totals.modules} module${totals.modules === 1 ? '' : 's'}`,
                  `${totals.lessons} lesson${totals.lessons === 1 ? '' : 's'}`,
                  totals.published < totals.lessons ? `${totals.lessons - totals.published} draft` : null,
                  formatTotalDuration(totals.seconds),
                ]
                  .filter(Boolean)
                  .join(' · ')
              : 'Recorded lessons students watch on their course page, beside their batch’s live classes.'}
          </p>
        </div>
        <Button type="button" variant="secondary" onClick={addModule}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add module
        </Button>
      </div>

      {modules.length === 0 && (
        <div className="flex flex-col items-center rounded-lg border border-dashed border-slate-300 px-6 py-10 text-center">
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-50 text-brand-600">
            <Layers className="h-5 w-5" aria-hidden="true" />
          </span>
          <p className="mt-3 text-sm font-semibold text-slate-800">No modules yet</p>
          <p className="mt-1 max-w-sm text-xs text-slate-500">
            Group the course into modules - e.g. “Introduction to Recruitment”, “Sourcing” - then add the lessons and their videos.
          </p>
          <Button type="button" className="mt-4" onClick={addModule}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add first module
          </Button>
        </div>
      )}

      {modules.map((module, mi) => {
        const isCollapsed = collapsed.has(module._key)
        const seconds = module.lessons.reduce((sum, lesson) => sum + (lesson.duration_seconds ?? 0), 0)
        return (
          <section key={module._key} className="overflow-hidden rounded-lg border border-slate-200 bg-white">
            <div className="flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-2 py-2 sm:px-3">
              <IconButton label={isCollapsed ? 'Expand module' : 'Collapse module'} onClick={() => toggle(module._key)}>
                {isCollapsed ? <ChevronRight className="h-4 w-4" aria-hidden="true" /> : <ChevronDown className="h-4 w-4" aria-hidden="true" />}
              </IconButton>
              <span className="hidden shrink-0 text-[11px] font-semibold uppercase tracking-wider text-slate-400 sm:inline">
                Module {mi + 1}
              </span>
              <input
                className={`${FIELD} h-8 min-w-0 flex-1 font-medium`}
                value={module.title}
                maxLength={200}
                placeholder="Module title"
                onChange={(event) => setModule(module._key, { title: event.target.value })}
                aria-label={`Module ${mi + 1} title`}
              />
              <span className="hidden shrink-0 text-xs text-slate-400 md:inline">
                {module.lessons.length} lesson{module.lessons.length === 1 ? '' : 's'}
                {seconds ? ` · ${formatTotalDuration(seconds)}` : ''}
              </span>
              <IconButton label="Move module up" disabled={mi === 0} onClick={() => moveModule(mi, -1)}>
                <ArrowUp className="h-4 w-4" aria-hidden="true" />
              </IconButton>
              <IconButton
                label="Move module down"
                disabled={mi === modules.length - 1}
                onClick={() => moveModule(mi, 1)}
              >
                <ArrowDown className="h-4 w-4" aria-hidden="true" />
              </IconButton>
              <DeleteButton label="Delete module" onClick={() => setPendingRemove({ kind: 'module', module })} />
            </div>

            {!isCollapsed && (
              <>
                <ol className="divide-y divide-slate-100">
                  {module.lessons.map((lesson, li) => {
                    const open = openLesson === lesson._key
                    const first = mi === 0 && li === 0
                    const last = mi === modules.length - 1 && li === module.lessons.length - 1
                    return (
                      <li key={lesson._key} className={open ? 'bg-white' : ''}>
                        <div className="flex items-center gap-2 px-2 py-2 sm:gap-3 sm:px-3">
                          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[11px] font-semibold text-slate-500">
                            {offsets[mi] + li + 1}
                          </span>
                          <VideoKind url={lesson.video_url} />
                          <button
                            type="button"
                            onClick={() => onOpenLesson(open ? null : lesson._key)}
                            className="min-w-0 flex-1 truncate text-left text-sm font-medium text-slate-800 hover:text-brand-700"
                          >
                            {lesson.title || <span className="italic text-slate-400">Untitled lesson</span>}
                          </button>
                          {!lesson.is_published && <Badge tone="amber">Draft</Badge>}
                          {lesson.resources.length > 0 && (
                            <span className="hidden items-center gap-0.5 text-xs text-slate-400 sm:inline-flex" title="Attachments and links">
                              <Paperclip className="h-3.5 w-3.5" aria-hidden="true" />
                              {lesson.resources.length}
                            </span>
                          )}
                          {lesson.duration_seconds ? (
                            <span className="hidden w-12 shrink-0 text-right text-xs tabular-nums text-slate-400 sm:inline">
                              {formatDuration(lesson.duration_seconds)}
                            </span>
                          ) : null}
                          <IconButton label="Move lesson up" disabled={first} onClick={() => moveLesson(mi, li, -1)}>
                            <ArrowUp className="h-4 w-4" aria-hidden="true" />
                          </IconButton>
                          <IconButton label="Move lesson down" disabled={last} onClick={() => moveLesson(mi, li, 1)}>
                            <ArrowDown className="h-4 w-4" aria-hidden="true" />
                          </IconButton>
                          <IconButton label={open ? 'Close lesson' : 'Edit lesson'} onClick={() => onOpenLesson(open ? null : lesson._key)}>
                            <Pencil className="h-4 w-4" aria-hidden="true" />
                          </IconButton>
                          <DeleteButton
                            label="Delete lesson"
                            onClick={() => setPendingRemove({ kind: 'lesson', module, lesson })}
                          />
                        </div>
                        {open && (
                          <LessonEditor
                            programId={programId}
                            lesson={lesson}
                            onBusy={onBusy}
                            update={(patch) => updateLesson(lesson._key, patch)}
                          />
                        )}
                      </li>
                    )
                  })}
                </ol>
                <div className={`px-2 py-2 sm:px-3 ${module.lessons.length ? 'border-t border-slate-100' : ''}`}>
                  <Button type="button" variant="ghost" onClick={() => addLesson(module._key)}>
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Add lesson
                  </Button>
                </div>
              </>
            )}
          </section>
        )
      })}

      <ConfirmDialog
        isOpen={Boolean(pendingRemove)}
        title={confirmCopy.title}
        message={confirmCopy.message}
        confirmLabel={confirmCopy.confirmLabel}
        onConfirm={confirmRemove}
        onCancel={closeConfirm}
      />
    </div>
  )
}
