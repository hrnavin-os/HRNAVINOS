"""Student Portal logins: a student at Batch Confirmation signs in with their
email as the user ID and their mobile number as the password."""
from app.core.security import hash_password
from app.models.enums import LeadStatus
from app.models.lead import Lead
from app.models.role import Role
from app.models.student import Student
from app.models.user import User
from app.tests.staff_helpers import password_is_their_own

LOGIN = "/api/v1/auth/login"


async def make_lead(name, phone, email, *, status=LeadStatus.BATCH_CONFIRMATION, **fields) -> Lead:
    lead = Lead(name=name, phone=phone, email=email, status=status, **fields)
    await lead.insert()
    return lead


async def sign_in(client, email, password):
    return await client.post(LOGIN, json={"email": email, "password": password})


async def test_a_student_at_batch_confirmation_signs_in_with_email_and_mobile(seeded):
    client = seeded
    lead = await make_lead("Arun Kumar", "+91 98765 43210", "Arun@Mail.com")

    # Nobody has opened the Student Portal: the first sign-in makes the login.
    assert (await sign_in(client, "arun@mail.com", "1234567890")).status_code == 401
    response = await sign_in(client, "arun@mail.com", "9876543210")
    assert response.status_code == 200, response.text

    user = await User.find_one({"email": "arun@mail.com"})
    role = await Role.get(user.role_id)
    assert role.name == "Student"
    assert (user.first_name, user.last_name) == ("Arun", "Kumar")
    student = await Student.find_one({"lead_id": lead.id})
    assert student.user_id == user.id

    # And the portal opens on that student, once they have a password.
    await password_is_their_own("arun@mail.com")
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = await client.get("/api/v1/my/student", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["email"] == "arun@mail.com"

    # Signing in again uses the same login.
    assert (await sign_in(client, "ARUN@mail.com", "9876543210")).status_code == 200
    assert await User.find({"email": "arun@mail.com"}).count() == 1


async def test_only_students_at_batch_confirmation_get_a_login(seeded):
    client = seeded
    for status in (LeadStatus.NEW_LEAD, LeadStatus.TOKEN_AMOUNT, LeadStatus.FINANCIAL_APPROVAL, LeadStatus.LOST):
        email = f"{status.value}@mail.com"
        await make_lead(status.value, "9000000001", email, status=status)
        assert (await sign_in(client, email, "9000000001")).status_code == 401
    # Not reviewed yet, or deleted.
    await make_lead("Unreviewed", "9000000002", "unreviewed@mail.com", reviewed=False)
    await make_lead("Deleted", "9000000003", "deleted@mail.com", is_deleted=True)
    assert (await sign_in(client, "unreviewed@mail.com", "9000000002")).status_code == 401
    assert (await sign_in(client, "deleted@mail.com", "9000000003")).status_code == 401
    assert await User.find({"email": {"$regex": "@mail.com$"}}).count() == 0


async def test_opening_the_portal_makes_the_logins(seeded, auth_headers):
    client = seeded
    await make_lead("Bala", "9000000011", "bala@mail.com")
    # No email: nothing to sign in with, so no login.
    await make_lead("Chitra", "9000000012", None)

    assert (await client.get("/api/v1/student-portal/batches", headers=auth_headers)).status_code == 200

    assert await User.find_one({"email": "bala@mail.com"}) is not None
    assert await Student.find({"user_id": {"$ne": None}}).count() == 1
    assert (await sign_in(client, "bala@mail.com", "9000000011")).status_code == 200


async def test_a_staff_login_on_the_same_email_is_left_alone(seeded):
    client = seeded
    hr = await Role.find_one({"name": "HR Coordinator"})
    await User(
        email="staff@mail.com", first_name="S", password_hash=hash_password("Passw0rd!23"), role_id=hr.id
    ).insert()
    lead = await make_lead("Staff Person", "9000000021", "staff@mail.com")

    assert (await sign_in(client, "staff@mail.com", "9000000021")).status_code == 401
    assert (await sign_in(client, "staff@mail.com", "Passw0rd!23")).status_code == 200
    student = await Student.find_one({"lead_id": lead.id})
    assert student is None or student.user_id is None


async def test_a_student_marked_lost_cannot_sign_in(seeded, auth_headers):
    client = seeded
    lead = await make_lead("Devi", "9000000031", "devi@mail.com")
    signed_in = await sign_in(client, "devi@mail.com", "9000000031")
    assert signed_in.status_code == 200, signed_in.text
    tokens = signed_in.json()
    await password_is_their_own("devi@mail.com")

    lead.status = LeadStatus.LOST
    await lead.save()

    refused = await sign_in(client, "devi@mail.com", "9000000031")
    assert refused.status_code == 401
    assert "closed" in refused.text.lower()
    # The open session ends too: the portal and a token refresh both refuse.
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert (await client.get("/api/v1/my/student", headers=headers)).status_code == 401
    refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 401

    # Staff never get blocked by this, whatever their leads say.
    assert (await client.get("/api/v1/leads", headers=auth_headers)).status_code == 200


async def test_the_login_follows_the_leads_email_and_mobile(seeded):
    client = seeded
    # Enrolled under a mistyped email and an old number, with a stray space.
    lead = await make_lead("Praveen Raja", "97902 45670", "praveenraja2221@gmail.con ")
    assert (await sign_in(client, "praveenraja2221@gmail.con", "9790245670")).status_code == 200

    # Staff correct both on the lead: the student signs in with what the lead says now.
    lead.email = "Praveenraja2221@gmail.com"
    lead.phone = "+91 97902 45676"
    await lead.save()
    response = await sign_in(client, "Praveenraja2221@gmail.com", "9790245676")
    assert response.status_code == 200, response.text
    assert (await sign_in(client, "praveenraja2221@gmail.com", "9790245670")).status_code == 401
    assert await User.find({"email": {"$regex": "^praveenraja"}}).count() == 1


async def test_a_password_the_student_chose_replaces_the_mobile(seeded):
    client = seeded
    lead = await make_lead("Kavi", "9000000041", "kavi@mail.com")
    assert (await sign_in(client, "kavi@mail.com", "9000000041")).status_code == 200
    user = await User.find_one({"email": "kavi@mail.com"})
    user.password_hash = hash_password("MyOwnPass!1")
    user.mobile_password_off = True
    await user.save()

    lead.phone = "9000000042"
    await lead.save()
    # Their own password is kept, and no mobile number opens it - not the old
    # one, nor the one on the lead now.
    assert (await sign_in(client, "kavi@mail.com", "MyOwnPass!1")).status_code == 200
    assert (await sign_in(client, "kavi@mail.com", "9000000042")).status_code == 401
    assert (await sign_in(client, "kavi@mail.com", "9000000041")).status_code == 401


async def test_staff_see_the_students_portal_login_or_why_there_is_none(seeded, auth_headers):
    client = seeded
    ok = await make_lead("Hari", "9000000051", "hari@mail.com")
    blocked = await make_lead("Indu", "9000000052", "staffmail@mail.com")
    hr = await Role.find_one({"name": "HR Coordinator"})
    await User(email="staffmail@mail.com", first_name="S", password_hash=hash_password("x"), role_id=hr.id).insert()
    no_email = await make_lead("Jaya", "9000000053", None)
    assert (await client.get("/api/v1/student-portal/batches", headers=auth_headers)).status_code == 200

    async def login_of(lead):
        student = await Student.find_one({"lead_id": lead.id})
        response = await client.get(f"/api/v1/student-portal/students/{student.id}", headers=auth_headers)
        assert response.status_code == 200, response.text
        return response.json()["portal_login"]

    assert await login_of(ok) == {
        "state": "active", "email": "hari@mail.com", "password_is_mobile": True, "password_is_temporary": False,
        "note": None,
    }
    blocked_login = await login_of(blocked)
    assert blocked_login["state"] == "none"
    assert "HR Coordinator" in blocked_login["note"]
    assert "no email" in (await login_of(no_email))["note"]


async def test_a_student_account_made_on_the_users_page_opens_with_the_mobile(seeded):
    client = seeded
    # Made by hand on the Users page before, with a password nobody told the student.
    student_role = await Role.find_one({"name": "Student"})
    await User(
        email="praveenraja2221@gmail.com", first_name="Praveen",
        password_hash=hash_password("SomethingElse!9"), role_id=student_role.id,
    ).insert()
    await make_lead("Praveen Raja", "9790245676", "Praveenraja2221@gmail.com")

    for typed in ("9790245676", "09790245676", "+91 97902 45676"):
        response = await sign_in(client, "praveenraja2221@gmail.com", typed)
        assert response.status_code == 200, (typed, response.text)
    # The password it was made with still works, and nothing else does.
    assert (await sign_in(client, "praveenraja2221@gmail.com", "SomethingElse!9")).status_code == 200
    assert (await sign_in(client, "praveenraja2221@gmail.com", "9790245677")).status_code == 401
    assert (await sign_in(client, "praveenraja2221@gmail.com", "45676")).status_code == 401

    await password_is_their_own("praveenraja2221@gmail.com")
    # And the portal opens on the student: the account was linked to them.
    signed_in = await sign_in(client, "praveenraja2221@gmail.com", "SomethingElse!9")
    headers = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
    assert (await client.get("/api/v1/my/student", headers=headers)).status_code == 200


async def test_a_mobile_number_never_opens_a_staff_account(seeded):
    client = seeded
    hr = await Role.find_one({"name": "HR Coordinator"})
    await User(email="hr.person@mail.com", first_name="H", password_hash=hash_password("Passw0rd!23"), role_id=hr.id).insert()
    await make_lead("HR Person", "9000000061", "hr.person@mail.com")
    assert (await sign_in(client, "hr.person@mail.com", "9000000061")).status_code == 401
    assert (await sign_in(client, "hr.person@mail.com", "Passw0rd!23")).status_code == 200


# ---------- Onboarded leads, and the Student login page ----------

STUDENT_LOGIN = {"portal": "student"}


async def test_an_onboarded_student_signs_in_before_batch_confirmation(seeded, auth_headers):
    client = seeded
    lead = await make_lead(
        "Buvana N", "+91 63855 26308", "Buvana@Mail.com", status=LeadStatus.TOKEN_AMOUNT,
        payment_call_remarks="onboarded",
    )

    # The Student login page, with the mobile number as the password.
    response = await client.post(
        LOGIN, json={"email": "buvana@mail.com", "password": "6385526308", **STUDENT_LOGIN}
    )
    assert response.status_code == 200, response.text
    user = await User.find_one({"email": "buvana@mail.com"})
    student = await Student.find_one({"user_id": user.id})
    await password_is_their_own("buvana@mail.com")
    # Made as a course bought from the portal is: no batch, the lead as its order.
    assert (student.lead_id, student.purchase_lead_id, student.batch_id) == (None, lead.id, None)

    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = await client.get("/api/v1/my/student", headers=headers)
    assert me.status_code == 200, me.text

    # Staff see it as active on the lead's Credentials tab.
    tab = await client.get(f"/api/v1/leads/{lead.id}/portal-login", headers=auth_headers)
    assert tab.status_code == 200, tab.text
    assert tab.json()["state"] == "active"
    assert tab.json()["password_is_mobile"] is True

    # At Batch Confirmation the enrolment sync takes up the same student and login.
    lead.status = LeadStatus.BATCH_CONFIRMATION
    await lead.save()
    assert (await client.get("/api/v1/student-portal/batches", headers=auth_headers)).status_code == 200
    enrolled = await Student.get(student.id)
    assert enrolled.lead_id == lead.id and enrolled.user_id == user.id
    assert await Student.find({"email": "buvana@mail.com"}).count() == 1
    assert await User.find({"email": "buvana@mail.com"}).count() == 1
    assert (await sign_in(client, "buvana@mail.com", "6385526308")).status_code == 200


async def test_the_credentials_tab_makes_the_login_for_an_onboarded_lead(seeded, auth_headers):
    client = seeded
    lead = await make_lead(
        "Shabir", "9633212380", "shabir@mail.com", status=LeadStatus.FINANCIAL_APPROVAL,
        payment_call_remarks="onboarded",
    )
    tab = await client.get(f"/api/v1/leads/{lead.id}/portal-login", headers=auth_headers)
    assert tab.status_code == 200, tab.text
    assert tab.json() == {"state": "active", "email": "shabir@mail.com", "password_is_mobile": True, "password_is_temporary": False,
        "note": None}


async def test_onboarded_logins_need_a_live_lead_with_the_remark(seeded, auth_headers):
    client = seeded
    # Not Onboarded, or Onboarded but marked Lost: no login.
    plain = await make_lead("Plain", "9000000061", "plain@mail.com", status=LeadStatus.TOKEN_AMOUNT)
    await make_lead(
        "Quit", "9000000062", "quit@mail.com", status=LeadStatus.LOST, payment_call_remarks="onboarded"
    )
    assert (await sign_in(client, "plain@mail.com", "9000000061")).status_code == 401
    assert (await sign_in(client, "quit@mail.com", "9000000062")).status_code == 401
    assert await User.find_one({"email": {"$in": ["plain@mail.com", "quit@mail.com"]}}) is None

    tab = await client.get(f"/api/v1/leads/{plain.id}/portal-login", headers=auth_headers)
    assert tab.json()["state"] == "none"
    assert "Onboarded" in tab.json()["note"]


async def test_the_student_login_page_refuses_staff(seeded):
    from app.config.settings import settings

    client = seeded
    staff = {"email": settings.FIRST_SUPERUSER_EMAIL, "password": settings.FIRST_SUPERUSER_PASSWORD}
    response = await client.post(LOGIN, json={**staff, **STUDENT_LOGIN})
    assert response.status_code == 401
    assert "for students" in response.text
    # The staff page still takes it.
    assert (await client.post(LOGIN, json=staff)).status_code == 200
