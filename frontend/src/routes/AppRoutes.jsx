import { Routes, Route, Navigate } from 'react-router-dom'
import { AuthLayout } from '@/layouts/AuthLayout'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { PortalLayout } from '@/layouts/PortalLayout'
import { ProtectedRoute } from '@/routes/ProtectedRoute'
import { LoginPage } from '@/pages/auth/LoginPage'
import { StudentLoginPage } from '@/pages/auth/StudentLoginPage'
import { HomeRoute } from '@/routes/HomeRoute'
import { LeadsPage } from '@/pages/leads/LeadsPage'
import { StatisticsPage } from '@/pages/statistics/StatisticsPage'
import { FormCollectionPage } from '@/pages/leads/FormCollectionPage'
import { FoundationFormPage } from '@/pages/public/FoundationFormPage'
import { InductionFormPage } from '@/pages/public/InductionFormPage'
import { StudentLinkPage } from '@/pages/public/StudentLinkPage'
import { StudentPortalPage } from '@/pages/studentPortal/StudentPortalPage'
import { OnboardedStudentsPage } from '@/pages/onboardedStudents/OnboardedStudentsPage'
import { StudentPortalLayout } from '@/layouts/StudentPortalLayout'
import { HomePage as StudentHomePage } from '@/pages/portal/student/HomePage'
import { MyCoursesPage } from '@/pages/portal/student/MyCoursesPage'
import { CoursePage } from '@/pages/portal/student/CoursePage'
import { ProfilePage } from '@/pages/portal/student/ProfilePage'
import { CertificatePage } from '@/pages/portal/student/CertificatePage'
import { OrdersPage } from '@/pages/portal/student/OrdersPage'
import { TeacherHomePage } from '@/pages/portal/TeacherHomePage'
import { MarketingBoardPage } from '@/pages/marketing/MarketingBoardPage'
import { AdmissionsPage } from '@/pages/admissions/AdmissionsPage'
import { StudentsPage } from '@/pages/students/StudentsPage'
import { ProgramsPage } from '@/pages/programs/ProgramsPage'
import { InductionAttendancePage } from '@/pages/attendance/InductionAttendancePage'
import { CoursesPage } from '@/pages/courses/CoursesPage'
import { BatchesPage } from '@/pages/batches/BatchesPage'
import { HRCoordinatorPage } from '@/pages/hr/HRCoordinatorPage'
import { WhatsAppLinksPage } from '@/pages/hr/WhatsAppLinksPage'
import { TutorsPage } from '@/pages/tutors/TutorsPage'
import { AttendancePage } from '@/pages/attendance/AttendancePage'
import { InvoiceApprovalsPage } from '@/pages/payments/InvoiceApprovalsPage'
import { PaymentsPage } from '@/pages/payments/PaymentsPage'
import { PlacementsPage } from '@/pages/placements/PlacementsPage'
import { CompaniesPage } from '@/pages/companies/CompaniesPage'
import { TicketsPage } from '@/pages/tickets/TicketsPage'
import { NotificationsPage } from '@/pages/notifications/NotificationsPage'
import { ReportsPage } from '@/pages/reports/ReportsPage'
import { EmployeePage } from '@/pages/employee/EmployeePage'
import { SettingsPage } from '@/pages/settings/SettingsPage'
import { SheetExportPage } from '@/pages/settings/SheetExportPage'
import { NotFoundPage } from '@/pages/errors/NotFoundPage'
import { UnauthorizedPage } from '@/pages/errors/UnauthorizedPage'
import { PERMISSIONS } from '@/constants/permissions'

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AuthLayout />}>
        <Route path="/login" element={<LoginPage />} />
      </Route>
      {/* The Student Portal's own sign-in: the address on a lead's Credentials tab. */}
      <Route path="/studentlogin" element={<StudentLoginPage />} />

      <Route path="/unauthorized" element={<UnauthorizedPage />} />
      <Route path="/foundation-form" element={<FoundationFormPage />} />
      {/* Public like the Foundation Form: shared as a link, no login. */}
      <Route path="/induction-form" element={<InductionFormPage />} />
      {/* Sections are admin-managed and open-ended (Form Collection's "Add Form"
          button can create new ones at any time), so this is a dynamic route
          rather than one static entry per section. */}
      <Route path="/foundation-form/:section" element={<FoundationFormPage />} />
      {/* A student's private link: no login, the token is who they are. Kept
          short (/s/) because it is typed into WhatsApp messages and read off
          phones. */}
      <Route path="/s/:token" element={<StudentLinkPage />} />

      {/* The Student and Teacher portals: a login of those roles lands here
          from "/" (see HomeRoute), in a frame of its own with no staff menu. */}
      <Route element={<ProtectedRoute roles={['Student']} />}>
        <Route path="/my/student" element={<StudentPortalLayout />}>
          <Route index element={<Navigate to="home" replace />} />
          <Route path="home" element={<StudentHomePage />} />
          <Route path="courses" element={<MyCoursesPage />} />
          <Route path="courses/:code" element={<CoursePage />} />
          <Route path="certificate" element={<CertificatePage />} />
          <Route path="orders" element={<OrdersPage />} />
          <Route path="profile" element={<ProfilePage />} />
        </Route>
      </Route>
      <Route element={<ProtectedRoute roles={['Tutor']} />}>
        <Route element={<PortalLayout />}>
          <Route path="/my/teacher" element={<TeacherHomePage />} />
        </Route>
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<DashboardLayout />}>
          <Route path="/" element={<HomeRoute />} />
          {/* Only a login, like the bell: the bell is on every page for every
              role, and its "View all notifications" leads here. The page lists
              nobody's notifications but the caller's own, which the API needs
              only a login for too. The sidebar entry keeps NOTIFICATIONS_VIEW -
              that decides whether it is a menu item, not whether you may read
              your own history. */}
          <Route path="/notifications" element={<NotificationsPage />} />

          <Route element={<ProtectedRoute permission={PERMISSIONS.LEADS_VIEW} />}>
            <Route path="/leads" element={<LeadsPage />} />
            <Route path="/marketing-board" element={<MarketingBoardPage />} />
          </Route>
          {/* blockScoped on both, matching their nav entries: each board covers
              every section, which is not a Section Admin's to see. Each has its
              own permission rather than sharing LEADS_VIEW, so a role can be
              given the lead rows without the summary of them, or the Form
              Collection board without either. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.LEAD_ANALYTICS_VIEW} blockScoped />}>
            <Route path="/statistics" element={<StatisticsPage />} />
            {/* The board covers both halves of the intake now, not only the
                lead analytics it started as, so it lives at its own name.
                The old path is kept as a redirect - it is what anybody who
                bookmarked the board still has. */}
            <Route path="/lead-analytics" element={<Navigate to="/statistics" replace />} />
          </Route>
          {/* Not blockScoped: a Section Admin gets the page narrowed to their own
              section's Foundation form, rather than no page at all. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.FORM_COLLECTION_VIEW} />}>
            <Route path="/leads/form-collection" element={<FormCollectionPage />} />
            <Route path="/leads/foundation-form" element={<Navigate to="/leads/form-collection" replace />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.ADMISSIONS_VIEW} />}>
            <Route path="/admissions" element={<AdmissionsPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.STUDENTS_VIEW} />}>
            <Route path="/students" element={<StudentsPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.PROGRAMS_VIEW} />}>
            <Route path="/programs" element={<ProgramsPage />} />
          </Route>
          {/* blockScoped like the other Admin boards: it covers every
              section's induction roll, which is not a Section Admin's to see.
              The path is its own rather than /attendance, which is the
              classroom register a Tutor marks. */}
          {/* One page per marker, each the board fixed to it. Keyed so moving
              between two of them starts the second fresh rather than carrying
              the first one's filters and page across. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.INDUCTION_ATTENDANCE_VIEW} blockScoped />}>
            {/* The combined board's old address, for bookmarks. */}
            <Route path="/induction-attendance" element={<Navigate to="/induction-attendance/terms" replace />} />
            <Route path="/induction-attendance/terms" element={<InductionAttendancePage key="terms" only="terms" />} />
            <Route
              path="/induction-attendance/success-meet"
              element={<InductionAttendancePage key="success_meet" only="success_meet" />}
            />
            <Route
              path="/induction-attendance/foundation-class"
              element={<InductionAttendancePage key="foundation_class" only="foundation_class" />}
            />
          </Route>
          {/* Polls for everyone who works the board - a Section Admin sees
              their own section's students, which the API enforces. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.INDUCTION_ATTENDANCE_VIEW} />}>
            <Route path="/polls" element={<InductionAttendancePage key="polls" only="polls" />} />
          </Route>
          {/* The Attendance Coordinator's Students menu. Not blockScoped: the
              API narrows a section-scoped role to its own section. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.ONBOARDED_STUDENTS_VIEW} />}>
            <Route path="/onboarded-students" element={<OnboardedStudentsPage />} />
          </Route>
          {/* blockScoped like its nav entry: a batch is drawn from every
              section, so it isn't a Section Admin's to run. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.STUDENT_PORTAL_VIEW} blockScoped />}>
            <Route path="/student-portal" element={<StudentPortalPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.COURSES_VIEW} />}>
            <Route path="/courses" element={<CoursesPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.BATCHES_VIEW} />}>
            <Route path="/batches" element={<BatchesPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.BATCH_CONFIRMATION_VIEW} />}>
            <Route path="/batch-confirmation" element={<HRCoordinatorPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.WHATSAPP_LINKS_VIEW} />}>
            <Route path="/whatsapp-links" element={<WhatsAppLinksPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.TUTORS_VIEW} />}>
            <Route path="/tutors" element={<TutorsPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.ATTENDANCE_VIEW} />}>
            <Route path="/attendance" element={<AttendancePage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.PAYMENTS_VIEW} />}>
            <Route path="/payments" element={<PaymentsPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.INVOICE_APPROVALS_VIEW} />}>
            <Route path="/invoice-approvals" element={<InvoiceApprovalsPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.PLACEMENTS_VIEW} />}>
            <Route path="/placements" element={<PlacementsPage />} />
            <Route path="/companies" element={<CompaniesPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.TICKETS_VIEW} />}>
            <Route path="/tickets" element={<TicketsPage />} />
          </Route>
          <Route element={<ProtectedRoute permission={PERMISSIONS.REPORTS_VIEW} />}>
            <Route path="/reports" element={<ReportsPage />} />
          </Route>
          {/* Staffs, Departments, Roles and Users are tabs of this one page,
              each gated by its own permission inside it - so the route only
              asks for a login, and the page sends away anybody who can open
              none of its tabs. */}
          <Route element={<ProtectedRoute />}>
            <Route path="/employee" element={<EmployeePage />} />
          </Route>
          {/* Where these four used to live, kept so old links and bookmarks
              land on the right tab. */}
          {['staffs', 'departments', 'roles', 'users'].map((tab) => (
            <Route key={tab} path={`/${tab}`} element={<Navigate to={`/employee?tab=${tab}`} replace />} />
          ))}
          <Route element={<ProtectedRoute permission={PERMISSIONS.SETTINGS_VIEW} />}>
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          {/* Its own gate, not SETTINGS_VIEW: the Google Sheets export is the
              Admin group's menu under Programs, and the roles that manage it
              are not the ones that edit the institute's own details. */}
          <Route element={<ProtectedRoute permission={PERMISSIONS.SHEET_EXPORT_VIEW} />}>
            <Route path="/settings/google-sheets" element={<SheetExportPage />} />
          </Route>
        </Route>
      </Route>

      <Route path="/404" element={<NotFoundPage />} />
      <Route path="*" element={<Navigate to="/404" replace />} />
    </Routes>
  )
}
