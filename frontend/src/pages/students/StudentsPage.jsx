import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { RotateCcw } from 'lucide-react'
import { ResourceListPage } from '@/components/resource/ResourceListPage'
import { studentService } from '@/services/studentService'
import { courseService } from '@/services/courseService'
import { Badge } from '@/components/ui/Badge'
import { formatDate, titleCase } from '@/utils/formatters'
import { PERMISSIONS } from '@/constants/permissions'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ConfirmDialog } from '@/components/ui/ConfirmDialog'
import { useAuth } from '@/hooks/useAuth'
import { getApiErrorMessage } from '@/services/apiClient'

const STATUS_TONES = { active: 'green', on_hold: 'amber', completed: 'blue', dropped: 'red' }

// The Certification Course and Value-Added Program the student picked in the
// Student portal, on a plan that comes with one of each. Reset clears it, so
// the portal asks them again.
function ProgramChoicesCell({ row }) {
  const { hasPermission } = useAuth()
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const reset = useMutation({
    mutationFn: () => studentService.resetProgramChoices(row.id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['students'] })
      queryClient.invalidateQueries({ queryKey: ['lead-program-choices'] })
      setConfirming(false)
    },
  })

  const chosen = row.program_choices
  if (!chosen) return <span className="text-slate-400">—</span>

  return (
    <div className="flex items-start gap-2">
      <div className="min-w-0 text-xs leading-relaxed">
        {chosen.track ? (
          // A pick made under the earlier rule: a whole option.
          <>
            <p className="font-medium text-slate-800">{chosen.track_title}</p>
            <p className="text-slate-500">{chosen.includes.join(', ')}</p>
          </>
        ) : (
          <>
            <p className="text-slate-800">
              <span className="text-slate-400">Certification:</span> {chosen.certification_title}
            </p>
            <p className="text-slate-800">
              <span className="text-slate-400">Value-added:</span> {chosen.value_added_title}
            </p>
          </>
        )}
        {reset.isError && <p className="text-red-600">{getApiErrorMessage(reset.error)}</p>}
      </div>
      {hasPermission(PERMISSIONS.STUDENTS_UPDATE) && (
        <button
          type="button"
          onClick={() => setConfirming(true)}
          title="Reset programs of choice"
          aria-label={`Reset programs of choice for ${row.first_name} ${row.last_name}`}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      )}
      <ConfirmDialog
        isOpen={confirming}
        title="Reset programs of choice?"
        message={`This clears ${row.first_name}'s Certification Course and Value-Added Program. They will be asked to choose again the next time they open the Student Portal.`}
        confirmLabel={reset.isPending ? 'Resetting…' : 'Reset'}
        onConfirm={() => reset.mutate()}
        onCancel={() => setConfirming(false)}
      />
    </div>
  )
}

const columns = [
  { key: 'name', header: 'Name', render: (row) => `${row.first_name} ${row.last_name}` },
  { key: 'email', header: 'Email' },
  { key: 'admission_date', header: 'Admitted', render: (row) => formatDate(row.admission_date) },
  {
    key: 'status',
    header: 'Status',
    render: (row) => <Badge tone={STATUS_TONES[row.status] ?? 'slate'}>{titleCase(row.status)}</Badge>,
  },
  { key: 'program_choices', header: 'Programs of choice', render: (row) => <ProgramChoicesCell row={row} /> },
]

export function StudentsPage() {
  const { data: courses, isLoading } = useQuery({
    queryKey: ['courses-options'],
    queryFn: () => courseService.list({ page_size: 100 }),
  })

  if (isLoading) return <LoadingSpinner />

  const createFields = [
    { name: 'first_name', label: 'First Name', required: true },
    { name: 'last_name', label: 'Last Name', required: true },
    { name: 'email', label: 'Email', type: 'email', required: true },
    { name: 'phone', label: 'Phone' },
    {
      name: 'course_id',
      label: 'Course',
      type: 'select',
      options: (courses?.items ?? []).map((course) => ({ value: course.id, label: course.name })),
    },
    { name: 'admission_date', label: 'Admission Date', type: 'date', required: true },
  ]

  return (
    <ResourceListPage
      title="Students"
      queryKey="students"
      service={studentService}
      columns={columns}
      createFields={createFields}
      createPermission={PERMISSIONS.STUDENTS_CREATE}
      transformCreatePayload={(values) => ({ ...values, course_id: values.course_id || undefined })}
    />
  )
}
