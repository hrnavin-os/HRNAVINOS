import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, IdCard, TrendingUp, Wallet } from 'lucide-react'
import { Modal } from '@/components/ui/Modal'
import { Badge } from '@/components/ui/Badge'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { FoundationGroupBadge } from '@/components/leads/FoundationGroupBadge'
import { ProgressBar } from '@/components/studentAccount/CourseCardParts'
import { onboardedStudentService } from '@/services/onboardedStudentService'
import { getApiErrorMessage } from '@/services/apiClient'
import { LEAD_STAGE_BY_VALUE, formatLeadSource } from '@/constants/leadStages'
import { INSTALLMENT_MODE_OPTIONS, PAYMENT_PLAN_LABELS } from '@/constants/installmentPaymentModes'
import { formatDate, formatDateTime, formatExactCurrency, titleCase } from '@/utils/formatters'

const MODE_LABELS = Object.fromEntries(INSTALLMENT_MODE_OPTIONS.map((mode) => [mode.value, mode.label]))

// Finance's verification of each payment, as the student's own portal words it.
const PAYMENT_STATUS = {
  approved: { label: 'Approved', tone: 'green' },
  awaiting: { label: 'Being verified', tone: 'amber' },
  rejected: { label: 'Rejected', tone: 'red' },
}

