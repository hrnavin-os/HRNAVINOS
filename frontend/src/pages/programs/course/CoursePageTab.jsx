import { ImagePlus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/Button'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { FIELD_LABEL, Input } from '@/components/ui/Input'
import { Select } from '@/components/ui/Select'
import { mediaUrl } from '@/constants/courseVideo'
import { PointsEditor, UploadButton, VideoField } from '@/pages/programs/course/CourseUpload'
import { LEVELS } from '@/pages/programs/course/courseDraft'

/**
 * What a student sees at the top of their course page: a one-line pitch,
 * the thumbnail and introduction video, the level and language, and what
 * they will learn and need. The program's name and description stay on the
 * Details tab.
 */
export function CoursePageTab({ programId, draft, onChange, onBusy }) {
  // onChange takes a function of the draft as it is when it runs: an upload
  // can finish after other fields here have changed.
  const set = (patch) => onChange((current) => ({ ...current, ...patch }))
  const [confirm, confirmDialog] = useConfirm()

  async function deleteThumbnail() {
    const confirmed = await confirm({
      title: 'Delete thumbnail?',
      message: (
        <>
          <p>The course thumbnail will be deleted. Students will see a plain placeholder until you upload a new one.</p>
          <p className="mt-2 text-xs text-slate-500">Takes effect when you click Save Changes.</p>
        </>
      ),
      confirmLabel: 'Delete thumbnail',
    })
    if (confirmed) set({ thumbnail_url: null })
  }

  return (
    <div className="space-y-6">
      {confirmDialog}
      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-slate-800">Course page</h2>
        <Input
          label="Subtitle"
          maxLength={255}
          placeholder="e.g. Learn end-to-end recruitment, from sourcing to offer letter"
          value={draft.subtitle}
          onChange={(event) => set({ subtitle: event.target.value })}
        />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Select label="Level" value={draft.level} onChange={(event) => set({ level: event.target.value })}>
            <option value="">Not set</option>
            {LEVELS.map((level) => (
              <option key={level.value} value={level.value}>
                {level.label}
              </option>
            ))}
          </Select>
          <Input
            label="Language"
            maxLength={60}
            placeholder="e.g. English, Tamil"
            value={draft.language}
            onChange={(event) => set({ language: event.target.value })}
          />
        </div>
      </section>

      <section className="grid gap-5 sm:grid-cols-[220px_minmax(0,1fr)]">
        <div>
          <span className={FIELD_LABEL}>Thumbnail</span>
          <div className="mb-2 flex aspect-video items-center justify-center overflow-hidden rounded-lg border border-dashed border-slate-300 bg-slate-50">
            {draft.thumbnail_url ? (
              <img src={mediaUrl(draft.thumbnail_url)} alt="Course thumbnail" className="h-full w-full object-cover" />
            ) : (
              <ImagePlus className="h-7 w-7 text-slate-300" aria-hidden="true" />
            )}
          </div>
          <div className="flex flex-wrap gap-1">
            <UploadButton
              programId={programId}
              kind="image"
              label={draft.thumbnail_url ? 'Replace' : 'Upload image'}
              icon={ImagePlus}
              onBusy={onBusy}
              onUploaded={(result) => set({ thumbnail_url: result.url })}
            />
            {draft.thumbnail_url && (
              <Button type="button" variant="reject" onClick={deleteThumbnail}>
                <Trash2 className="h-4 w-4" aria-hidden="true" />
                Delete
              </Button>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">16:9, e.g. 1280×720. Shown before the video plays.</p>
        </div>

        <VideoField
          programId={programId}
          label="Introduction video"
          value={draft.intro_video_url}
          onChange={(url) => set({ intro_video_url: url })}
          onBusy={onBusy}
        />
      </section>

      <section className="grid gap-5 sm:grid-cols-2">
        <PointsEditor
          label="What students will learn"
          hint="Short outcomes, shown as a checklist."
          placeholder="e.g. Write a clear job description"
          values={draft.learning_outcomes}
          onChange={(values) => set({ learning_outcomes: values })}
          addLabel="Add outcome"
        />
        <PointsEditor
          label="Requirements"
          hint="What a student needs before starting."
          placeholder="e.g. A laptop with internet"
          values={draft.requirements}
          onChange={(values) => set({ requirements: values })}
          addLabel="Add requirement"
        />
      </section>
    </div>
  )
}
