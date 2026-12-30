import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Camera, IdCard, Loader2, Mail, Pencil, Phone } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { Input } from '@/components/ui/Input'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { Select } from '@/components/ui/Select'
import { Textarea } from '@/components/ui/Textarea'
import { MEDIA_BASE_URL } from '@/constants/config'
import { MY_STUDENT_QUERY_KEY, useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { myPortalService } from '@/services/myPortalService'
import { formatDate, formatDateTime, titleCase } from '@/utils/formatters'

const STATUS_TONES = { active: 'green', on_hold: 'amber', completed: 'blue', dropped: 'red' }

// The fields of each section the student fills in. `type` is text unless
// said otherwise; `wide` spans both columns.
const PERSONAL_FIELDS = [
  { name: 'gender', label: 'Gender', type: 'select', options: ['Male', 'Female', 'Other'] },
  { name: 'date_of_birth', label: 'Date of birth', type: 'date' },
  { name: 'father_or_guardian_name', label: "Father's / Guardian's name" },
  { name: 'marital_status', label: 'Marital status', type: 'select', options: ['Single', 'Married'] },
  { name: 'alternate_phone', label: 'Alternate mobile number', type: 'tel' },
  { name: 'whatsapp_number', label: 'WhatsApp number', type: 'tel' },
  { name: 'languages_known', label: 'Languages known', placeholder: 'Tamil, English', wide: true },
]

const EDUCATION_FIELDS = [
  {
    name: 'highest_qualification',
    label: 'Highest qualification',
    type: 'select',
    options: ['10th', '12th', 'Diploma', 'UG', 'PG', 'Doctorate'],
  },
  { name: 'degree', label: 'Degree', placeholder: 'B.Com, BBA, MBA' },
  { name: 'specialization', label: 'Specialization', placeholder: 'Human Resources' },
  { name: 'institution', label: 'College / Institution' },
  { name: 'university', label: 'University / Board' },
  { name: 'year_of_passing', label: 'Year of passing', inputMode: 'numeric' },
  { name: 'score', label: 'Percentage / CGPA', placeholder: '78% or 8.2 CGPA' },
]

function Card({ title, action, children }) {
  return (
    <section className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex items-center justify-between gap-3">
        <h2 className="font-display flex items-center gap-2.5 text-base font-extrabold text-slate-900">
          <span className="h-5 w-1.5 rounded-full bg-brand-500" aria-hidden="true" />
          {title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function Details({ rows }) {
  return (
    <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
      {rows.map(([label, value, wide]) => (
        <div key={label} className={wide ? 'sm:col-span-2' : undefined}>
          <dt className="text-xs font-medium text-slate-500">{label}</dt>
          <dd className="mt-0.5 whitespace-pre-line break-words text-sm text-slate-900">{value || '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

function EditButton({ onClick }) {
  return (
    <Button variant="ghost" className="h-8 px-2.5" onClick={onClick}>
      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
      Edit
    </Button>
  )
}

function Field({ field, value, onChange, disabled }) {
  const common = {
    label: field.label,
    value: value ?? '',
    disabled,
    onChange: (event) => onChange(field.name, event.target.value),
  }
  if (field.type === 'select') {
    return (
      <Select {...common}>
        <option value="">Select</option>
        {field.options.map((option) => (
          <option key={option} value={option}>
            {option}
          </option>
        ))}
      </Select>
    )
  }
  if (field.type === 'textarea') return <Textarea {...common} placeholder={field.placeholder} rows={2} />
  return (
    <Input
      {...common}
      type={field.type ?? 'text'}
      placeholder={field.placeholder}
      inputMode={field.inputMode}
      max={field.type === 'date' ? new Date().toISOString().slice(0, 10) : undefined}
    />
  )
}

function FieldGrid({ fields, values, onChange, disabled }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {fields.map((field) => (
        <div key={field.name} className={field.wide ? 'sm:col-span-2' : undefined}>
          <Field field={field} value={values?.[field.name]} onChange={onChange} disabled={disabled} />
        </div>
      ))}
    </div>
  )
}

function FormActions({ saving, error, onCancel }) {
  return (
    <div className="mt-5 space-y-3">
      {error && <ErrorMessage message={error} />}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
        <Button type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </div>
  )
}

function rowsOf(fields, values) {
  return fields.map((field) => [
    field.label,
    field.type === 'date' && values?.[field.name] ? formatDate(values[field.name]) : values?.[field.name],
    field.wide,
  ])
}

function editableProfile(profile) {
  const { documents: _documents, updated_at: _updatedAt, ...rest } = profile ?? {}
  return rest
}

/** The signed-in student's own details: who they are and their education. */
export function ProfilePage() {
  const query = useMyStudent()
  const queryClient = useQueryClient()
  // Which section is open for editing, and its draft.
  const [editing, setEditing] = useState(null)
  const [draft, setDraft] = useState(null)

  const save = useMutation({
    mutationFn: myPortalService.saveProfile,
    onSuccess: (page) => {
      queryClient.setQueryData(MY_STUDENT_QUERY_KEY, page)
      setEditing(null)
      setDraft(null)
    },
  })

  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const profile = page.profile ?? {}
  const initials = page.name
    .split(' ')
    .filter(Boolean)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  function startEditing(section) {
    save.reset()
    setEditing(section)
    setDraft(structuredClone(editableProfile(profile)))
  }

  function cancel() {
    setEditing(null)
    setDraft(null)
  }

  function setField(section) {
    return (name, value) => setDraft((current) => ({ ...current, [section]: { ...current[section], [name]: value } }))
  }

  function submit(event) {
    event.preventDefault()
    save.mutate(draft)
  }

  const saving = save.isPending
  const saveError = save.isError ? getApiErrorMessage(save.error) : null

  function section({ key, title, fields, readRows }) {
    const open = editing === key
    return (
      <Card title={title} action={!open && <EditButton onClick={() => startEditing(key)} />}>
        {open ? (
          <form onSubmit={submit}>
            <FieldGrid fields={fields} values={draft[key]} onChange={setField(key)} disabled={saving} />
            <FormActions saving={saving} error={saveError} onCancel={cancel} />
          </form>
        ) : (
          <Details rows={readRows ?? rowsOf(fields, profile[key])} />
        )}
      </Card>
    )
  }

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-[28px] border border-slate-200 bg-white shadow-sm">
        <div aria-hidden="true" className="h-28 bg-linear-to-r from-brand-800 via-brand-700 to-brand-500" />
        <div className="flex flex-col gap-4 px-6 pb-6 sm:flex-row sm:items-end">
          <ProfilePhoto photoUrl={page.photo_url} initials={initials} name={page.name} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-display text-2xl font-extrabold text-slate-900">{page.name}</h2>
              <Badge tone={STATUS_TONES[page.status] ?? 'slate'}>{titleCase(page.status)}</Badge>
            </div>
            <div className="mt-2 flex flex-wrap gap-2 text-sm text-slate-600">
              {page.student_code && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-50 px-3 py-1">
                  <IdCard className="h-4 w-4 text-brand-500" aria-hidden="true" />
                  <span className="font-mono">{page.student_code}</span>
                </span>
              )}
              {page.email && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-50 px-3 py-1">
                  <Mail className="h-4 w-4 text-brand-500" aria-hidden="true" />
                  {page.email}
                </span>
              )}
              {page.phone && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-50 px-3 py-1">
                  <Phone className="h-4 w-4 text-brand-500" aria-hidden="true" />
                  {page.phone}
                </span>
              )}
            </div>
          </div>
          {profile.updated_at && (
            <p className="text-xs text-slate-400">Updated {formatDateTime(profile.updated_at)}</p>
          )}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        {section({
          key: 'personal',
          title: 'Basic personal information',
          fields: PERSONAL_FIELDS,
          readRows: [
            ['Full name', page.name],
            ['Email', page.email],
            ['Mobile number', page.phone],
            ...rowsOf(PERSONAL_FIELDS, profile.personal),
          ],
        })}

        {section({ key: 'education', title: 'Educational background', fields: EDUCATION_FIELDS })}
      </div>
    </div>
  )
}

/** The student's picture, or their initials until they add one. The camera
 * button picks a new image; it replaces the old one straight away. */
function ProfilePhoto({ photoUrl, initials, name }) {
  const queryClient = useQueryClient()
  const fileInput = useRef(null)

  const onSuccess = (page) => queryClient.setQueryData(MY_STUDENT_QUERY_KEY, page)
  const upload = useMutation({ mutationFn: myPortalService.uploadPhoto, onSuccess })
  const remove = useMutation({ mutationFn: myPortalService.removePhoto, onSuccess })
  const [confirm, confirmDialog] = useConfirm()
  const busy = upload.isPending || remove.isPending
  const error = upload.error ?? remove.error

  function pick(event) {
    const [file] = event.target.files
    event.target.value = ''
    if (file) {
      remove.reset()
      upload.mutate(file)
    }
  }

  return (
    <div className="-mt-12 shrink-0">
      <div className="relative h-24 w-24">
        {photoUrl ? (
          <img
            src={`${MEDIA_BASE_URL}${photoUrl}`}
            alt={name}
            className="h-24 w-24 rounded-3xl object-cover ring-4 ring-white"
          />
        ) : (
          <span className="flex h-24 w-24 items-center justify-center rounded-3xl bg-linear-to-br from-brand-400 to-brand-700 text-3xl font-extrabold text-white ring-4 ring-white">
            {initials}
          </span>
        )}
        {busy && (
          <span className="absolute inset-0 flex items-center justify-center rounded-3xl bg-slate-900/40">
            <Loader2 className="h-6 w-6 animate-spin text-white" aria-hidden="true" />
          </span>
        )}
        <input
          ref={fileInput}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/gif"
          className="hidden"
          onChange={pick}
        />
        <button
          type="button"
          onClick={() => fileInput.current?.click()}
          disabled={busy}
          title={photoUrl ? 'Change photo' : 'Add photo'}
          className="absolute -bottom-1 -right-1 flex h-8 w-8 items-center justify-center rounded-full bg-white text-brand-700 shadow-md ring-1 ring-slate-200 hover:bg-brand-50 disabled:opacity-60"
        >
          <Camera className="h-4 w-4" aria-hidden="true" />
          <span className="sr-only">{photoUrl ? 'Change photo' : 'Add photo'}</span>
        </button>
      </div>
      {photoUrl && (
        <button
          type="button"
          disabled={busy}
          onClick={async () => {
            const confirmed = await confirm({
              title: 'Delete profile photo?',
              message: <p>Your profile photo will be deleted. You can upload a new one at any time.</p>,
              confirmLabel: 'Delete photo',
            })
            if (confirmed) {
              upload.reset()
              remove.mutate()
            }
          }}
          className="mt-2 w-24 text-center text-xs font-medium text-slate-500 hover:text-red-600 disabled:opacity-50"
        >
          Delete photo
        </button>
      )}
      {confirmDialog}
      {error && <p className="mt-2 max-w-56 text-xs text-red-600">{getApiErrorMessage(error)}</p>}
    </div>
  )
}
