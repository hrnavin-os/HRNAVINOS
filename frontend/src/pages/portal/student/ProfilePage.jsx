import { IdCard, Mail, Phone } from 'lucide-react'
import { Badge } from '@/components/ui/Badge'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'
import { formatDate, formatDateTime, formatExactCurrency, titleCase } from '@/utils/formatters'

const STATUS_TONES = { active: 'green', on_hold: 'amber', completed: 'blue', dropped: 'red' }

function Card({ title, children }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="mb-4 text-sm font-semibold text-slate-900">{title}</h2>
      {children}
    </section>
  )
}

function Details({ rows }) {
  return (
    <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label}>
          <dt className="text-xs font-medium text-slate-500">{label}</dt>
          <dd className="mt-0.5 text-sm text-slate-900">{value || '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

/** The signed-in student's own details: who they are, their enrolment and
 * the course they are on. */
export function ProfilePage() {
  const query = useMyStudent()
  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const page = query.data
  const [course] = page.my_courses
  const payments = page.payments
  const initials = page.name
    .split(' ')
    .filter(Boolean)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  return (
    <div className="space-y-5">
      <section className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center">
        <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xl font-semibold text-brand-700 ring-1 ring-brand-100">
          {initials}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold text-slate-900">{page.name}</h2>
            <Badge tone={STATUS_TONES[page.status] ?? 'slate'}>{titleCase(page.status)}</Badge>
          </div>
          <div className="mt-1.5 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600">
            {page.student_code && (
              <span className="inline-flex items-center gap-1.5">
                <IdCard className="h-4 w-4 text-slate-400" aria-hidden="true" />
                <span className="font-mono">{page.student_code}</span>
              </span>
            )}
            {page.email && (
              <span className="inline-flex items-center gap-1.5">
                <Mail className="h-4 w-4 text-slate-400" aria-hidden="true" />
                {page.email}
              </span>
            )}
            {page.phone && (
              <span className="inline-flex items-center gap-1.5">
                <Phone className="h-4 w-4 text-slate-400" aria-hidden="true" />
                {page.phone}
              </span>
            )}
          </div>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Personal details">
          <Details
            rows={[
              ['Full name', page.name],
              ['Email', page.email],
              ['Mobile number', page.phone],
            ]}
          />
        </Card>

        <Card title="Enrolment">
          <Details
            rows={[
              ['Student ID', page.student_code ?? 'Issued once your batch and group are set'],
              ['Batch', page.batch_name],
              ['Admission date', formatDate(page.admission_date)],
              ['Status', titleCase(page.status)],
              ['Terms & Conditions', page.terms_signed_at ? `Signed ${formatDateTime(page.terms_signed_at)}` : 'Not signed yet'],
            ]}
          />
        </Card>

        <Card title="Course">
          {course ? (
            <Details
              rows={[
                ['Course', course.title],
                ['Program', course.program_name],
                ['Teacher', course.teacher_name],
                ['Payment plan', payments?.plan_label],
                ['Classes', course.classes_total ? `${course.classes_held} of ${course.classes_total} held` : 'Not scheduled yet'],
                ['Enrolment', course.confirmed ? 'Confirmed' : 'Payment awaiting approval'],
              ]}
            />
          ) : (
            <p className="text-sm text-slate-500">You haven&rsquo;t bought a course yet.</p>
          )}
        </Card>

        <Card title="Fees">
          {payments ? (
            <Details
              rows={[
                ['Course fee', formatExactCurrency(payments.fee)],
                ['Paid & verified', formatExactCurrency(payments.approved_amount)],
                ['Being verified', formatExactCurrency(payments.awaiting_amount)],
                ['Pending', formatExactCurrency(payments.pending_amount)],
                ['Next payment due', payments.balance_due_at ? formatDate(payments.balance_due_at) : null],
              ]}
            />
          ) : (
            <p className="text-sm text-slate-500">No fees yet.</p>
          )}
        </Card>
      </div>
    </div>
  )
}
