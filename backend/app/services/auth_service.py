"""Business logic for authentication: login, token refresh, logout, password changes."""
import uuid
from datetime import datetime, timezone

from app.core import totp
from app.core.passwords import password_problem, temporary_password
from app.core.security import (
    JWTError,
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.exceptions.base import BadRequestError, CodeRequiredError, UnauthorizedError
from app.models.login_history import LoginHistory
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.login_history_repository import LoginHistoryRepository
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.role_repository import RoleRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import (
    TemporaryPasswordResponse,
    TokenResponse,
    TwoFactorEnabledResponse,
    TwoFactorSetupResponse,
)
from app.services.audit_service import AuditService


class AuthService:
    def __init__(self) -> None:
        self.users = UserRepository()
        self.roles = RoleRepository()
        self.refresh_tokens = RefreshTokenRepository()
        self.login_history = LoginHistoryRepository()
        self.audit = AuditService()

    async def authenticate(
        self,
        *,
        email: str,
        password: str,
        ip_address: str | None,
        user_agent: str | None,
        portal: str | None = None,
        code: str | None = None,
    ) -> TokenResponse:
        opened_by_mobile = False
        user = await self.users.get_by_email(email)
        password_ok = bool(user and user.password_hash and verify_password(password, user.password_hash))
        if not password_ok:
            from app.services.student_login_service import StudentLoginService, is_student_account

            if user is None or await is_student_account(user):
                # A student at Batch Confirmation signing in before anybody
                # opened the Student Portal, or after staff corrected their
                # email or mobile number on the lead: their login is made or
                # brought up to date now.
                await StudentLoginService.provision_for(email)
                user = await self.users.get_by_email(email)
            # A student's mobile number on their Batch Confirmation lead opens
            # their own Student login, however the account was made - until
            # they have a password of their own.
            password_ok = bool(user and user.password_hash and verify_password(password, user.password_hash))
            if not password_ok and user is not None:
                opened_by_mobile = await StudentLoginService.mobile_opens(user, email, password)
                password_ok = opened_by_mobile

        # A member of staff recorded without a login has no password to check.
        if not user or not password_ok:
            await self.login_history.create(
                LoginHistory(
                    user_id=user.id if user else None,
                    email_attempted=email,
                    success=False,
                    failure_reason="Invalid credentials",
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
            )
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active:
            await self.login_history.create(
                LoginHistory(
                    user_id=user.id,
                    email_attempted=email,
                    success=False,
                    failure_reason="Account deactivated",
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
            )
            raise UnauthorizedError("This account has been deactivated.")

        from app.services.student_login_service import (
            LOST_MESSAGE,
            STAFF_ON_STUDENT_PAGE,
            is_login_closed,
            is_student_account,
        )

        # The Student login page signs in students only.
        if portal == "student" and not await is_student_account(user):
            await self.login_history.create(
                LoginHistory(
                    user_id=user.id,
                    email_attempted=email,
                    success=False,
                    failure_reason="Staff login on the Student page",
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
            )
            raise UnauthorizedError(STAFF_ON_STUDENT_PAGE)

        if await is_login_closed(user):
            await self.login_history.create(
                LoginHistory(
                    user_id=user.id,
                    email_attempted=email,
                    success=False,
                    failure_reason="Student marked Lost",
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
            )
            raise UnauthorizedError(LOST_MESSAGE)

        if user.totp_enabled:
            if not code:
                # Not a failed sign-in: the page now asks for the code.
                raise CodeRequiredError()
            if not self._use_code(user, code):
                await self.login_history.create(
                    LoginHistory(
                        user_id=user.id,
                        email_attempted=email,
                        success=False,
                        failure_reason="Wrong two-step code",
                        ip_address=ip_address,
                        user_agent=user_agent,
                    )
                )
                raise UnauthorizedError("That code is wrong or has already been used. Try the newest one.")

        # A mobile number is known to everybody who has the student's contact,
        # so it signs them in only as far as choosing a password.
        if not user.must_change_password and not user.mobile_password_off:
            from app.services.student_login_service import is_mobile_password

            user.must_change_password = opened_by_mobile or await is_mobile_password(user, password)

        tokens = await self._issue_tokens(user, ip_address=ip_address, user_agent=user_agent)

        user.last_login_at = datetime.now(timezone.utc)
        await user.save()

        await self.login_history.create(
            LoginHistory(
                user_id=user.id, email_attempted=email, success=True, ip_address=ip_address, user_agent=user_agent
            )
        )
        await self.audit.record(
            user_id=user.id,
            action="LOGIN",
            entity_type="User",
            entity_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        return tokens

    async def refresh(self, *, refresh_token: str, ip_address: str | None, user_agent: str | None) -> TokenResponse:
        try:
            payload = decode_token(refresh_token)
        except JWTError as exc:
            raise UnauthorizedError("Invalid or expired refresh token.") from exc

        if payload.get("type") != TokenType.REFRESH.value:
            raise UnauthorizedError("Invalid token type; refresh token required.")

        jti = payload.get("jti")
        stored = await self.refresh_tokens.get_by_jti(jti) if jti else None
        if not stored or stored.revoked:
            raise UnauthorizedError("Refresh token has been revoked or is unknown.")
        if stored.expires_at < datetime.now(timezone.utc):
            raise UnauthorizedError("Refresh token has expired.")

        user = await self.users.get_by_id(stored.user_id)
        if not user or not user.is_active:
            raise UnauthorizedError("User no longer active.")

        from app.services.student_login_service import LOST_MESSAGE, is_login_closed

        if await is_login_closed(user):
            await self.refresh_tokens.revoke(stored)
            raise UnauthorizedError(LOST_MESSAGE)

        # Rotate: revoke the old refresh token and issue a brand new pair.
        await self.refresh_tokens.revoke(stored)
        return await self._issue_tokens(user, ip_address=ip_address, user_agent=user_agent)

    async def logout(self, *, refresh_token: str) -> None:
        try:
            payload = decode_token(refresh_token)
        except JWTError:
            return
        jti = payload.get("jti")
        if not jti:
            return
        stored = await self.refresh_tokens.get_by_jti(jti)
        if stored and not stored.revoked:
            await self.refresh_tokens.revoke(stored)

    async def logout_all_sessions(self, user_id: uuid.UUID) -> None:
        await self.refresh_tokens.revoke_all_for_user(user_id)

    async def _password_opens(self, user: User, password: str) -> bool:
        """Whether this is what the user signs in with today - for a student,
        that can be the mobile number on their lead."""
        if user.password_hash and verify_password(password, user.password_hash):
            return True
        from app.services.student_login_service import StudentLoginService

        return await StudentLoginService.mobile_opens(user, user.email or "", password)

    async def change_password(
        self,
        *,
        user: User,
        current_password: str,
        new_password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        # 400, not 401: the session is fine, and a 401 would have the browser
        # refresh its token and send the wrong password again.
        if not await self._password_opens(user, current_password):
            raise BadRequestError("Current password is incorrect.")
        if await self._password_opens(user, new_password):
            raise BadRequestError("Choose a password different from the current one.")
        problem = password_problem(new_password, user)
        if problem:
            raise BadRequestError(problem)
        await self._set_password(user, new_password, must_change=False)
        await self.refresh_tokens.revoke_all_for_user(user.id)
        await self.audit.record(
            user_id=user.id, action="PASSWORD_CHANGE", entity_type="User", entity_id=str(user.id)
        )
        return await self._issue_tokens(user, ip_address=ip_address, user_agent=user_agent)

    async def _set_password(self, user: User, password: str, *, must_change: bool) -> None:
        """Stores it and ends every session the old one opened."""
        user.password_hash = hash_password(password)
        user.must_change_password = must_change
        user.password_changed_at = datetime.now(timezone.utc)
        user.mobile_password_off = True
        user.touch()
        await user.save()

    async def give_temporary_password(self, user: User, *, actor_id: uuid.UUID) -> TemporaryPasswordResponse:
        """A random password for somebody who can't sign in, or whose password
        others know. It is shown to the member of staff once, opens one
        sign-in, and has to be replaced there."""
        if not user.can_sign_in:
            raise BadRequestError("This person has no login yet.")
        password = temporary_password()
        # Somebody locked out by a lost phone comes here too.
        user.totp_enabled = False
        user.totp_secret = None
        user.recovery_code_hashes = []
        await self._set_password(user, password, must_change=True)
        await self.refresh_tokens.revoke_all_for_user(user.id)
        await self.audit.record(
            user_id=actor_id, action="TEMPORARY_PASSWORD", entity_type="User", entity_id=str(user.id)
        )
        return TemporaryPasswordResponse(email=user.email, password=password)

    # ---------- Two-step sign-in ----------

    @staticmethod
    def _use_code(user: User, code: str) -> bool:
        """Checks an authenticator or recovery code and marks it used. The
        caller saves the user."""
        step = totp.matching_step(user.totp_secret, code, after=user.totp_last_step) if user.totp_secret else None
        if step is not None:
            user.totp_last_step = step
            return True
        hashed = totp.recovery_hash(code)
        if hashed in user.recovery_code_hashes:
            user.recovery_code_hashes = [item for item in user.recovery_code_hashes if item != hashed]
            return True
        return False

    async def start_two_factor(self, user: User) -> TwoFactorSetupResponse:
        from app.config.settings import settings

        if user.totp_enabled:
            raise BadRequestError("Two-step sign-in is already on.")
        user.totp_secret = totp.new_secret()
        user.totp_last_step = None
        await user.save()
        return TwoFactorSetupResponse(
            secret=user.totp_secret,
            uri=totp.provisioning_uri(user.totp_secret, account=user.email or "", issuer=settings.APP_NAME),
        )

    async def enable_two_factor(self, user: User, code: str) -> TwoFactorEnabledResponse:
        """On only once the app has produced a right code, so a QR code that
        was never scanned can't lock anybody out."""
        if user.totp_enabled:
            raise BadRequestError("Two-step sign-in is already on.")
        step = totp.matching_step(user.totp_secret, code) if user.totp_secret else None
        if step is None:
            raise BadRequestError("That code is wrong. Enter the newest one from your authenticator app.")
        codes = totp.new_recovery_codes()
        user.totp_enabled = True
        user.totp_last_step = step
        user.recovery_code_hashes = [totp.recovery_hash(item) for item in codes]
        await user.save()
        await self.audit.record(user_id=user.id, action="TWO_FACTOR_ON", entity_type="User", entity_id=str(user.id))
        return TwoFactorEnabledResponse(recovery_codes=codes)

    async def disable_two_factor(self, user: User, *, password: str, code: str) -> None:
        if not user.totp_enabled:
            raise BadRequestError("Two-step sign-in is not on.")
        if not await self._password_opens(user, password) or not self._use_code(user, code):
            raise BadRequestError("The password or the code is wrong.")
        user.totp_enabled = False
        user.totp_secret = None
        user.totp_last_step = None
        user.recovery_code_hashes = []
        await user.save()
        await self.audit.record(user_id=user.id, action="TWO_FACTOR_OFF", entity_type="User", entity_id=str(user.id))

    async def _issue_tokens(self, user: User, *, ip_address: str | None, user_agent: str | None) -> TokenResponse:
        from app.config.settings import settings

        role = await self.roles.get_by_id(user.role_id) if user.role_id else None

        access_token, _, _ = create_access_token(
            subject=str(user.id),
            extra_claims={"role": role.name if role else None},
        )
        refresh_token, refresh_jti, refresh_expires = create_refresh_token(subject=str(user.id))

        await self.refresh_tokens.create(
            RefreshToken(
                user_id=user.id,
                jti=refresh_jti,
                expires_at=refresh_expires,
                device_info=user_agent,
                ip_address=ip_address,
            )
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
