import { Award, Lock } from 'lucide-react'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { LoadingSpinner } from '@/components/ui/LoadingSpinner'
import { ProgressBar } from '@/components/studentAccount/CourseCardParts'
import { useMyStudent } from '@/hooks/useMyStudent'
import { getApiErrorMessage } from '@/services/apiClient'

/** The course certificate: issued by the institute when the course is
 * complete. Until then, how far the course has got. */
export function CertificatePage() {
  const query = useMyStudent()
  if (query.isLoading) return <LoadingSpinner />
  if (query.isError) return <ErrorMessage message={getApiErrorMessage(query.error)} />

  const courses = query.data.my_courses
  if (!courses.length) {
    return (
      <p className="py-16 text-center text-sm text-slate-500">
        Certificates for the courses you buy will appear here once you complete them.
      </p>
    )
  }
  return (
    <div className="grid gap-5 md:grid-cols-2">
      {courses.map((course) => (
        <section key={course.course_code ?? course.title} className="rounded-xl border border-slate-200 bg-white shadow-sm p-5">
          <div className="flex items-start gap-4">
            <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-400">
              <Award className="h-6 w-6" strokeWidth={2} aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
              <h2 className="font-semibold text-slate-900">{course.program_name ?? course.title}</h2>
              <p className="mt-1 inline-flex items-center gap-1 text-xs text-slate-500">
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                Issued by the institute when you complete the course
              </p>
            </div>
          </div>
          <div className="mt-4">
            <ProgressBar value={course.progress} label="Course progress" />
          </div>
        </section>
      ))}
    </div>
  )
}
