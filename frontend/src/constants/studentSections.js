import { Award, BookOpen, Compass, Receipt, UserRound } from 'lucide-react'

/**
 * The Student portal's five sections. The layout uses them for the menu bar
 * and the page titles; the Home page shows each as a colour card.
 *
 * Card colours follow a playful learning-app look: the brand blue leads, the
 * rest are a coral, a dark gold, a green and a violet. Every card carries
 * white text. The gold is dark (#a66800) so that white text on it is readable
 * (4.5:1 contrast); a brighter yellow would not be.
 */
export const STUDENT_SECTIONS = [
  {
    to: '/my/student/discover',
    label: 'Discover',
    icon: Compass,
    blurb: 'Find a course and pay in full, in 2 shots or on EMI.',
    // Discover opens with a banner of its own instead of a page title.
    card: {
      bg: 'bg-brand-600',
      text: 'text-white',
      muted: 'text-white/80',
      tile: 'bg-white/20',
      arrow: 'text-brand-600',
      shadow: 'shadow-brand-600/70',
    },
  },
  {
    to: '/my/student/courses',
    label: 'My Courses',
    icon: BookOpen,
    blurb: 'Your classes and how far you have got.',
    title: 'My learning',
    subtitle: 'Your courses, your classes and how far you have got.',
    card: {
      bg: 'bg-[#ec5b4b]',
      text: 'text-white',
      muted: 'text-white/85',
      tile: 'bg-white/20',
      arrow: 'text-[#ec5b4b]',
      shadow: 'shadow-[#ec5b4b]/70',
    },
  },
  {
    to: '/my/student/orders',
    label: 'Orders',
    icon: Receipt,
    blurb: 'Payments, approvals and invoices.',
    title: 'Orders & payments',
    subtitle: 'Every payment, its approvals and its invoice.',
    card: {
      bg: 'bg-[#a66800]',
      text: 'text-white',
      muted: 'text-white',
      tile: 'bg-white/20',
      arrow: 'text-[#a66800]',
      shadow: 'shadow-[#a66800]/70',
    },
  },
  {
    to: '/my/student/certificate',
    label: 'Certificate',
    icon: Award,
    blurb: 'Finish your course to earn it.',
    title: 'Certificates',
    subtitle: 'Finish your course to earn your HRNAVINOS certificate.',
    card: {
      bg: 'bg-[#2f9e55]',
      text: 'text-white',
      muted: 'text-white/85',
      tile: 'bg-white/20',
      arrow: 'text-[#2f9e55]',
      shadow: 'shadow-[#2f9e55]/70',
    },
  },
  {
    to: '/my/student/profile',
    label: 'Profile',
    icon: UserRound,
    blurb: 'Your details, documents and links.',
    title: 'My profile',
    subtitle: 'Keep your personal and education details up to date for placement.',
    card: {
      bg: 'bg-[#7c5cf2]',
      text: 'text-white',
      muted: 'text-white/85',
      tile: 'bg-white/20',
      arrow: 'text-[#7c5cf2]',
      shadow: 'shadow-[#7c5cf2]/70',
    },
  },
]