// A label over its value, in a two- or three-column grid. An empty value
// reads as a dash rather than leaving a hole in the grid.
function Fields({ items }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-xs font-medium text-slate-500">{label}</dt>
          <dd className="mt-0.5 truncate text-sm text-slate-900">{value || value === 0 ? value : '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

function FeeTile({ label, value, tone = 'text-slate-900', hint }) {
  return (
    <div className="rounded-md border border-slate-200 px-3 py-2">
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className={`mt-0.5 text-base font-semibold tabular-nums ${tone}`}>{formatExactCurrency(value)}</p>
      {hint && <p className="text-[11px] text-slate-500">{hint}</p>}
    </div>
  )
}

function BasicDetails({ basic }) {
  const stage = LEAD_STAGE_BY_VALUE[basic.lead_status]
  return (
    <Fields
      items={[
        ['Name', basic.name],
        ['Student ID', basic.student_code],
        ['Mobile', basic.phone],
        ['Email', basic.email],
        ['WhatsApp', basic.whatsapp_number],
        ['Section', basic.section ? `${basic.section.toUpperCase()} Section` : null],
        ['Foundation group', basic.foundation_group ? <FoundationGroupBadge group={basic.foundation_group} /> : null],
        ['Stage', stage ? <Badge tone={stage.tone}>{stage.label}</Badge> : titleCase(basic.lead_status)],
        ['Lead source', basic.source ? formatLeadSource(basic.source) : null],
        ['Joined on', formatDate(basic.joined_on)],
        ['Gender', basic.gender ? titleCase(basic.gender) : null],
        ['Date of birth', basic.date_of_birth ? formatDate(basic.date_of_birth) : null],
        ['City', basic.city],
        ['Qualification', basic.highest_qualification],
        ['Portal login', basic.has_portal_login ? <Badge tone="green">Active</Badge> : <Badge>Not yet</Badge>],
        ['Terms signed', basic.terms_signed_at ? formatDateTime(basic.terms_signed_at) : <Badge tone="amber">Not signed</Badge>],
      ]}
    />
  )
}

function CourseDetails({ course }) {
  return (
    <Fields
      items={[
        ['Course', course.course_title],
        ['Program', course.program_name],
        ['Payment plan', course.plan_label || PAYMENT_PLAN_LABELS[course.payment_plan]],
        ['Batch', course.batch_name],
        ['Tutor', course.tutor_name],
        ['Admission date', course.admission_date ? formatDate(course.admission_date) : null],
      ]}
    />
  )
}

function FeeDetails({ fees }) {
  if (!fees) return <p className="text-sm text-slate-500">No fee is on record for this student yet.</p>
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <FeeTile label="Total fee" value={fees.fee} />
        <FeeTile label="Paid (approved)" value={fees.approved_amount} tone="text-emerald-700" />
        <FeeTile label="Being verified" value={fees.awaiting_amount} tone="text-amber-700" />
        <FeeTile
          label="Balance"
          value={fees.pending_amount}
          tone={Number(fees.pending_amount) > 0 ? 'text-red-700' : 'text-slate-900'}
          hint={fees.balance_due_at ? `Due ${formatDate(fees.balance_due_at)}` : null}
        />
      </div>

      {fees.entries.length === 0 ? (
        <p className="text-sm text-slate-500">No payments received yet.</p>
      ) : (
        <div className="overflow-x-auto rounded-md border border-slate-200">
          <table className="min-w-full text-sm">
            <thead className="bg-slate-50 text-left text-[11px] font-semibold tracking-wider text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2">Payment</th>
                <th className="px-3 py-2 text-right">Amount</th>
                <th className="px-3 py-2">Mode</th>
                <th className="px-3 py-2">Paid on</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {fees.entries.map((entry) => {
                const status = PAYMENT_STATUS[entry.status] ?? PAYMENT_STATUS.awaiting
                return (
                  <tr key={entry.index}>
                    <td className="px-3 py-2 whitespace-nowrap text-slate-800">{entry.label}</td>
                    <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">{formatExactCurrency(entry.amount)}</td>
                    <td className="px-3 py-2 whitespace-nowrap">{MODE_LABELS[entry.mode] ?? '—'}</td>
                    <td className="px-3 py-2 whitespace-nowrap">{formatDate(entry.paid_at)}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <Badge tone={status.tone}>{status.label}</Badge>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function CourseProgress({ progress }) {
  if (!progress) {
    return (
      <p className="text-sm text-slate-500">
        Not started. Progress shows once the student is placed in a batch at Batch Confirmation.
      </p>
    )
  }
  if (!progress.classes_total) {
    return <p className="text-sm text-slate-500">No classes have been scheduled for this batch yet.</p>
  }
  const next = progress.next_class
  return (
    <div className="space-y-3">
      <ProgressBar value={progress.percent} label="Course progress" />
      <p className="text-sm text-slate-700">
        <span className="font-semibold tabular-nums">{progress.classes_held}</span> of{' '}
        <span className="font-semibold tabular-nums">{progress.classes_total}</span> classes held
        {progress.classes_held > 0 && (
          <>
            , <span className="font-semibold tabular-nums">{progress.classes_attended}</span> attended (
            {Math.round(progress.attendance_percent)}%)
          </>
        )}
      </p>
      {progress.lessons_total > 0 && (
        <p className="text-sm text-slate-700">
          <span className="font-semibold tabular-nums">{progress.lessons_completed}</span> of{' '}
          <span className="font-semibold tabular-nums">{progress.lessons_total}</span> recorded lessons completed
        </p>
      )}
      <p className="text-sm text-slate-500">
        {next
          ? `Next class: ${next.title} on ${formatDate(next.held_on)}${next.start_time ? ` at ${next.start_time}` : ''}`
          : 'Every scheduled class has been held.'}
      </p>
    </div>
  )
}

const TABS = [
  { key: 'basic', label: 'Basic Details', icon: IdCard },
  { key: 'course', label: 'Course Details', icon: BookOpen },
  { key: 'fees', label: 'Fees Details', icon: Wallet },
  { key: 'progress', label: 'Course Progress', icon: TrendingUp },
]

function StudentTabs({ data }) {
  const [tab, setTab] = useState('basic')
  return (
    <div className="space-y-4">
      {/* The Lead detail popup's underlined tabs. Scrolls sideways rather than
          wrapping on a phone, with the app's slim scrollbar. */}
      <div className="table-scroll flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            aria-pressed={tab === item.key}
            className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap px-3 pb-2 text-sm font-semibold transition-colors ${
              tab === item.key
                ? 'border-b-2 border-brand-600 text-brand-600'
                : 'border-b-2 border-transparent text-slate-500 hover:text-slate-700'
            }`}
          >
            <item.icon className="h-3.5 w-3.5" strokeWidth={2} aria-hidden="true" />
            {item.label}
          </button>
        ))}
      </div>
      <div>
        {tab === 'basic' && <BasicDetails basic={data.basic} />}
        {tab === 'course' && <CourseDetails course={data.course} />}
        {tab === 'fees' && <FeeDetails fees={data.fees} />}
        {tab === 'progress' && <CourseProgress progress={data.progress} />}
      </div>
    </div>
  )
}

/**
 * One Onboarded student, read only, in tabs: basic details, course details,
 * fees and course progress. `studentId` is the row's id (the Foundation lead's).
 */
export function OnboardedStudentModal({ studentId, onClose }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['onboarded-student', studentId],
    queryFn: () => onboardedStudentService.get(studentId),
    enabled: Boolean(studentId),
  })

  return (
    <Modal
      isOpen={Boolean(studentId)}
      onClose={onClose}
      maxWidth="max-w-4xl"
      header={
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h2 className="truncate text-base font-semibold text-slate-900">{data?.basic.name ?? 'Student details'}</h2>
          {data &&
            // The same rule as the list's Status column: at Batch Confirmation
            // is what enrols a student in a batch.
            (data.basic.lead_status === 'batch_confirmation' ? (
              <Badge tone="emerald">In a batch</Badge>
            ) : (
              <Badge tone="amber">Awaiting batch</Badge>
            ))}
        </div>
      }
    >
      {isLoading ? (
        <LoadingSpinner />
      ) : error ? (
        <ErrorMessage message={getApiErrorMessage(error)} />
      ) : data ? (
        // Keyed by student, so opening another student starts back on Basic Details.
        <StudentTabs key={studentId} data={data} />
      ) : null}
    </Modal>
  )
}
