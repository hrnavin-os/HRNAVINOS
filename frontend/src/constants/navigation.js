import {
  BadgeCheck,
  BookOpenCheck,
  ChartColumn,
  LayoutDashboard,
  Target,
  GraduationCap,
  Bell,
  ClipboardCheck,
  MessageCircle,
  Wallet,
  Users,
  Settings,
  FileChartColumn,
  FileCheck2,
  FileSignature,
  LifeBuoy,
  ListChecks,
  School,
  Sparkles,
  UserCheck,
} from 'lucide-react'
import { PERMISSIONS } from '@/constants/permissions'
import { EMPLOYEE_TABS } from '@/constants/employeeTabs'

// shortLabel: what the mobile bottom bar shows. A tab is about 70px wide, so
// anything longer than one word truncates to nothing useful there ("Batch
// Confirmation" -> "Batch C…"). Omit it and the full label is used.
// permission: the code that opens this entry. Every entry carries one of its
// own, so each menu can be granted or withheld individually in the role
// editor - no entry rides on a neighbour's code, and none is visible to
// everybody. Adding a menu here means adding its module to OFFERED_MODULES in
// backend/app/permissions/permission_codes.py, or the role editor will have no
// checkbox to grant it with. (null is still honoured, and means "visible to
// any authenticated user" - nothing uses it.)
// anyPermission: instead of `permission`, a list of codes of which any one
// opens the entry - for a page made of tabs that are each granted on their own
// (Employee), which should show when at least one of them would.
// hiddenForRoles: role names that should never see this item, regardless of permission
// hiddenForScopedUsers: hide this item for any user whose role carries a scoped_section
// (Section Admins) - section names/roles are open-ended, so this can't be a hiddenForRoles list.
// scopedUsersOnly: the inverse - show the item ONLY to Section Admins.
// reference: a page that is looked something up on, not worked - nobody is sent
// there after signing in while they have another (getLandingPath).
// Grouped for the sidebar; `group` labels a section header (omit to continue the previous group).
// `children` turns an entry into a collapsible parent instead of a link - it has
// no `to` of its own, and is hidden entirely when the user can see none of its
// children. Children are filtered by their own `permission` as usual.
export const NAV_ITEMS = [
  {
    // The institute overview: revenue, students, tutors, placements. Roles
    // that work one board of it have no use for the whole - and land on their
    // own board instead, which HomeRoute derives from this same list.
    //
    // Which roles those are is a grant rather than a list of names here: the
    // overview is a page like any other, so somebody deciding a role should
    // read it ticks Dashboard in the role editor and it appears, instead of
    // needing this file edited and the app redeployed.
    label: 'Dashboard',
    to: '/',
    permission: PERMISSIONS.DASHBOARD_VIEW,
    icon: LayoutDashboard,
    group: null,
    // Section Admins see one section's leads, so the institute-wide figures
    // aren't theirs to read even if their role is granted the page.
    hiddenForScopedUsers: true,
  },

  {
    // The statistics board: the intake read two ways, Induction and
    // Foundation. Sits above Lead Dashboard because it is the summary of what
    // those boards hold - you read the shape here and go there for the rows.
    // Named Statistics rather than Dashboard so it reads as its own thing
    // beside the institute overview above it - and being one word, it fits the
    // mobile bottom bar whole, so it needs no shortLabel.
    label: 'Statistics',
    to: '/statistics',
    permission: PERMISSIONS.LEAD_ANALYTICS_VIEW,
    icon: ChartColumn,
    group: 'Admin',
    hiddenForRoles: ['Finance'],
    hiddenForScopedUsers: true,
  },
  {
    label: 'Lead Dashboard',
    shortLabel: 'Leads',
    to: '/leads',
    permission: PERMISSIONS.LEADS_VIEW,
    icon: Target,
    hiddenForRoles: ['Finance'],
  },
  // Section Admins only: payment reminders from Finance are addressed to the
  // admins of a lead's own section, so nobody else has anything to read here.
  // Sits in their group rather than under Administration - that header comes
  // from the Employee entry, which a Section Admin can't see, so the item
  // would have rendered with no heading at all.
  {
    label: 'Notifications',
    to: '/notifications',
    permission: PERMISSIONS.NOTIFICATIONS_VIEW,
    icon: Bell,
    scopedUsersOnly: true,
  },
  {
    label: 'Form Collection',
    shortLabel: 'Forms',
    to: '/leads/form-collection',
    permission: PERMISSIONS.FORM_COLLECTION_VIEW,
    icon: FileCheck2,
    hiddenForRoles: ['Finance'],
    // Shown to Section Admins too: the page narrows itself to their own
    // section's Foundation form (FormCollectionPage).
  },
  {
    label: 'Programs',
    to: '/programs',
    permission: PERMISSIONS.PROGRAMS_VIEW,
    icon: GraduationCap,
    hiddenForRoles: ['Finance'],
    hiddenForScopedUsers: true,
  },
  {
    // Sits directly under Programs, at the foot of the Admin group, because
    // what it configures is those boards leaving the app: the spreadsheet the
    // Induction and Foundation rows are mirrored into. Named for that, and
    // kept apart from Administration > Settings, which is the institute's own
    // details and a different job for a different person.
    label: 'Google Sheets',
    shortLabel: 'Sheets',
    to: '/settings/google-sheets',
    permission: PERMISSIONS.SHEET_EXPORT_VIEW,
    icon: Settings,
    hiddenForRoles: ['Finance'],
    hiddenForScopedUsers: true,
  },

  // The induction Attendance board, one menu per marker, in the order they
  // happen to a student: they sign the terms, are picked in the poll, come to
  // the success meet, come to the foundation class. Each is the same board
  // fixed to its marker (InductionAttendancePage `only`), with that marker's
  // own summary and breakdown - worked daily, so its own heading rather than
  // four more rows under Admin.
  {
    label: 'Terms & Conditions',
    shortLabel: 'Terms',
    to: '/induction-attendance/terms',
    permission: PERMISSIONS.INDUCTION_ATTENDANCE_VIEW,
    icon: FileSignature,
    group: 'Attendance',
    // Every section's roll - not a Section Admin's to see.
    hiddenForScopedUsers: true,
  },
  {
    // The one marker a Section Admin works too, on their own section's
    // students - the API narrows both the list and the marking.
    label: 'Polls',
    to: '/polls',
    permission: PERMISSIONS.INDUCTION_ATTENDANCE_VIEW,
    icon: ListChecks,
  },
  {
    label: 'Success Meet',
    shortLabel: 'Meet',
    to: '/induction-attendance/success-meet',
    permission: PERMISSIONS.INDUCTION_ATTENDANCE_VIEW,
    icon: Sparkles,
    hiddenForScopedUsers: true,
  },
  {
    label: 'Foundation Class',
    shortLabel: 'Class',
    to: '/induction-attendance/foundation-class',
    permission: PERMISSIONS.INDUCTION_ATTENDANCE_VIEW,
    icon: School,
    hiddenForScopedUsers: true,
  },

  {
    // Worked by the HR Coordinator across every section and by each Section
    // Admin for their own (the API narrows it), so the heading names the work
    // rather than either role.
    label: 'Batch Confirmation',
    shortLabel: 'Batches',
    to: '/batch-confirmation',
    permission: PERMISSIONS.BATCH_CONFIRMATION_VIEW,
    icon: ClipboardCheck,
    group: 'Onboarding',
  },
  {
    label: 'WhatsApp Links',
    shortLabel: 'WhatsApp',
    to: '/whatsapp-links',
    permission: PERMISSIONS.WHATSAPP_LINKS_VIEW,
    icon: MessageCircle,
  },

  {
    // The Attendance Coordinator's Students menu: every Onboarded student,
    // with a read-only popup of their details, course, fees and course
    // progress. Shares the Students heading with Student Portal below - the
    // sidebar prints a heading once for consecutive entries in one group.
    label: 'Onboarded Students',
    shortLabel: 'Students',
    to: '/onboarded-students',
    permission: PERMISSIONS.ONBOARDED_STUDENTS_VIEW,
    icon: UserCheck,
    group: 'Students',
  },
  {
    // The enrolled batches: their classes and recordings, each student's
    // terms signature and private link, attendance and the absentee calls.
    // Its own heading after Onboarding, because it starts where Batch
    // Confirmation ends - the leads that reached it, as students.
    label: 'Student Portal',
    shortLabel: 'Students',
    to: '/student-portal',
    permission: PERMISSIONS.STUDENT_PORTAL_VIEW,
    icon: BookOpenCheck,
    group: 'Students',
    // A batch is drawn from every section, so it isn't a Section Admin's.
    hiddenForScopedUsers: true,
  },

  {
    // Every student's record: status, admission date and the programs they
    // chose. The two menus above are about their fees and their classes.
    label: 'Students',
    to: '/students',
    reference: true,
    permission: PERMISSIONS.STUDENTS_VIEW,
    icon: GraduationCap,
    group: 'Students',
    // Every section's students - not a Section Admin's to see.
    hiddenForScopedUsers: true,
  },

  { label: 'Finance', to: '/payments', permission: PERMISSIONS.PAYMENTS_VIEW, icon: Wallet, group: 'Finance' },
  {
    // The second of the two approvals a student's invoice waits on; the first
    // is the Finance page above. Its own page, because the Operation
    // Coordinators who give it have neither that page nor the Student Portal.
    label: 'Invoice Approvals',
    shortLabel: 'Invoices',
    to: '/invoice-approvals',
    permission: PERMISSIONS.INVOICE_APPROVALS_VIEW,
    icon: BadgeCheck,
    group: 'Finance',
  },
  {
    label: 'Reports',
    to: '/reports',
    reference: true,
    permission: PERMISSIONS.REPORTS_VIEW,
    icon: FileChartColumn,
    group: 'Finance',
    // Attendance by batch spans every section.
    hiddenForScopedUsers: true,
  },

  {
    // One page, with Staffs, Departments, Roles and Users as tabs across the
    // top rather than four links nested under a collapsible parent. Each tab
    // is still granted on its own; see EMPLOYEE_TABS.
    label: 'Employee',
    to: '/employee',
    anyPermission: EMPLOYEE_TABS.map((tab) => tab.permission),
    icon: Users,
    group: 'Administration',
  },
  {
    // The help desk. Whoever can't work it sees the tickets they raised.
    label: 'Tickets',
    to: '/tickets',
    reference: true,
    permission: PERMISSIONS.TICKETS_VIEW,
    icon: LifeBuoy,
    group: 'Administration',
  },
  { label: 'Settings', to: '/settings', permission: PERMISSIONS.SETTINGS_VIEW, icon: Settings },
]

