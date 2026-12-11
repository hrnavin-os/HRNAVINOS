import { MessagesSquare, Users } from 'lucide-react'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'

/** Where the student finds their batch's group. The group itself is run on
 * WhatsApp by the HR Coordinator, who adds each student once enrolled. */
export function CommunityPage() {
  const query = useMyStudent()
  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const [course] = query.data.my_courses
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <section className="rounded-2xl border border-slate-200 p-6">
        <div className="flex items-start gap-4">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-800">
            <Users className="h-6 w-6" strokeWidth={2} aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              {course?.batch_name ? `${course.batch_name} community` : 'Your batch community'}
            </h2>
            {!course ? (
              <p className="mt-1 text-sm text-slate-600">
                Buy a course from Discover to join its batch community.
              </p>
            ) : course.confirmed ? (
              <p className="mt-1 text-sm text-slate-600">
                Your enrolment is confirmed. The HR Coordinator adds you to your batch&rsquo;s WhatsApp group, where
                class links, updates and announcements are shared
                {course.teacher_name ? ` by ${course.teacher_name} and the team` : ''}.
              </p>
            ) : (
              <p className="mt-1 text-sm text-slate-600">
                You&rsquo;ll be added to your batch&rsquo;s group once the Finance team approves your payment.
              </p>
            )}
          </div>
        </div>
      </section>
      <section className="flex items-start gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-5 text-sm text-slate-600">
        <MessagesSquare className="mt-0.5 h-5 w-5 shrink-0 text-slate-400" strokeWidth={2} aria-hidden="true" />
        <p>Not in the group yet after your enrolment was confirmed? Contact the institute and they will add you.</p>
      </section>
    </div>
  )
}
