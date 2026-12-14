import { MEDIA_BASE_URL } from '@/constants/config'

/**
 * The video a course page plays when its program has no introduction video
 * of its own yet (set one on Programs > Edit > Course Page). Any MP4 the
 * browser can stream: a file on the server, or a public CDN link.
 */
export const DEMO_COURSE_VIDEO = 'https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4'

/** Where a bought course opens. A course with no catalogue code still has one. */
export function coursePath(course) {
  return `/my/student/courses/${encodeURIComponent(course.course_code ?? 'my-course')}`
}

/** A file the course editor uploaded (/uploads/...) as an address the browser can load. */
export function mediaUrl(url) {
  if (!url) return null
  return url.startsWith('/uploads/') ? `${MEDIA_BASE_URL}${url}` : url
}

/**
 * The player address of a YouTube or Vimeo link, or null when the link is
 * neither - an uploaded video plays in a <video> instead.
 */
export function videoEmbedUrl(url) {
  if (!url) return null
  let parsed
  try {
    parsed = new URL(url)
  } catch {
    return null
  }
  const host = parsed.hostname.replace(/^(www\.|m\.)/, '')
  if (host === 'youtu.be') {
    const id = parsed.pathname.slice(1).split('/')[0]
    return id ? `https://www.youtube-nocookie.com/embed/${id}?rel=0` : null
  }
  if (host === 'youtube.com') {
    const id =
      parsed.searchParams.get('v') ??
      parsed.pathname.match(/^\/(?:embed|shorts|live)\/([^/?]+)/)?.[1]
    return id ? `https://www.youtube-nocookie.com/embed/${id}?rel=0` : null
  }
  if (host === 'vimeo.com' || host === 'player.vimeo.com') {
    const id = parsed.pathname.match(/(\d{5,})/)?.[1]
    return id ? `https://player.vimeo.com/video/${id}` : null
  }
  return null
}

/** Whether a lesson video is a link that is not YouTube or Vimeo (and so won't play). */
export function isUnplayableLink(url) {
  return Boolean(url) && !url.startsWith('/uploads/') && !videoEmbedUrl(url)
}

/** 754 -> "12:34", 3725 -> "1:02:05". */
export function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(Number(seconds))) return ''
  const total = Math.round(Number(seconds))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = String(total % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`
}

/** "12:34" or "1:02:05" or "45" (minutes) -> seconds; '' -> null; anything else -> undefined. */
export function parseDuration(text) {
  const value = (text ?? '').trim()
  if (!value) return null
  if (/^\d+$/.test(value)) return Number(value) * 60
  const parts = value.split(':')
  if (parts.length > 3 || parts.some((part) => !/^\d+$/.test(part))) return undefined
  return parts.reduce((sum, part) => sum * 60 + Number(part), 0)
}

/** A total running time for a list of lessons: "1h 45m" or "38m". */
export function formatTotalDuration(seconds) {
  const minutes = Math.round((seconds ?? 0) / 60)
  if (!minutes) return null
  const h = Math.floor(minutes / 60)
  return h ? `${h}h ${minutes % 60}m` : `${minutes}m`
}