// Every entry that owns a route, with collapsible parents flattened away.
// Use this for path lookups (e.g. the Topbar's page title) - walking NAV_ITEMS
// directly would miss anything nested under a parent.
export const NAV_LEAF_ITEMS = NAV_ITEMS.flatMap((item) => item.children ?? [item])

// Pages reached by address only, so the header can name them too.
export const UNLISTED_PAGES = [
  { to: '/admissions', label: 'Admissions' },
  { to: '/tutors', label: 'Tutors' },
  { to: '/courses', label: 'Courses' },
  { to: '/batches', label: 'Batches' },
  { to: '/attendance', label: 'Attendance' },
  { to: '/placements', label: 'Placements' },
  { to: '/companies', label: 'Companies' },
  { to: '/marketing-board', label: 'Marketing Board' },
]

// One visibility rule, shared by the sidebar and by wherever a user gets sent
// on landing. Keeping these on the same source of truth is what stops a role
// being routed to a page its own sidebar refuses to show.
export function isNavItemVisible(item, { user, hasPermission }) {
  return (
    (!item.permission || hasPermission(item.permission)) &&
    (!item.anyPermission || item.anyPermission.some((code) => hasPermission(code))) &&
    !item.hiddenForRoles?.includes(user?.role) &&
    !(item.hiddenForScopedUsers && user?.scoped_section) &&
    // The inverse of hiddenForScopedUsers: shown ONLY to a user whose role
    // carries a scoped_section (a Section Admin).
    !(item.scopedUsersOnly && !user?.scoped_section)
  )
}

export function getVisibleNavItems(context) {
  return NAV_ITEMS.map((item) =>
    item.children ? { ...item, children: item.children.filter((child) => isNavItemVisible(child, context)) } : item,
  ).filter((item) => (item.children ? item.children.length > 0 : isNavItemVisible(item, context)))
}

// The first page this user can actually open - their home. Excludes the
// Dashboard's own "/" so a role that can't see the Dashboard never gets
// redirected back to the route it was just sent away from.
export function getLandingPath(context) {
  const openable = getVisibleNavItems(context)
    .flatMap((item) => item.children ?? [item])
    .filter((item) => item.to && item.to !== '/')
  return (openable.find((item) => !item.reference) ?? openable[0])?.to ?? null
}
