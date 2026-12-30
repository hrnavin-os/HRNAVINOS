import { isUnplayableLink } from '@/constants/courseVideo'

// The course editor works on a copy of the program's course. Modules and
// lessons the server already knows carry their `id` (a student's completed
// lessons are stored against it, so it must survive every save); new ones
// have none until the server assigns one. Each also gets a `_key` for React
// that never leaves the browser.

let counter = 0
const nextKey = () => `new-${(counter += 1)}`

export const EMPTY_COURSE = {
  subtitle: '',
  thumbnail_url: null,
  intro_video_url: null,
  level: '',
  language: '',
  learning_outcomes: [],
  requirements: [],
  modules: [],
}

export function newModule(number) {
  return { _key: nextKey(), title: `Module ${number}`, lessons: [] }
}

export function newLesson() {
  return {
    _key: nextKey(),
    title: '',
    description: '',
    video_url: null,
    duration_seconds: null,
    resources: [],
    is_published: true,
  }
}

export function newResource(kind, fields = {}) {
  return { _key: nextKey(), kind, title: '', url: '', ...fields }
}

/** The server's course, ready to edit. */
export function toDraft(course) {
  const source = { ...EMPTY_COURSE, ...(course ?? {}) }
  return {
    ...source,
    subtitle: source.subtitle ?? '',
    level: source.level ?? '',
    language: source.language ?? '',
    modules: source.modules.map((module) => ({
      ...module,
      _key: module.id ?? nextKey(),
      lessons: module.lessons.map((lesson) => ({
        ...lesson,
        description: lesson.description ?? '',
        _key: lesson.id ?? nextKey(),
        resources: lesson.resources.map((resource) => ({ ...resource, _key: nextKey() })),
      })),
    })),
  }
}

/** The draft as the API takes it: no React keys, blanks as null. */
export function toPayload(draft) {
  const strip = ({ _key, ...rest }) => rest
  return {
    subtitle: draft.subtitle?.trim() || null,
    thumbnail_url: draft.thumbnail_url || null,
    intro_video_url: draft.intro_video_url || null,
    level: draft.level || null,
    language: draft.language?.trim() || null,
    learning_outcomes: draft.learning_outcomes.map((point) => point.trim()).filter(Boolean),
    requirements: draft.requirements.map((point) => point.trim()).filter(Boolean),
    modules: draft.modules.map((module) => ({
      ...strip(module),
      title: module.title.trim(),
      lessons: module.lessons.map((lesson) => ({
        ...strip(lesson),
        title: lesson.title.trim(),
        description: lesson.description?.trim() || null,
        video_url: lesson.video_url || null,
        resources: lesson.resources.map((resource) => ({
          ...strip(resource),
          title: resource.title.trim(),
          url: resource.url.trim(),
        })),
      })),
    })),
  }
}

/**
 * The first thing the server would refuse, said in the editor's words, so
 * the admin is taken to it instead of reading a validation error. Null when
 * the draft is fine. `where` is the tab the problem is on.
 */
export function findProblem(draft) {
  if (isUnplayableLink(draft.intro_video_url)) {
    return { where: 'page', message: 'The introduction video link must be a https YouTube or Vimeo link.' }
  }
  for (const [mi, module] of draft.modules.entries()) {
    if (!module.title.trim()) return { where: 'curriculum', message: `Module ${mi + 1} needs a title.` }
    for (const [li, lesson] of module.lessons.entries()) {
      const name = lesson.title.trim() ? `"${lesson.title.trim()}"` : `Lesson ${li + 1} of "${module.title.trim()}"`
      if (!lesson.title.trim()) return { where: 'curriculum', lesson: lesson._key, message: `${name} needs a title.` }
      if (isUnplayableLink(lesson.video_url)) {
        return { where: 'curriculum', lesson: lesson._key, message: `${name}: the video link must be a https YouTube or Vimeo link.` }
      }
      for (const resource of lesson.resources) {
        if (!resource.title.trim()) {
          return { where: 'curriculum', lesson: lesson._key, message: `${name}: every attachment and link needs a name.` }
        }
        if (resource.kind === 'link' && !/^https?:\/\/[^\s/]+\.[^\s]+/i.test(resource.url.trim())) {
          return { where: 'curriculum', lesson: lesson._key, message: `${name}: "${resource.title.trim()}" needs a full http:// or https:// address.` }
        }
      }
    }
  }
  return null
}

/** Lessons, published lessons and total running time of a draft. */
export function summarise(draft) {
  const lessons = draft.modules.flatMap((module) => module.lessons)
  return {
    modules: draft.modules.length,
    lessons: lessons.length,
    published: lessons.filter((lesson) => lesson.is_published).length,
    seconds: lessons.reduce((sum, lesson) => sum + (lesson.duration_seconds ?? 0), 0),
  }
}

export const LEVELS = [
  { value: 'beginner', label: 'Beginner' },
  { value: 'intermediate', label: 'Intermediate' },
  { value: 'advanced', label: 'Advanced' },
  { value: 'all_levels', label: 'All levels' },
]

/** What each kind of upload accepts, as the server checks it. */
export const ACCEPT = {
  video: 'video/mp4,video/webm',
  image: 'image/jpeg,image/png,image/webp,image/gif',
  file: '.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt,image/*',
}

/** How long a local video file runs, read from its own metadata, or null. */
export function readVideoDuration(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file)
    const video = document.createElement('video')
    video.preload = 'metadata'
    const done = (value) => {
      URL.revokeObjectURL(url)
      resolve(value)
    }
    video.onloadedmetadata = () => done(Number.isFinite(video.duration) ? Math.round(video.duration) : null)
    video.onerror = () => done(null)
    video.src = url
  })
}
