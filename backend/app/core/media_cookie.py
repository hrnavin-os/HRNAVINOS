"""The cookie that opens /uploads.

The API itself is called with an Authorization header, which an <img>, a
<video> or a plain link can't send. So signing in also sets this cookie: sent
only to /uploads, unreadable by scripts, and good for nothing else.
"""
import uuid

from fastapi import Request, Response

from app.config.settings import settings
from app.core.security import create_media_token

MEDIA_COOKIE = "media_access"
MEDIA_PATH = "/uploads"


def set_media_cookie(request: Request, response: Response, user_id: uuid.UUID | str) -> None:
    response.set_cookie(
        MEDIA_COOKIE,
        create_media_token(str(user_id)),
        max_age=settings.MEDIA_COOKIE_EXPIRE_HOURS * 3600,
        path=MEDIA_PATH,
        httponly=True,
        # https everywhere but a developer's own machine.
        secure=request.url.scheme == "https",
        samesite="lax",
    )


def clear_media_cookie(response: Response) -> None:
    response.delete_cookie(MEDIA_COOKIE, path=MEDIA_PATH)
