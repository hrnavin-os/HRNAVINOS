// Mirrors backend/app/permissions/permission_codes.py — keep in sync.
export const PERMISSIONS = {
  // The institute overview at "/". Granted like any other board rather than
  // assumed of everyone who can log in - see navigation.js.
  DASHBOARD_VIEW: 'dashboard.view',

  USERS_VIEW: 'users.view',
  USERS_CREATE: 'users.create',
  USERS_UPDATE: 'users.update',
  USERS_DELETE: 'users.delete',

  // Employee > Staffs: the staff directory with every profile section, bank
  // and ID details included - its own code so reading those is not the same
  // grant as reading the login list.
  STAFFS_VIEW: 'staffs.view',

  DEPARTMENTS_VIEW: 'departments.view',
  DEPARTMENTS_CREATE: 'departments.create',
  DEPARTMENTS_UPDATE: 'departments.update',
  DEPARTMENTS_DELETE: 'departments.delete',

  BATCH_CONFIRMATION_VIEW: 'batch_confirmation.view',
  BATCH_CONFIRMATION_ALLOCATE: 'batch_confirmation.allocate',
  BATCH_CONFIRMATION_CONFIRM: 'batch_confirmation.confirm',

  // The WhatsApp Links board. Its own code rather than the Batch Confirmation
  // one it used to share, so the two menus are granted separately.
  WHATSAPP_LINKS_VIEW: 'whatsapp_links.view',

  ROLES_VIEW: 'roles.view',
  ROLES_CREATE: 'roles.create',
  ROLES_UPDATE: 'roles.update',
  ROLES_DELETE: 'roles.delete',

  PERMISSIONS_VIEW: 'permissions.view',

  AUDIT_LOGS_VIEW: 'audit_logs.view',

  // The induction Attendance board. Its own codes rather than the
  // ATTENDANCE_* ones - those are the classroom register a Tutor marks.
  INDUCTION_ATTENDANCE_VIEW: 'induction_attendance.view',
  INDUCTION_ATTENDANCE_MARK: 'induction_attendance.mark',
  INDUCTION_ATTENDANCE_CONFIGURE: 'induction_attendance.configure',

  // The Student Portal: reading a batch, marking attendance and logging the
  // absentee calls, and running the batch (classes, recordings, links, terms).
  STUDENT_PORTAL_VIEW: 'student_portal.view',
  STUDENT_PORTAL_MARK: 'student_portal.mark',
  STUDENT_PORTAL_MANAGE: 'student_portal.manage',

  // The Attendance Coordinator's Students menu: the Onboarded students, with
  // a read-only popup of their details, course, fees and course progress.
  ONBOARDED_STUDENTS_VIEW: 'onboarded_students.view',

  LEADS_VIEW: 'leads.view',
  LEADS_CREATE: 'leads.create',
  LEADS_UPDATE: 'leads.update',
  LEADS_DELETE: 'leads.delete',
  LEADS_ASSIGN: 'leads.assign',

  // The Statistics board. Its own code rather than LEADS_VIEW, so the summary
  // and the rows it summarises can be granted apart.
  LEAD_ANALYTICS_VIEW: 'lead_analytics.view',
  FINANCE_ANALYTICS_VIEW: 'finance_analytics.view',

  ADMISSIONS_VIEW: 'admissions.view',
  ADMISSIONS_CREATE: 'admissions.create',

  STUDENTS_VIEW: 'students.view',
  STUDENTS_CREATE: 'students.create',
  STUDENTS_UPDATE: 'students.update',
  STUDENTS_DELETE: 'students.delete',

  PROGRAMS_VIEW: 'programs.view',
  PROGRAMS_CREATE: 'programs.create',
  PROGRAMS_UPDATE: 'programs.update',
  PROGRAMS_DELETE: 'programs.delete',

  COURSES_VIEW: 'courses.view',
  COURSES_CREATE: 'courses.create',
  COURSES_UPDATE: 'courses.update',
  COURSES_DELETE: 'courses.delete',

  BATCHES_VIEW: 'batches.view',
  BATCHES_CREATE: 'batches.create',

  TUTORS_VIEW: 'tutors.view',
  TUTORS_CREATE: 'tutors.create',

  ATTENDANCE_VIEW: 'attendance.view',
  ATTENDANCE_MARK: 'attendance.mark',

  PAYMENTS_VIEW: 'payments.view',
  PAYMENTS_VERIFY: 'payments.verify',

  INVOICES_VIEW: 'invoices.view',

  // The Operation Coordinator's approval of a student's payment, which with
  // Finance's lets the student download its invoice.
  INVOICE_APPROVALS_VIEW: 'invoice_approvals.view',
  INVOICE_APPROVALS_APPROVE: 'invoice_approvals.approve',

  PLACEMENTS_VIEW: 'placements.view',
  PLACEMENTS_CREATE: 'placements.create',

  NOTIFICATIONS_VIEW: 'notifications.view',

  TICKETS_VIEW: 'tickets.view',
  TICKETS_CREATE: 'tickets.create',

  REPORTS_VIEW: 'reports.view',

  SETTINGS_VIEW: 'settings.view',
  SETTINGS_UPDATE: 'settings.update',

  // The Settings menu under Programs: the Google spreadsheet the Induction and
  // Foundation boards are mirrored into. Its own module rather than a
  // settings.* code - see permission_codes.py for why.
  SHEET_EXPORT_VIEW: 'sheet_export.view',
  SHEET_EXPORT_UPDATE: 'sheet_export.update',

  // Reading the Form Collection board, and rewriting the form behind it.
  FORM_COLLECTION_VIEW: 'form_collection.view',
  FORM_COLLECTION_CONFIGURE: 'form_collection.configure',
}
