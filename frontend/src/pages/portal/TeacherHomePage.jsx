import { useQuery } from '@tanstack/react-query'
import { CalendarDays, Users, Video } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { myPortalService } from '@/services/myPortalService'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatDate, titleCase } from '@/utils/formatters'

const STATUS_TONES = { active: 'green', on_hold: 'amber', completed: 'blue', dropped: 'red' }

function BatchCard({ batch }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{batch.name}</h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {[
              batch.schedule,
              batch.start_date && `${formatDate(batch.start_date)}${batch.end_date ? ` – ${formatDate(batch.end_date)}` : ''}`,
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </div>
        <Badge tone="blue">{titleCase(batch.status)}</Badge>
      </div>

      <div className="mt-5 grid gap-6 lg:grid-cols-2">
        <div>
          <h3 className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-slate-800">
            <CalendarDays className="h-4 w-4 text-brand-600" strokeWidth={2} aria-hidden="true" />
            Classes ({batch.classes.length})
          </h3>
          {batch.classes.length ? (
            <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
              {batch.classes.map((entry) => (
                <li key={entry.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-900">
                      <span className="mr-1 text-slate-400">{entry.sequence}.</span>
                      {entry.title}
                    </p>
                    <p className="text-xs text-slate-500">
                      {formatDate(entry.held_on)}
                      {entry.start_time && ` · ${entry.start_time}`}
                      {entry.end_time && ` – ${entry.end_time}`}
                      {entry.has_recording && ' · Recording uploaded'}
                    </p>
                  </div>
                  {entry.meet_url && (
                    <a
                      href={entry.meet_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md bg-brand-600 px-3 text-xs font-medium text-white hover:bg-brand-700"
                    >
                      <Video className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
                      Start class
                    </a>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">No classes scheduled yet.</p>
          )}
        </div>

        <div>
          <h3 className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-slate-800">
            <Users className="h-4 w-4 text-brand-600" strokeWidth={2} aria-hidden="true" />
            Students ({batch.students.length})
          </h3>
          {batch.students.length ? (
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs font-medium text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Name</th>
                    <th className="px-3 py-2">Student ID</th>
                    <th className="px-3 py-2">Phone</th>
                    <th className="px-3 py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {batch.students.map((student) => (
                    <tr key={student.id}>
                      <td className="px-3 py-2">
                        <p className="font-medium text-slate-900">{student.name}</p>
                        {student.email && <p className="text-xs text-slate-500">{student.email}</p>}
                      </td>
                      <td className="px-3 py-2 font-mono text-xs">{student.student_code ?? '—'}</td>
                      <td className="px-3 py-2 text-xs">{student.phone ?? '—'}</td>
                      <td className="px-3 py-2">
                        <Badge tone={STATUS_TONES[student.status] ?? 'slate'}>{titleCase(student.status)}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-slate-500">No students in this batch yet.</p>
          )}
        </div>
      </div>
    </section>
  )
}

/** The teacher's page: the batches they teach, with the classes and students in each. */
export function TeacherHomePage() {
  const query = useQuery({ queryKey: ['my-teacher'], queryFn: myPortalService.teacher })

  if (query.isLoading) {
    return (
      <div className="py-12">
        <LoadingSpinner />
      </div>
    )
  }
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Hi, {page.name}</h1>
        {page.specialization && <p className="text-sm text-slate-500">{page.specialization}</p>}
      </div>
      {!page.has_profile ? (
        <p className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
          Your teaching profile hasn&rsquo;t been set up yet. Please ask the institute to add you under Tutors.
        </p>
      ) : page.batches.length ? (
        page.batches.map((batch) => <BatchCard key={batch.id} batch={batch} />)
      ) : (
        <p className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
          No batches are assigned to you yet.
        </p>
      )}
    </div>
  )
}
