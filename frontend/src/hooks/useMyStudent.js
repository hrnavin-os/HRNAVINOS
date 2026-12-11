import { useQuery } from '@tanstack/react-query'
import { myPortalService } from '@/services/myPortalService'

export const MY_STUDENT_QUERY_KEY = ['my-student']

// The signed-in student's page: courses, what they bought, and their payments.
// Shared by every page of the Student portal, so it is fetched once.
export function useMyStudent() {
  return useQuery({ queryKey: MY_STUDENT_QUERY_KEY, queryFn: myPortalService.student })
}
