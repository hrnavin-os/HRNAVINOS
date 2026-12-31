"""Central registry of every permission code in the system.

Each code follows the `<module>.<action>` convention. This module is the
single source of truth consumed by the DB seed script (to populate the
`permissions` table) and by route dependencies (`RequirePermissions(...)`).
"""
from enum import StrEnum


class Permissions(StrEnum):
    # ---------- Dashboard ----------
    # The institute overview - revenue, students, tutors, placements. A whole
    # page rather than a widget on somebody else's, so it is granted like any
    # other board instead of being assumed of everyone who can log in.
    DASHBOARD_VIEW = "dashboard.view"

    # ---------- Users ----------
    USERS_VIEW = "users.view"
    USERS_CREATE = "users.create"
    USERS_UPDATE = "users.update"
    USERS_DELETE = "users.delete"

    # ---------- Staffs (Employee > Staffs) ----------
    # The staff directory: every member of staff with their full profile -
    # personal, employment, ID, address and bank details. Its own code rather
    # than riding on users.view, because a role that manages logins is not
    # automatically one that should read everybody's bank account and Aadhaar
    # number. Adding and editing staff is still the Users menu's job.
    STAFFS_VIEW = "staffs.view"

    # ---------- Departments (Employee > Departments) ----------
    DEPARTMENTS_VIEW = "departments.view"
    DEPARTMENTS_CREATE = "departments.create"
    DEPARTMENTS_UPDATE = "departments.update"
    DEPARTMENTS_DELETE = "departments.delete"

    # ---------- Roles ----------
    ROLES_VIEW = "roles.view"
    ROLES_CREATE = "roles.create"
    ROLES_UPDATE = "roles.update"
    ROLES_DELETE = "roles.delete"

    # ---------- Permissions ----------
    PERMISSIONS_VIEW = "permissions.view"
    PERMISSIONS_CREATE = "permissions.create"
    PERMISSIONS_UPDATE = "permissions.update"
    PERMISSIONS_DELETE = "permissions.delete"

    # ---------- Audit Logs ----------
    AUDIT_LOGS_VIEW = "audit_logs.view"

    # ---------- Leads / CRM ----------
    LEADS_VIEW = "leads.view"
    LEADS_CREATE = "leads.create"
    LEADS_UPDATE = "leads.update"
    LEADS_DELETE = "leads.delete"
    LEADS_ASSIGN = "leads.assign"

    # ---------- Lead Analytics ----------
    # The Statistics board. Its own code rather than LEADS_VIEW, which used to
    # gate it: it is a menu of its own, and a menu having a permission is only
    # worth anything if somebody can be given the rows without the summary of
    # them, or the summary without the rows.
    LEAD_ANALYTICS_VIEW = "lead_analytics.view"

    # ---------- Finance Analytics ----------
    # The Finance tab of Statistics: what has been collected, what is owed and
    # overdue, and the chasing that follows from it - reminding a section's
    # admins about a repayment, reporting a non-payer to HR, marking a student
    # Lost after two missed EMIs. Its own code because the chasing is an
    # action, not a reading: being able to see the intake summary is not the
    # same as being able to send people after a student's money. The Finance
    # board itself is left with approvals.
    FINANCE_ANALYTICS_VIEW = "finance_analytics.view"

    # ---------- Admissions ----------
    ADMISSIONS_VIEW = "admissions.view"
    ADMISSIONS_CREATE = "admissions.create"
    ADMISSIONS_UPDATE = "admissions.update"
    ADMISSIONS_DELETE = "admissions.delete"

    # ---------- Students ----------
    STUDENTS_VIEW = "students.view"
    STUDENTS_CREATE = "students.create"
    STUDENTS_UPDATE = "students.update"
    STUDENTS_DELETE = "students.delete"

    # ---------- Programs ----------
    # The Foundation Form's program dropdown, managed from Admin > Programs.
    PROGRAMS_VIEW = "programs.view"
    PROGRAMS_CREATE = "programs.create"
    PROGRAMS_UPDATE = "programs.update"
    PROGRAMS_DELETE = "programs.delete"

    # ---------- Courses ----------
    COURSES_VIEW = "courses.view"
    COURSES_CREATE = "courses.create"
    COURSES_UPDATE = "courses.update"
    COURSES_DELETE = "courses.delete"

    # ---------- Batches ----------
    BATCHES_VIEW = "batches.view"
    BATCHES_CREATE = "batches.create"
    BATCHES_UPDATE = "batches.update"
    BATCHES_DELETE = "batches.delete"

    # ---------- Batch Confirmation (HR Coordinator) ----------
    BATCH_CONFIRMATION_VIEW = "batch_confirmation.view"
    BATCH_CONFIRMATION_ALLOCATE = "batch_confirmation.allocate"
    BATCH_CONFIRMATION_CONFIRM = "batch_confirmation.confirm"

    # ---------- WhatsApp Links ----------
    # The board where each section's group invite link is set. A menu beside
    # Batch Confirmation rather than a tab inside it, so it is granted beside
    # it too: handing somebody the allocation board is not the same as handing
    # them the link every incoming student is about to be sent to.
    WHATSAPP_LINKS_VIEW = "whatsapp_links.view"

    # ---------- Tutors ----------
    TUTORS_VIEW = "tutors.view"
    TUTORS_CREATE = "tutors.create"
    TUTORS_UPDATE = "tutors.update"
    TUTORS_DELETE = "tutors.delete"

    # ---------- Attendance ----------
    ATTENDANCE_VIEW = "attendance.view"
    ATTENDANCE_MARK = "attendance.mark"
    ATTENDANCE_UPDATE = "attendance.update"

    # ---------- Payments ----------
    PAYMENTS_VIEW = "payments.view"
    PAYMENTS_CREATE = "payments.create"
    PAYMENTS_VERIFY = "payments.verify"
    PAYMENTS_DELETE = "payments.delete"

    # ---------- Invoices ----------
    INVOICES_VIEW = "invoices.view"
    INVOICES_CREATE = "invoices.create"
    INVOICES_UPDATE = "invoices.update"

    # ---------- Invoice Approvals ----------
    # The Operation Coordinator's sign-off on a student's payment. With
    # Finance's own approval it is what releases the invoice to the student.
    # Its own module rather than invoices.* above, which is the Finance
    # invoice register: signing a payment off is not editing an invoice.
    INVOICE_APPROVALS_VIEW = "invoice_approvals.view"
    INVOICE_APPROVALS_APPROVE = "invoice_approvals.approve"

    # ---------- Placements ----------
    PLACEMENTS_VIEW = "placements.view"
    PLACEMENTS_CREATE = "placements.create"
    PLACEMENTS_UPDATE = "placements.update"
    PLACEMENTS_DELETE = "placements.delete"

    # ---------- Notifications ----------
    NOTIFICATIONS_VIEW = "notifications.view"
    NOTIFICATIONS_CREATE = "notifications.create"

    # ---------- Tickets ----------
    TICKETS_VIEW = "tickets.view"
    TICKETS_CREATE = "tickets.create"
    TICKETS_UPDATE = "tickets.update"
    TICKETS_ASSIGN = "tickets.assign"

    # ---------- Reports ----------
    REPORTS_VIEW = "reports.view"

    # ---------- Settings ----------
    SETTINGS_VIEW = "settings.view"
    SETTINGS_UPDATE = "settings.update"

    # ---------- Google Sheets export (Settings menu) ----------
    # Its own module rather than a settings.* code: the institute details under
    # Administration > Settings and the spreadsheet the boards are mirrored
    # into are two different jobs for two different people, and a role that
    # should manage the export is not automatically one that should be able to
    # rename the institute.
    SHEET_EXPORT_VIEW = "sheet_export.view"
    SHEET_EXPORT_UPDATE = "sheet_export.update"

    # ---------- Form Collection ----------
    # Two jobs, so two codes: reading the section cards with their public links
    # and submission counts, and rewriting the form those submissions come in
    # on. The second changes what the public is asked, so it isn't handed out
    # with the first.
    FORM_COLLECTION_VIEW = "form_collection.view"
    FORM_COLLECTION_CONFIGURE = "form_collection.configure"

    # ---------- Induction Attendance ----------
    # Its own codes rather than the ATTENDANCE_* ones above: those are the
    # classroom register a Tutor marks, and reusing them would hand every tutor
    # the induction programme's board.
    #
    # Split three ways because they are three different jobs: reading where
    # students stand, recording that one attended or signed, and rewriting the
    # terms document itself. The last changes what everybody else is agreeing
    # to, so it is not something to hand out with the register.
    INDUCTION_ATTENDANCE_VIEW = "induction_attendance.view"
    INDUCTION_ATTENDANCE_MARK = "induction_attendance.mark"
    INDUCTION_ATTENDANCE_CONFIGURE = "induction_attendance.configure"

    # ---------- Student Portal ----------
    # Where staff run an enrolled batch: its classes and recordings, each
    # student's terms signature and private link, attendance and the
    # absentee calls. Its own codes rather than students.*, which belong to
    # the bare student register nothing in the sidebar links to.
    #
    # Three jobs: reading where a batch stands; marking attendance and logging
    # the absentee calls; and running the batch - scheduling classes,
    # attaching recordings, issuing and revoking students' links, recording a
    # signature taken on paper. The last decides what students can reach.
    STUDENT_PORTAL_VIEW = "student_portal.view"
    STUDENT_PORTAL_MARK = "student_portal.mark"
    STUDENT_PORTAL_MANAGE = "student_portal.manage"

    # ---------- Onboarded Students ----------
    # The Attendance Coordinator's Students menu: every Foundation lead whose
    # payment remark is Onboarded, with a read-only popup of the student's
    # details, course, fees and how far their batch has got. View only - the
    # fees stay with Finance and the Section Admins.
    ONBOARDED_STUDENTS_VIEW = "onboarded_students.view"


