"""Passwords nobody else knows, two-step sign-in, and uploaded files that only
open for the people allowed to see them."""
import time
import uuid

from app.config.settings import settings
from app.core import totp
from app.core.media_cookie import MEDIA_COOKIE
from app.core.security import hash_password
from app.database.backfills import ask_everyone_for_a_new_password
from app.models.enums import LeadStatus
from app.models.lead import Lead
from app.models.role import Role
from app.models.student import Student
from app.models.user import User

AUTH = "/api/v1/auth"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


async def sign_in(client, email, password, **extra):
    return await client.post(f"{AUTH}/login", json={"email": email, "password": password, **extra})


def bearer(response) -> dict:
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def make_user(role_name, email, password="Str0ngEnough", **fields) -> User:
    role = await Role.find_one({"name": role_name})
    user = User(email=email, first_name="Someone", password_hash=hash_password(password), role_id=role.id, **fields)
    await user.insert()
    return user


async def make_lead(name, phone, email, **fields) -> Lead:
    lead = Lead(name=name, phone=phone, email=email, status=fields.pop("status", LeadStatus.BATCH_CONFIRMATION), **fields)
    await lead.insert()
    return lead


async def change(client, headers, current, new):
    return await client.post(
        f"{AUTH}/change-password", headers=headers, json={"current_password": current, "new_password": new}
    )


# ---------- Choosing a password ----------


async def test_a_student_chooses_a_password_before_the_portal_opens(seeded):
    client = seeded
    await make_lead("Arun Kumar", "+91 98765 43210", "arun@mail.com")
    first = await sign_in(client, "arun@mail.com", "9876543210")
    assert first.status_code == 200, first.text
    headers = bearer(first)

    # The mobile number signs in, and opens nothing but the page asking for a
    # password.
    assert (await client.get(f"{AUTH}/me", headers=headers)).json()["must_change_password"] is True
    shut = await client.get("/api/v1/my/student", headers=headers)
    assert shut.status_code == 403
    assert shut.json()["error_code"] == "PASSWORD_CHANGE_REQUIRED"

    for weak in ("ARUNkumar99", "Hrnavinos7", "P9876543210", "Aabcdef12345"):
        refused = await change(client, headers, "9876543210", weak)
        assert refused.status_code == 400, (weak, refused.text)
    wrong = await change(client, headers, "9000000000", "Mango7Tree")
    assert wrong.status_code == 400 and "incorrect" in wrong.text

    changed = await change(client, headers, "9876543210", "Mango7Tree")
    assert changed.status_code == 200, changed.text
    # Still signed in, on the new tokens.
    me = await client.get(f"{AUTH}/me", headers=bearer(changed))
    assert me.json()["must_change_password"] is False
    assert (await client.get("/api/v1/my/student", headers=bearer(changed))).status_code == 200

    # The mobile number is finished with.
    assert (await sign_in(client, "arun@mail.com", "9876543210")).status_code == 401
    assert (await sign_in(client, "arun@mail.com", "Mango7Tree")).status_code == 200


async def test_changing_the_password_ends_the_sessions_opened_before(seeded, auth_headers):
    client = seeded
    user = await make_user("Finance", "fin@mail.com")
    old = await sign_in(client, "fin@mail.com", "Str0ngEnough")
    await user.sync()
    changed = await change(client, bearer(old), "Str0ngEnough", "Mango7Tree")
    assert changed.status_code == 200
    refreshed = await client.post(f"{AUTH}/refresh", json={"refresh_token": old.json()["refresh_token"]})
    assert refreshed.status_code == 401


