import { Award, Lock } from 'lucide-react'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { EmptyState, ProgressBar } from '@/components/studentAccount/CourseCardParts'
import { useAuth } from '@/hooks/useAuth'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'

/** The course certificate: issued by the institute when the course is
 * complete. Until then, a locked preview of it and how far the course has
 * got. */
export function CertificatePage() {
  const query = useMyStudent()
  const { user } = useAuth()
  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const courses = query.data.my_courses
  if (!courses.length) {
    return (
      <EmptyState icon={Award} title="No certificates yet">
        Certificates for the courses you buy will appear here once you complete them.
      </EmptyState>
    )
  }
  const name = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || query.data.name

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {courses.map((course) => (
        <section key={course.course_code ?? course.title} className="rounded-[28px] border border-orange-100 bg-white p-5 shadow-sm sm:p-6">
          {/* A preview of the certificate, faded and locked until it is issued. */}
          <div className="relative overflow-hidden rounded-2xl bg-linear-to-br from-amber-50 via-white to-orange-50 p-1.5 ring-1 ring-amber-200">
            <div className="rounded-xl border-2 border-dashed border-amber-300/80 px-6 py-8 text-center opacity-70 blur-[2px] select-none" aria-hidden="true">
              <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-amber-700">Certificate of completion</p>
              <p className="mt-3 text-xs text-slate-500">This certifies that</p>
              <p className="font-display mt-1 text-xl font-extrabold text-slate-900">{name}</p>
              <p className="mt-2 text-xs text-slate-500">has successfully completed</p>
              <p className="mt-1 text-sm font-bold text-slate-800">{course.program_name ?? course.title}</p>
              <p className="mt-4 text-[11px] font-bold uppercase tracking-widest text-brand-600">HRNAVINOS</p>
            </div>
            <span className="absolute right-4 top-4 flex h-12 w-12 items-center justify-center rounded-full bg-amber-400 text-white shadow-md">
              <Award className="h-6 w-6" aria-hidden="true" />
            </span>
            <span className="absolute inset-0 flex items-center justify-center">
              <span className="inline-flex items-center gap-2 rounded-full bg-slate-900/85 px-4 py-2 text-xs font-semibold text-white shadow-lg">
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                Unlocks when you complete the course
              </span>
            </span>
          </div>

          <div className="mt-5">
            <h2 className="mb-2 text-sm font-bold text-slate-800">{course.program_name ?? course.title}</h2>
            <ProgressBar value={course.progress} label="Course progress" />
            <p className="mt-2 text-xs text-slate-500">The institute issues your certificate when you complete the course.</p>
          </div>
        </section>
      ))}
    </div>
  )
}
