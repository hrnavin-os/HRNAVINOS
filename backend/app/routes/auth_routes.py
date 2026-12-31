"""HTTP routes for the Authentication module."""
from fastapi import APIRouter, Depends, Request, Response, status

from app.config.settings import settings
from app.core.dependencies import (
    get_current_user,
    get_role_permission_codes,
    get_signed_in_user,
    get_user_role,
    user_from_token,
)
from app.core.media_cookie import clear_media_cookie, set_media_cookie
from app.core.security import TokenType
from app.middleware.rate_limiter import limiter
from app.models.user import User
from app.permissions.role_definitions import LEAD_RESET_ROLES, PAYMENT_DELETE_ROLES
from app.schemas.auth_schema import (
    ChangePasswordRequest,
    ChangePasswordResponse,
    CurrentUserResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    TokenResponse,
    TwoFactorCodeRequest,
    TwoFactorDisableRequest,
    TwoFactorEnabledResponse,
    TwoFactorSetupResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def _open_uploads(request: Request, response: Response, tokens: TokenResponse) -> None:
    user = await user_from_token(tokens.access_token, TokenType.ACCESS)
    set_media_cookie(request, response, user.id)


@router.post("/login", response_model=TokenResponse)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def login(request: Request, response: Response, payload: LoginRequest) -> TokenResponse:
    service = AuthService()
    tokens = await service.authenticate(
        email=payload.email,
        password=payload.password,
        portal=payload.portal,
        code=payload.code,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    await _open_uploads(request, response, tokens)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, payload: RefreshTokenRequest) -> TokenResponse:
    service = AuthService()
    tokens = await service.refresh(
        refresh_token=payload.refresh_token,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    await _open_uploads(request, response, tokens)
    return tokens


@router.post("/logout", response_model=MessageResponse)
async def logout(response: Response, payload: LogoutRequest) -> MessageResponse:
    service = AuthService()
    clear_media_cookie(response)
    await service.logout(refresh_token=payload.refresh_token)
    return MessageResponse(message="Logged out successfully.")


@router.post("/logout-all", response_model=MessageResponse)
async def logout_all(response: Response, user: User = Depends(get_signed_in_user)) -> MessageResponse:
    service = AuthService()
    clear_media_cookie(response)
    await service.logout_all_sessions(user.id)
    return MessageResponse(message="All sessions logged out successfully.")


@router.post("/change-password", response_model=ChangePasswordResponse)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def change_password(
    request: Request,
    response: Response,
    payload: ChangePasswordRequest,
    user: User = Depends(get_signed_in_user),
) -> ChangePasswordResponse:
    service = AuthService()
    tokens = await service.change_password(
        user=user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    set_media_cookie(request, response, user.id)
    return ChangePasswordResponse(**tokens.model_dump(), message="Password changed. Other devices were logged out.")


# ---------- Two-step sign-in ----------


@router.post("/two-factor/setup", response_model=TwoFactorSetupResponse)
async def start_two_factor(user: User = Depends(get_current_user)) -> TwoFactorSetupResponse:
    return await AuthService().start_two_factor(user)


@router.post("/two-factor/enable", response_model=TwoFactorEnabledResponse)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def enable_two_factor(
    request: Request, payload: TwoFactorCodeRequest, user: User = Depends(get_current_user)
) -> TwoFactorEnabledResponse:
    return await AuthService().enable_two_factor(user, payload.code)


@router.post("/two-factor/disable", response_model=MessageResponse)
@limiter.limit(settings.RATE_LIMIT_LOGIN)
async def disable_two_factor(
    request: Request, payload: TwoFactorDisableRequest, user: User = Depends(get_current_user)
) -> MessageResponse:
    await AuthService().disable_two_factor(user, password=payload.password, code=payload.code)
    return MessageResponse(message="Two-step sign-in is off.")


@router.get("/me", response_model=CurrentUserResponse, status_code=status.HTTP_200_OK)
async def me(
    request: Request, response: Response, user: User = Depends(get_signed_in_user)
) -> CurrentUserResponse:
    # Asked for on every page load, which keeps the uploads cookie alive - and
    # gives one to a session from before there was such a cookie.
    set_media_cookie(request, response, user.id)
    role = await get_user_role(user)
    permission_codes = await get_role_permission_codes(role)
    return CurrentUserResponse(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=role.name if role else None,
        permissions=sorted(permission_codes),
        scoped_section=role.scoped_section if role else None,
        can_reset_leads=bool(role and role.name in LEAD_RESET_ROLES),
        can_delete_payments=bool(role and role.name in PAYMENT_DELETE_ROLES),
        is_active=user.is_active,
        is_verified=user.is_verified,
        must_change_password=user.must_change_password,
        two_factor_enabled=user.totp_enabled,
    )
