import { apiClient } from '@/services/apiClient'
import { createResourceService } from '@/services/resourceService'

export const programService = {
  ...createResourceService('/programs'),

  // The program's course page and curriculum (modules of recorded lessons).
  getCourse: async (id) => {
    const { data } = await apiClient.get(`/programs/${id}/course`)
    return data
  },
  saveCourse: async (id, course) => {
    const { data } = await apiClient.put(`/programs/${id}/course`, course)
    return data
  },
  // kind: 'video' (MP4/WEBM), 'file' (a lesson handout) or 'image' (the
  // thumbnail). Returns { url, file_name, size }; the file is on the course
  // only once the course is saved with that url. onProgress gets 0-100.
  uploadCourseFile: async (id, { kind, file, onProgress, signal }) => {
    const form = new FormData()
    form.append('kind', kind)
    form.append('file', file)
    const { data } = await apiClient.post(`/programs/${id}/course/uploads`, form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      signal,
      onUploadProgress: (event) => {
        if (onProgress && event.total) onProgress(Math.round((event.loaded / event.total) * 100))
      },
    })
    return data
  },
}
