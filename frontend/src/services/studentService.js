import { apiClient } from '@/services/apiClient'
import { createResourceService } from '@/services/resourceService'

export const studentService = {
  ...createResourceService('/students'),
  // Clears the Certification Course and Value-Added Program the student
  // picked, so the Student portal asks them again.
  resetProgramChoices: async (id) => {
    const { data } = await apiClient.delete(`/students/${id}/program-choices`)
    return data
  },
}
