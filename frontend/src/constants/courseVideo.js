/**
 * The video every course page plays for now, until each course has an
 * introduction of its own. Swap this for the real video's address: any MP4
 * the browser can stream (a file on the server, or a public CDN link).
 */
export const DEMO_COURSE_VIDEO = 'https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4'

/** Where a bought course opens. A course with no catalogue code still has one. */
export function coursePath(course) {
  return `/my/student/courses/${encodeURIComponent(course.course_code ?? 'my-course')}`
}
