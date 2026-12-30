import { Award, BookOpen, Receipt, UserRound } from 'lucide-react'

/**
 * The Student portal's four sections. The layout uses them for the menu bar
 * along the bottom and for the page titles. Home is a dashboard of its own.
 */
export const STUDENT_SECTIONS = [
  {
    to: '/my/student/courses',
    label: 'My Courses',
    icon: BookOpen,
    title: 'My learning',
    subtitle: 'Your courses, your classes and how far you have got.',
  },
  {
    to: '/my/student/orders',
    label: 'Orders',
    icon: Receipt,
    title: 'Orders & payments',
    subtitle: 'Every payment, its approvals and its invoice.',
  },
  {
    to: '/my/student/certificate',
    label: 'Certificate',
    icon: Award,
    title: 'Certificates',
    subtitle: 'Finish your course to earn your HRNAVINOS certificate.',
  },
  {
    to: '/my/student/profile',
    label: 'Profile',
    icon: UserRound,
    title: 'My profile',
    subtitle: 'Keep your details, documents and links up to date for placement.',
  },
]
