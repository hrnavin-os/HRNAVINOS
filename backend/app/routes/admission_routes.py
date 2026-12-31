"""HTTP routes for the Admissions module."""
import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import RequirePermissions
from app.models.course import Course
from app.models.student import Student
from app.models.user import User
from app.permissions.permission_codes import Permissions
from app.schemas.admission_schema import AdmissionCreate, AdmissionResponse, AdmissionUpdate
from app.schemas.common import MessageResponse, PaginatedResponse, PaginationParams
from app.services.admission_service import AdmissionService

router = APIRouter(prefix="/admissions", tags=["Admissions"])


@router.post("", response_model=AdmissionResponse, status_code=status.HTTP_201_CREATED)
async def create_admission(
    payload: AdmissionCreate,
    actor: User = Depends(RequirePermissions(Permissions.ADMISSIONS_CREATE)),
) -> AdmissionResponse:
    return AdmissionResponse.model_validate(await AdmissionService().create(payload, actor_id=actor.id))


@router.get("", response_model=PaginatedResponse[AdmissionResponse])
async def list_admissions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: str = "created_at",
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    student_id: uuid.UUID | None = None,
    actor: User = Depends(RequirePermissions(Permissions.ADMISSIONS_VIEW)),
) -> PaginatedResponse[AdmissionResponse]:
    params = PaginationParams(page=page, page_size=page_size, sort_by=sort_by, sort_order=sort_order)
    result = await AdmissionService().list(params, student_id=student_id)
    students = await Student.find({"_id": {"$in": [item.student_id for item in result.items]}}).to_list()
    courses = await Course.find({"_id": {"$in": [item.course_id for item in result.items]}}).to_list()
    student_names = {student.id: student.full_name for student in students}
    course_names = {course.id: course.name for course in courses}
    return PaginatedResponse[AdmissionResponse].build(
        [
            AdmissionResponse.model_validate(item).model_copy(
                update={
                    "student_name": student_names.get(item.student_id),
                    "course_name": course_names.get(item.course_id),
                }
            )
            for item in result.items
        ], result.total, result.page, result.page_size
    )


@router.get("/{admission_id}", response_model=AdmissionResponse)
async def get_admission(
    admission_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.ADMISSIONS_VIEW)),
) -> AdmissionResponse:
    return AdmissionResponse.model_validate(await AdmissionService().get(admission_id))


@router.put("/{admission_id}", response_model=AdmissionResponse)
async def update_admission(
    admission_id: uuid.UUID,
    payload: AdmissionUpdate,
    actor: User = Depends(RequirePermissions(Permissions.ADMISSIONS_UPDATE)),
) -> AdmissionResponse:
    return AdmissionResponse.model_validate(
        await AdmissionService().update(admission_id, payload, actor_id=actor.id)
    )


@router.delete("/{admission_id}", response_model=MessageResponse)
async def delete_admission(
    admission_id: uuid.UUID,
    actor: User = Depends(RequirePermissions(Permissions.ADMISSIONS_DELETE)),
) -> MessageResponse:
    await AdmissionService().delete(admission_id, actor_id=actor.id)
    return MessageResponse(message="Admission deleted successfully.")