async def test_staff_give_a_student_a_temporary_password(seeded, auth_headers):
    client = seeded
    lead = await make_lead("Bala", "9000000011", "bala@mail.com")
    given = await client.post(f"/api/v1/leads/{lead.id}/portal-login/temporary-password", headers=auth_headers)
    assert given.status_code == 200, given.text
    password = given.json()["password"]
    assert len(password) == 12

    # The mobile never opens it, and the temporary one only asks for a new one.
    assert (await sign_in(client, "bala@mail.com", "9000000011")).status_code == 401
    status = (await client.get(f"/api/v1/leads/{lead.id}/portal-login", headers=auth_headers)).json()
    assert (status["password_is_mobile"], status["password_is_temporary"]) == (False, True)
    first = await sign_in(client, "bala@mail.com", password)
    assert (await client.get("/api/v1/my/student", headers=bearer(first))).status_code == 403
    assert (await change(client, bearer(first), password, "Mango7Tree")).status_code == 200


async def test_only_a_super_admin_gives_staff_a_temporary_password(seeded, auth_headers):
    client = seeded
    user = await make_user("Finance", "fin@mail.com")
    await make_user("Admin Head", "head@mail.com")
    head = bearer(await sign_in(client, "head@mail.com", "Str0ngEnough"))
    url = f"/api/v1/users/{user.id}/temporary-password"
    assert (await client.post(url, headers=head)).status_code == 403
    given = await client.post(url, headers=auth_headers)
    assert given.status_code == 200, given.text
    assert (await sign_in(client, "fin@mail.com", "Str0ngEnough")).status_code == 401
    assert (await sign_in(client, "fin@mail.com", given.json()["password"])).status_code == 200


async def test_everyone_is_asked_for_a_new_password_once(seeded):
    client = seeded
    await make_user("Finance", "fin@mail.com")
    assert await ask_everyone_for_a_new_password() == 2  # and the super admin
    signed_in = await sign_in(client, "fin@mail.com", "Str0ngEnough")
    assert (await client.get("/api/v1/leads", headers=bearer(signed_in))).status_code == 403
    changed = await change(client, bearer(signed_in), "Str0ngEnough", "Mango7Tree")
    assert (await client.get("/api/v1/leads", headers=bearer(changed))).status_code == 200
    assert await ask_everyone_for_a_new_password() == 0
    assert (await client.get("/api/v1/leads", headers=bearer(changed))).status_code == 200


# ---------- Two-step sign-in ----------


def test_the_codes_are_the_standards_own():
    # RFC 6238's SHA-1 vectors, shortened to six digits.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert [totp.code_at(secret, at // 30) for at in (59, 1111111109, 2000000000)] == ["287082", "081804", "279037"]


