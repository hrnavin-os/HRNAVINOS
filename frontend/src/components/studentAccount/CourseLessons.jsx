import { useState } from 'react'
import {
  ArrowRight,
  Check,
  ChevronDown,
  ChevronRight,
  CirclePlay,
  Download,
  ExternalLink,
  FileText,
  PlayCircle,
} from 'lucide-react'
import { ErrorMessage } from '@/components/ui/ErrorMessage'
import { CourseThumbnail } from '@/components/studentAccount/CourseCardParts'
import { formatDuration, formatTotalDuration, mediaUrl, videoEmbedUrl } from '@/constants/courseVideo'

/**
 * The course page's player: the course introduction, or the lesson the
 * student picked. Shows the thumbnail until played. An uploaded video plays
 * in the page and reports when it ends; a YouTube or Vimeo one is embedded.
 * `playing` is the page's: picking a lesson from the list plays it at once.
 */
export function CoursePlayer({ src, title, caption, index, image, playing, onPlay, onEnded }) {
  const embed = videoEmbedUrl(src)

  return (
    <div className="overflow-hidden rounded-[28px] bg-slate-950 shadow-lg ring-1 ring-slate-900/10">
      {playing && src ? (
        embed ? (
          <iframe
            key={embed}
            src={`${embed}${embed.includes('?') ? '&' : '?'}autoplay=1`}
            title={title}
            className="aspect-video w-full"
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            allowFullScreen
          />
        ) : (
          <video
            key={src}
            className="aspect-video w-full bg-black"
            src={mediaUrl(src)}
            controls
            autoPlay
            playsInline
            controlsList="nodownload"
            onEnded={onEnded}
          >
            Your browser can’t play this video.
          </video>
        )
      ) : (
        <button
          type="button"
          onClick={onPlay}
          disabled={!src}
          className="group block w-full text-left focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-300 disabled:cursor-default"
          aria-label={`Play ${title}`}
        >
          <CourseThumbnail index={index} title={title} caption={caption} image={image} large />
        </button>
      )}
    </div>
  )
}

/** A lesson's handouts and links, under the player. */
export function LessonResources({ resources }) {
  if (!resources?.length) return null
  return (
    <ul className="mt-4 grid gap-2 sm:grid-cols-2">
      {resources.map((resource) => {
        const file = resource.kind === 'file'
        return (
          <li key={`${resource.kind}-${resource.url}`}>
            <a
              href={mediaUrl(resource.url)}
              target="_blank"
              rel="noreferrer"
              download={file ? '' : undefined}
              className="flex items-center gap-3 rounded-2xl border border-slate-200 px-3.5 py-2.5 text-sm font-semibold text-slate-700 hover:border-brand-300 hover:text-brand-700"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                {file ? <FileText className="h-4 w-4" aria-hidden="true" /> : <ExternalLink className="h-4 w-4" aria-hidden="true" />}
              </span>
              <span className="min-w-0 flex-1 truncate">{resource.title}</span>
              {file ? (
                <Download className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              ) : (
                <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              )}
            </a>
          </li>
        )
      })}
    </ul>
  )
}

/** The tick in front of a lesson: done or not, and a button to change it. */
function Tick({ lesson, number, onToggle, pending }) {
  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={pending}
      aria-pressed={lesson.completed}
      aria-label={lesson.completed ? `Mark "${lesson.title}" not done` : `Mark "${lesson.title}" done`}
      className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[11px] font-bold transition-colors disabled:opacity-50 ${
        lesson.completed
          ? 'bg-green-500 text-white hover:bg-green-600'
          : 'border border-slate-300 bg-white text-slate-500 hover:border-green-500 hover:text-green-600'
      }`}
    >
      {lesson.completed ? <Check className="h-3.5 w-3.5" strokeWidth={3} aria-hidden="true" /> : number}
    </button>
  )
}

/**
 * The recorded lessons, module by module: tick a lesson off, or pick it to
 * play. The playing lesson is highlighted.
 */
export function RecordedLessons({ content, currentId, onPick, onToggle, pendingId, error }) {
  const [closed, setClosed] = useState(() => new Set())
  let number = 0

  return (
    <div>
      {error && (
        <div className="px-4 pt-3">
          <ErrorMessage message={error} />
        </div>
      )}
      {content.modules.map((module) => {
        const isClosed = closed.has(module.id)
        const done = module.lessons.filter((lesson) => lesson.completed).length
        const seconds = module.lessons.reduce((sum, lesson) => sum + (lesson.duration_seconds ?? 0), 0)
        const first = number
        number += module.lessons.length
        return (
          <section key={module.id} className="border-b border-slate-100 last:border-b-0">
            <button
              type="button"
              onClick={() =>
                setClosed((current) => {
                  const next = new Set(current)
                  if (next.has(module.id)) next.delete(module.id)
                  else next.add(module.id)
                  return next
                })
              }
              aria-expanded={!isClosed}
              className="flex w-full items-start gap-2 bg-slate-50 px-4 py-3 text-left hover:bg-slate-100"
            >
              {isClosed ? (
                <ChevronRight className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              ) : (
                <ChevronDown className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
              )}
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-bold text-slate-900">{module.title}</span>
                <span className="mt-0.5 block text-xs text-slate-500">
                  {[`${done}/${module.lessons.length} done`, formatTotalDuration(seconds)].filter(Boolean).join(' · ')}
                </span>
              </span>
            </button>
            {!isClosed && (
              <ol>
                {module.lessons.map((lesson, li) => {
                  const current = lesson.id === currentId
                  return (
                    <li
                      key={lesson.id}
                      className={`flex items-start gap-3 px-4 py-3 ${current ? 'bg-brand-50/70' : 'hover:bg-slate-50'}`}
                    >
                      <Tick
                        lesson={lesson}
                        number={first + li + 1}
                        pending={pendingId === lesson.id}
                        onToggle={() => onToggle(lesson)}
                      />
                      <button type="button" onClick={() => onPick(lesson)} className="min-w-0 flex-1 text-left">
                        <span className={`block text-sm font-semibold ${current ? 'text-brand-700' : 'text-slate-800'}`}>
                          {lesson.title}
                        </span>
                        <span className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
                          {lesson.video_url ? (
                            <>
                              {current ? (
                                <PlayCircle className="h-3.5 w-3.5 text-brand-600" aria-hidden="true" />
                              ) : (
                                <CirclePlay className="h-3.5 w-3.5" aria-hidden="true" />
                              )}
                              {current ? 'Now playing' : formatDuration(lesson.duration_seconds) || 'Video'}
                            </>
                          ) : (
                            <>
                              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                              Reading
                            </>
                          )}
                          {lesson.resources.length > 0 && <span>· {lesson.resources.length} resource{lesson.resources.length === 1 ? '' : 's'}</span>}
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ol>
            )}
          </section>
        )
      })}
    </div>
  )
}
