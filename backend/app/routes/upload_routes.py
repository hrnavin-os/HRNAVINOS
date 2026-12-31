"""Uploaded files, served to the people allowed to see each one.

They used to be a public folder: anybody holding a link to a payment
screenshot could open it without signing in. Each request now needs the media
cookie set at sign-in (see app/core/media_cookie.py) and, by the folder the
file is in, the same access as the page that shows it.
"""
import uuid
from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.staticfiles import StaticFiles

from app.config.settings import settings
from app.core.dependencies import get_role_permission_codes, get_user_role, user_from_token
from app.core.media_cookie import MEDIA_COOKIE, MEDIA_PATH
from app.core.security import TokenType
from app.exceptions.base import ForbiddenError, NotFoundError, PasswordChangeRequiredError
from app.models.lead import Lead
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.permissions.permission_codes import Permissions as P

router = APIRouter(prefix=MEDIA_PATH, include_in_schema=False)

# Payment screenshots: every board whose popup shows them.
_LEAD_FILES = {
    P.LEADS_VIEW, P.PAYMENTS_VIEW, P.INVOICE_APPROVALS_VIEW, P.FINANCE_ANALYTICS_VIEW,
    P.BATCH_CONFIRMATION_VIEW, P.STUDENT_PORTAL_VIEW, P.ONBOARDED_STUDENTS_VIEW,
}
# ID copies and certificates of staff: whoever may read those on the record
# itself (user_routes._can_read_staff_profile).
_STAFF_FILES = {P.STAFFS_VIEW, P.USERS_CREATE, P.USERS_UPDATE}
# A student's photo, resume, certificates and signed terms.
_STUDENT_FILES = {P.STUDENT_PORTAL_VIEW, P.STUDENTS_VIEW, P.ONBOARDED_STUDENTS_VIEW}


async def _owns_lead(user: User, lead_id: uuid.UUID) -> bool:
    return (
        await Student.find_one(
            {
                "user_id": user.id,
                "is_deleted": False,
                "$or": [{"lead_id": lead_id}, {"purchase_lead_id": lead_id}],
            }
        )
        is not None
    )


async def _owns_file(user: User, url: str) -> bool:
    """Whether this is a file on the student's own record."""
    if user.avatar_url == url:
        return True
    return (
        await Student.find_one(
            {
                "user_id": user.id,
                "is_deleted": False,
                "$or": [{"profile.documents.url": url}, {"terms.signed_copy_url": url}],
            }
        )
        is not None
    )


async def _may_open(user: User, role: Role | None, path: str) -> bool:
    if role and role.name == "Super Admin":
        return True
    granted = await get_role_permission_codes(role)
    folder, _, rest = path.partition("/")

    if folder == "programs":
        # The course itself: every student and member of staff.
        return True
    if folder == "leads":
        try:
            lead_id = uuid.UUID(rest.split("/")[0])
        except ValueError:
            return False
        if granted & _LEAD_FILES:
            if role is None or role.scoped_section is None:
                return True
            # A Section Admin: their own section's leads, and the purchases
            # made in the Student Portal, which have no section.
            lead = await Lead.get(lead_id)
            return lead is not None and lead.section in (role.scoped_section, None)
        return await _owns_lead(user, lead_id)
    if folder == "staff":
        return bool(granted & _STAFF_FILES)
    if folder in ("students", "terms"):
        return bool(granted & _STUDENT_FILES) or await _owns_file(user, f"{MEDIA_PATH}/{path}")
    # A folder this doesn't know: closed until somebody says who may open it.
    return False


@router.api_route("/{path:path}", methods=["GET", "HEAD"])
async def open_upload(path: str, request: Request) -> Response:
    user = await user_from_token(request.cookies.get(MEDIA_COOKIE), TokenType.MEDIA)
    if user.must_change_password:
        raise PasswordChangeRequiredError()
    # Checked as asked for, so "programs/../leads/x" can't borrow the access
    # of the folder it starts with.
    if any(part in ("", ".", "..") for part in path.split("/")) or "\\" in path:
        raise NotFoundError("File not found.")
    if not await _may_open(user, await get_user_role(user), path):
        raise ForbiddenError("You do not have permission to open this file.")

    folder = Path(settings.UPLOAD_DIR)
    if not (folder / path).is_file():
        raise NotFoundError("File not found.")
    # StaticFiles still does the serving: types, 304s, and the byte ranges a
    # video needs to seek.
    response = await StaticFiles(directory=folder).get_response(path, request.scope)
    # Never kept by a shared cache, and asked for again after signing out.
    response.headers["Cache-Control"] = "private, no-cache"
    return response
