"""Local-disk file storage for user uploads (e.g. payment proof images, and
the videos and handouts of a program's course).

Only the "local" STORAGE_BACKEND is implemented — S3 settings exist in
config but wiring that up is out of scope until it's actually needed.
"""
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.config.settings import settings
from app.exceptions.base import BadRequestError

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
# Staff ID copies and certificates: usually a phone photo or a scanned PDF.
ALLOWED_DOCUMENT_TYPES = ALLOWED_IMAGE_TYPES | {"application/pdf"}
# The extension a document is saved under comes from its type, not from the
# name it was uploaded with: these are served back from /uploads, and a file
# called ".html" would be served as a page on the API's own origin.
DOCUMENT_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "application/pdf": ".pdf",
}

# Course lesson videos: the formats every browser's <video> plays.
VIDEO_EXTENSIONS = {"video/mp4": ".mp4", "video/webm": ".webm"}

# A lesson's handouts: notes, slides and templates as well as PDFs and images.
# Served back as downloads; the extension again comes from the type.
COURSE_FILE_EXTENSIONS = {
    **DOCUMENT_EXTENSIONS,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/msword": ".doc",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.ms-excel": ".xls",
    "text/plain": ".txt",
}

_CHUNK = 1024 * 1024


class StorageService:
    def __init__(self) -> None:
        self.upload_dir = Path(settings.UPLOAD_DIR)

    async def save_image(self, file: UploadFile, *, subdir: str) -> str:
        return await self._save(
            file,
            subdir=subdir,
            allowed_types=ALLOWED_IMAGE_TYPES,
            max_mb=settings.MAX_UPLOAD_SIZE_MB,
            default_extension=".jpg",
            label="Image",
            allowed_label="JPEG, PNG, WEBP, or GIF images",
            extensions=DOCUMENT_EXTENSIONS,
        )

    async def save_document(self, file: UploadFile, *, subdir: str) -> str:
        return await self._save(
            file,
            subdir=subdir,
            allowed_types=ALLOWED_DOCUMENT_TYPES,
            max_mb=settings.MAX_UPLOAD_SIZE_MB,
            default_extension=".pdf",
            label="Document",
            allowed_label="PDF files or JPEG, PNG, WEBP, or GIF images",
            extensions=DOCUMENT_EXTENSIONS,
        )

    async def save_course_file(self, file: UploadFile, *, subdir: str) -> str:
        return await self._save(
            file,
            subdir=subdir,
            allowed_types=set(COURSE_FILE_EXTENSIONS),
            max_mb=settings.MAX_UPLOAD_SIZE_MB,
            default_extension=".pdf",
            label="File",
            allowed_label="PDF, Word, PowerPoint, Excel, text files or images",
            extensions=COURSE_FILE_EXTENSIONS,
        )

    async def save_video(self, file: UploadFile, *, subdir: str) -> str:
        """A course video. Copied to disk a megabyte at a time rather than
        read whole like the other uploads, which at hundreds of megabytes
        would hold the entire file in the worker's memory."""
        if file.content_type not in VIDEO_EXTENSIONS:
            raise BadRequestError("Only MP4 or WEBM videos are allowed.")
        max_bytes = settings.MAX_VIDEO_UPLOAD_SIZE_MB * 1024 * 1024
        target_dir = self.upload_dir / subdir
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4()}{VIDEO_EXTENSIONS[file.content_type]}"
        target = target_dir / filename
        written = 0
        try:
            with target.open("wb") as out:
                while chunk := await file.read(_CHUNK):
                    written += len(chunk)
                    if written > max_bytes:
                        raise BadRequestError(
                            f"Video exceeds the {settings.MAX_VIDEO_UPLOAD_SIZE_MB}MB upload limit."
                        )
                    out.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        if written == 0:
            target.unlink(missing_ok=True)
            raise BadRequestError("The video file is empty.")
        return f"/uploads/{subdir}/{filename}"

    async def _save(
        self,
        file: UploadFile,
        *,
        subdir: str,
        allowed_types: set[str],
        max_mb: int,
        default_extension: str,
        label: str,
        allowed_label: str,
        extensions: dict[str, str] | None = None,
    ) -> str:
        if file.content_type not in allowed_types:
            raise BadRequestError(f"Only {allowed_label} are allowed.")

        contents = await file.read()
        if len(contents) > max_mb * 1024 * 1024:
            raise BadRequestError(f"{label} exceeds the {max_mb}MB upload limit.")

        if extensions:
            extension = extensions[file.content_type]
        else:
            extension = Path(file.filename or "").suffix or default_extension
        filename = f"{uuid.uuid4()}{extension}"
        target_dir = self.upload_dir / subdir
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / filename).write_bytes(contents)

        return f"/uploads/{subdir}/{filename}"
