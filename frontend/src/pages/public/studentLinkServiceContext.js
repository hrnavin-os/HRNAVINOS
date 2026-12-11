import { createContext } from 'react'
import { studentLinkService } from '@/services/studentPortalService'

// Where the student link page gets and sends its data. The real API by
// default; the demo page (/demo-student) swaps in an in-memory one so the same
// screens can be shown without a real student or a backend.
export const StudentLinkServiceContext = createContext(studentLinkService)
