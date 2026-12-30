"""Program document — the single source of truth for the programs a student
can pick in the public Foundation Form's "Program you are planning to join?"
dropdown.

These used to be the four hardcoded members of the `ProgramInterest` enum,
mirrored into the FoundationFormConfig singleton. They now live here so an
admin can add, rename, and retire programs at runtime with no code change.

`value` is the stable identifier written to Lead.program_interest, so it is
generated once from the name at creation and never changes afterwards — the
same rule FormCollectionSectionCfg.code follows, and for the same reason:
existing leads reference it.

`category` points at a FoundationFormConfig pricing category code. Programs
are not just names — the chosen category is what decides the payment plans
and installment amounts offered on page 2 of the form, so every program must
name one.
"""
import re
import uuid
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator
from pymongo import IndexModel

from app.database.base import BaseDocument

# Where the course editor's uploads land (StorageService subdirs under
# /uploads). A video, thumbnail or attachment that names a file must name one
# of these: a course page is not a way to point students at any path on the
# server.
COURSE_UPLOAD_PREFIX = "/uploads/programs/"

# The hosts a lesson video may be embedded from instead of uploaded.
_EMBED_HOSTS = re.compile(r"^(www\.|m\.)?(youtube\.com|youtu\.be|vimeo\.com|player\.vimeo\.com)$")


def _blank(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _check_upload(value: str | None) -> str | None:
    value = _blank(value)
    if value is not None and (not value.startswith(COURSE_UPLOAD_PREFIX) or ".." in value):
        raise ValueError("must be a file uploaded from the course editor")
    return value


def _check_video(value: str | None) -> str | None:
    """An uploaded video, or a YouTube or Vimeo link."""
    value = _blank(value)
    if value is None or value.startswith(COURSE_UPLOAD_PREFIX):
        return _check_upload(value)
    parsed = urlparse(value)
    if parsed.scheme != "https" or not _EMBED_HOSTS.match(parsed.hostname or ""):
        raise ValueError("must be an uploaded video or a https YouTube / Vimeo link")
    return value


# A file from the course editor, and a lesson or introduction video.
UploadedFile = Annotated[str | None, Field(max_length=1000), AfterValidator(_check_upload)]
VideoLink = Annotated[str | None, Field(max_length=1000), AfterValidator(_check_video)]


class CourseResource(BaseModel):
    """Something a lesson hands out besides its video: a file uploaded with
    it (notes, slides, a template) or a link to somewhere else."""

    kind: Literal["file", "link"]
    title: str = Field(min_length=1, max_length=200)
    url: str = Field(max_length=1000)

    @model_validator(mode="after")
    def _url_fits_kind(self) -> "CourseResource":
        if self.kind == "file":
            _check_upload(self.url)
        else:
            parsed = urlparse(self.url.strip())
            # http(s) only: a javascript: or data: link would run on the
            # student's page when clicked.
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError("A link must be a full http:// or https:// address.")
            self.url = self.url.strip()
        return self


class CourseLesson(BaseModel):
    # Kept across saves: a student's completed lessons are stored by this id.
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    video_url: VideoLink = None
    duration_seconds: int | None = Field(default=None, ge=0, le=24 * 3600)
    resources: list[CourseResource] = Field(default_factory=list, max_length=20)
    # A draft lesson is kept in the editor and hidden from students.
    is_published: bool = True


class CourseModule(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    title: str = Field(min_length=1, max_length=200)
    lessons: list[CourseLesson] = Field(default_factory=list, max_length=200)


CourseLevel = Literal["beginner", "intermediate", "advanced", "all_levels"]


class ProgramCourse(BaseModel):
    """What a student who bought the program studies: the course page's
    introduction and its curriculum of modules and recorded lessons. Shown on
    the student portal's course page beside the batch's live classes."""

    subtitle: str | None = Field(default=None, max_length=255)
    thumbnail_url: UploadedFile = None
    intro_video_url: VideoLink = None
    level: CourseLevel | None = None
    language: str | None = Field(default=None, max_length=60)
    learning_outcomes: list[str] = Field(default_factory=list, max_length=30)
    requirements: list[str] = Field(default_factory=list, max_length=30)
    modules: list[CourseModule] = Field(default_factory=list, max_length=100)

    @field_validator("subtitle", "language")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return _blank(value)

    @field_validator("learning_outcomes", "requirements")
    @classmethod
    def _points(cls, values: list[str]) -> list[str]:
        points = [value.strip() for value in values if value and value.strip()]
        if any(len(point) > 300 for point in points):
            raise ValueError("each point must be at most 300 characters")
        return points

    @model_validator(mode="after")
    def _ids_unique(self) -> "ProgramCourse":
        lesson_ids = [lesson.id for module in self.modules for lesson in module.lessons]
        module_ids = [module.id for module in self.modules]
        if len(set(lesson_ids)) != len(lesson_ids) or len(set(module_ids)) != len(module_ids):
            raise ValueError("Two modules or lessons share an id.")
        return self

    def lessons(self) -> list[CourseLesson]:
        return [lesson for module in self.modules for lesson in module.lessons]


class Program(BaseDocument):
    name: str = Field(max_length=255)
    value: str = Field(max_length=50)
    category: str = Field(max_length=50)
    description: str | None = Field(default=None, max_length=500)
    # Only active programs are offered in the public form. Deactivating is the
    # safe way to retire a program that leads already reference, since deleting
    # one is blocked while any lead points at it.
    is_active: bool = True
    order: int = 0
    # The course page and curriculum. Edited on its own endpoint
    # (PUT /programs/{id}/course) and left out of the program list.
    course: ProgramCourse = Field(default_factory=ProgramCourse)

    class Settings:
        name = "programs"
        indexes = [
            IndexModel([("value", 1)], unique=True),
            IndexModel([("order", 1), ("name", 1)]),
        ]

    def __repr__(self) -> str:
        return f"<Program {self.value}>"