# The modules the role editor offers.
#
# Every code above still exists, is still enforced by its endpoints, and is
# still honoured on any role that already carries it - this list is only about
# what a person is asked to choose from. The ERP carries a dozen modules built
# ahead of the product (admissions, students, courses, batches, tutors, the
# classroom attendance register, placements, invoices, tickets, reports) whose
# pages nothing in the navigation links to. Offering their permissions made the
# picker four screens of choices, most of which grant access to a page the
# grantee cannot reach, and buried the handful that decide what somebody can
# actually do.
#
# Adding a menu means adding its module here. The list is deliberately of
# modules rather than codes: a module that is in the product should offer all
# of its actions, or the picker starts hiding capability rather than noise.
#
# Every entry in the sidebar is represented, so each menu can be granted or
# withheld on its own - test_rbac.py holds the two lists to each other. Where
# a menu had been sharing another's permission (Statistics and Form Collection
# on leads.view, WhatsApp Links on batch_confirmation.view, Notifications on
# nothing at all) it now has a code of its own, and the boot backfill hands
# that code to whoever could already reach the page.
OFFERED_MODULES: set[str] = {
    "dashboard",
    "leads",
    "lead_analytics",
    "finance_analytics",
    "form_collection",
    "programs",
    "induction_attendance",
    "student_portal",
    "onboarded_students",
    "students",
    "batch_confirmation",
    "whatsapp_links",
    "notifications",
    "payments",
    "invoice_approvals",
    "reports",
    "tickets",
    "staffs",
    "departments",
    "users",
    "roles",
    # Not a menu of its own: the role editor's own permission list is read
    # through it, so a role that can edit roles and cannot read permissions
    # gets an empty picker.
    "permissions",
    "settings",
    "sheet_export",
}

# Codes inside an offered module that nothing enforces. Granting one changes
# nothing, so offering it is a promise the app does not keep.
UNENFORCED_CODES: set[str] = {"payments.delete"}


def is_offered(code: str) -> bool:
    """Whether the role editor should offer this permission."""
    module = code.split(".", 1)[0]
    return module in OFFERED_MODULES and code not in UNENFORCED_CODES


def all_permission_definitions() -> list[dict[str, str]]:
    """Returns [{code, module, action}, ...] for every permission, derived from the enum."""
    definitions = []
    for perm in Permissions:
        module, action = perm.value.split(".", 1)
        definitions.append({"code": perm.value, "module": module, "action": action})
    return definitions