async def test_two_step_sign_in(seeded, auth_headers):
    client = seeded
    email, password = settings.FIRST_SUPERUSER_EMAIL, settings.FIRST_SUPERUSER_PASSWORD
    secret = (await client.post(f"{AUTH}/two-factor/setup", headers=auth_headers)).json()["secret"]
    # Not asked for until a right code has been typed.
    assert (await sign_in(client, email, password)).status_code == 200
    step = int(time.time() // 30)
    bad = await client.post(f"{AUTH}/two-factor/enable", headers=auth_headers, json={"code": "abcdef"})
    assert bad.status_code == 400
    enabled = await client.post(
        f"{AUTH}/two-factor/enable", headers=auth_headers, json={"code": totp.code_at(secret, step)}
    )
    assert enabled.status_code == 200, enabled.text
    recovery = enabled.json()["recovery_codes"]

    asked = await sign_in(client, email, password)
    assert asked.status_code == 401 and asked.json()["error_code"] == "CODE_REQUIRED"
    # A wrong password never gets as far as being asked.
    assert (await sign_in(client, email, "Wrong123")).json()["error_code"] == "UNAUTHORIZED"
    # The code already used, then the next one, then a recovery code - once.
    assert (await sign_in(client, email, password, code=totp.code_at(secret, step))).status_code == 401
    assert (await sign_in(client, email, password, code=totp.code_at(secret, step + 1))).status_code == 200
    assert (await sign_in(client, email, password, code=recovery[0])).status_code == 200
    assert (await sign_in(client, email, password, code=recovery[0])).status_code == 401

    off = await client.post(
        f"{AUTH}/two-factor/disable", headers=auth_headers, json={"password": password, "code": recovery[1]}
    )
    assert off.status_code == 200, off.text
    assert (await sign_in(client, email, password)).status_code == 200


# ---------- Uploaded files ----------


async def test_uploads_open_only_for_who_may_see_them(seeded, tmp_path, monkeypatch):
    client = seeded
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    mine = await make_lead("Kavi", "9000000041", "kavi@mail.com", section="a")
    other = await make_lead("Mala", "9000000042", "mala@mail.com", section="b")

    def put(path):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(PNG)
        return f"/uploads/{path}"

    my_proof = put(f"leads/{mine.id}/installments/p.png")
    other_proof = put(f"leads/{other.id}/p.png")
    staff_file = put("staff/aadhaar.png")
    course_file = put("programs/files/notes.png")
    photo = put("students/photos/x.png")
    unknown = put("backup.png")
    everything = (my_proof, other_proof, staff_file, course_file, photo, unknown)

    async def opened(cookie):
        client.cookies.clear()
        headers = {"Cookie": f"{MEDIA_COOKIE}={cookie}"} if cookie else {}
        return [url for url in everything if (await client.get(url, headers=headers)).status_code == 200]

    async def cookie_of(email, password="Str0ngEnough"):
        client.cookies.clear()
        response = await sign_in(client, email, password)
        assert response.status_code == 200, response.text
        header = response.headers["set-cookie"]
        assert "HttpOnly" in header and "Path=/uploads" in header
        return response.cookies.get(MEDIA_COOKIE) or header.split("=", 1)[1].split(";")[0], response

    # Signed out: nothing, and not even whether the file exists.
    assert await opened(None) == []
    assert (await client.get(f"/uploads/leads/{uuid.uuid4()}/x.png")).status_code == 401

    await make_user("Finance", "fin@mail.com")
    await make_user("A-Section Admin", "a@mail.com")
    await make_user("Attendance Coordinator", "att@mail.com")
    assert await opened((await cookie_of("fin@mail.com"))[0]) == [my_proof, other_proof, course_file, photo]
    # A Section Admin: their own section's payments only.
    assert await opened((await cookie_of("a@mail.com"))[0]) == [my_proof, course_file]
    # Super Admin: everything there is.
    admin, signed_in = await cookie_of(settings.FIRST_SUPERUSER_EMAIL, settings.FIRST_SUPERUSER_PASSWORD)
    assert await opened(admin) == list(everything)
    # The API's own token isn't the cookie, and the cookie isn't the token.
    assert await opened(signed_in.json()["access_token"]) == []
    assert (await client.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {admin}"})).status_code == 401

    # A student: their own payment and the course, once they have a password.
    cookie, first = await cookie_of("kavi@mail.com", "9000000041")
    assert await opened(cookie) == []
    changed = await change(client, bearer(first), "9000000041", "Mango7Tree")
    assert changed.status_code == 200
    student = await Student.find_one({"lead_id": mine.id})
    assert student is not None
    assert await opened((await cookie_of("kavi@mail.com", "Mango7Tree"))[0]) == [my_proof, course_file]

    # A path that leaves its folder doesn't borrow that folder's access.
    sly = await client.get(
        f"/uploads/programs/%2e%2e/leads/{other.id}/p.png", headers={"Cookie": f"{MEDIA_COOKIE}={cookie}"}
    )
    assert sly.status_code in (401, 403, 404)

    # Videos seek by byte range.
    part = await client.get(course_file, headers={"Cookie": f"{MEDIA_COOKIE}={admin}", "Range": "bytes=0-3"})
    assert part.status_code == 206 and part.content == PNG[:4]


async def test_security_headers(client):
    response = await client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
    assert "frame-ancestors 'self'" in response.headers["content-security-policy"]
    assert "camera=()" in response.headers["permissions-policy"]
