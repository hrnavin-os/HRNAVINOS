import { apiClient } from '@/services/apiClient'

// The Attendance Coordinator's Onboarded Students menu. Read only.
export const onboardedStudentService = {
  // params: page, page_size, search, stage ('all' | 'in_batch' | 'awaiting_batch')
  list: async (params = {}) => {
    const { data } = await apiClient.get('/onboarded-students', { params })
    return data
  },
  stats: async () => {
    const { data } = await apiClient.get('/onboarded-students/stats')
    return data
  },
  // By the Foundation lead's id - the row's `id`.
  get: async (id) => {
    const { data } = await apiClient.get(`/onboarded-students/${id}`)
    return data
  },
}
