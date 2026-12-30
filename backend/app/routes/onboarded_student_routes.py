"""HTTP routes for the Attendance Coordinator's Onboarded Students menu.

Read only: the list of Onboarded Foundation leads and one student's popup.
A role restricted to a section is narrowed to it, as on every other board.
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import RequirePermissions, get_actor_scope
from app.models.user import User
from app.permissions.permission_codes import Permissions
from app.schemas.common import PaginatedResponse
from app.schemas.onboarded_student_schema import (
    OnboardedStudentDetail,
    OnboardedStudentRow,
    OnboardedStudentStats,
)
from app.services.onboarded_student_service import OnboardedStudentService

router = APIRouter(prefix="/onboarded-students", tags=["Onboarded Students"])

_view = RequirePermissions(Permissions.ONBOARDED_STUDENTS_VIEW)


@router.get("", response_model=PaginatedResponse[OnboardedStudentRow])
async def list_onboarded_students(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    stage: Literal["all", "in_batch", "awaiting_batch"] = "all",
    actor: User = Depends(_view),
) -> PaginatedResponse[OnboardedStudentRow]:
    return await OnboardedStudentService().list_page(
        page=page, page_size=page_size, search=search, stage=stage, section=await get_actor_scope(actor)
    )


@router.get("/stats", response_model=OnboardedStudentStats)
async def onboarded_student_stats(actor: User = Depends(_view)) -> OnboardedStudentStats:
    return await OnboardedStudentService().stats(section=await get_actor_scope(actor))


@router.get("/{lead_id}", response_model=OnboardedStudentDetail)
async def get_onboarded_student(lead_id: uuid.UUID, actor: User = Depends(_view)) -> OnboardedStudentDetail:
    return await OnboardedStudentService().detail(lead_id, section=await get_actor_scope(actor))
