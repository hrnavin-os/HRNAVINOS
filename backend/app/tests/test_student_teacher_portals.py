"""The logged-in Student and Teacher portals, and the demo accounts.

A student signs in, sees the courses, buys one Full or EMI, pays on the dummy
payment screen and uploads its screenshot. Finance approves it on Income
Approvals, an HR Coordinator approves it on the Student Portal, and the
student downloads the invoice. Runs against the throwaway test database."""
import pytest

from app.core.security import hash_password
from app.database.demo_accounts import DEMO_BATCH, seed_demo_accounts
from app.models.batch import Batch
from app.models.class_session import ClassSession
from app.models.enums import LeadStatus, NotificationCategory
from app.models.lead import Lead
from app.models.notification import Notification
from app.models.student import Student
from app.models.tutor import Tutor
from app.models.user import User
from app.tests.test_part_payment import PNG

MY = "/api/v1/my"
PASSWORD = "Passw0rd!23"
SCREENSHOT = {"file": ("payment.png", PNG, "image/png")}
# The Terms & Conditions, agreed to as the first step of buying.
AGREE = {"agree_terms": True, "signed_name": "Demo Student"}

STUDENT = "demo.student@hrnavinos.com"
TEACHER = "demo.teacher@hrnavinos.com"
FINANCE = "demo.finance@hrnavinos.com"
COORDINATOR = "demo.coordinator@hrnavinos.com"


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def login(client, email: str) -> dict:
    """Signs in as a demo account, with a password the test sets - the real
    ones are only known as hashes."""
    user = await User.find_one({"email": email})
    user.password_hash = hash_password(PASSWORD)
    await user.save()
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def demo(seeded):
    assert await seed_demo_accounts() is True
    return seeded


async def test_demo_accounts_are_created_once(demo):
    assert await seed_demo_accounts() is False
    for email in (STUDENT, TEACHER, FINANCE, COORDINATOR):
        assert await User.find({"email": email}).count() == 1

    student_user = await User.find_one({"email": STUDENT})
    student = await Student.find_one({"user_id": student_user.id})
    batch = await Batch.get(student.batch_id)
    assert batch.lead_batch == DEMO_BATCH
    tutor = await Tutor.find_one({"user_id": (await User.find_one({"email": TEACHER})).id})
    assert batch.tutor_id == tutor.id


async def test_the_portals_are_for_their_own_roles(demo):
    student = await login(demo, STUDENT)
    teacher = await login(demo, TEACHER)
    finance = await login(demo, FINANCE)

    assert (await demo.get(f"{MY}/student", headers=student)).status_code == 200
    assert (await demo.get(f"{MY}/teacher", headers=teacher)).status_code == 200
    assert (await demo.get(f"{MY}/student", headers=teacher)).status_code == 403
    assert (await demo.get(f"{MY}/teacher", headers=student)).status_code == 403
    assert (await demo.get(f"{MY}/student", headers=finance)).status_code == 403
    assert (await demo.get(f"{MY}/student")).status_code == 401


async def test_teacher_sees_their_batch_students_and_classes(demo):
    page = (await demo.get(f"{MY}/teacher", headers=await login(demo, TEACHER))).json()
    assert page["has_profile"] is True
    [batch] = page["batches"]
    assert batch["name"] == DEMO_BATCH
    assert [s["name"] for s in batch["students"]] == ["Demo Student"]
    assert [c["sequence"] for c in batch["classes"]] == [1, 2]
    assert page["today"]
    assert batch["classes_held"] == sum(c["held"] for c in batch["classes"])
    for entry in batch["classes"]:
        assert (entry["attended"] is None) == (not entry["held"])
    [student] = batch["students"]
    assert student["classes_attended"] <= batch["classes_held"]


async def test_student_sees_the_courses(demo):
    page = (await demo.get(f"{MY}/student", headers=await login(demo, STUDENT))).json()
    assert page["name"] == "Demo Student"
    assert page["email"] == STUDENT
    assert page["admission_date"]
    assert page["terms_signed_at"] is None
    assert page["can_buy"] is True
    assert page["payments"] is None
    assert page["my_courses"] == []
    # The seeded pricing has three categories, each with Full and EMI.
    assert len(page["courses"]) == 3
    for course in page["courses"]:
        assert course["programs"]
        assert course["full"]["payment_plan"] == "single_shot"
        assert course["emi"]["payment_plan"] == "emi_6_weeks"
        assert len(course["emi"]["installments"]) == 6
        assert course["two_shot"]["payment_plan"] == "two_shot"
        assert len(course["two_shot"]["installments"]) == 2


async def test_full_payment_to_invoice(demo, uploads, auth_headers):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = next(c for c in page["courses"] if c["code"] == "generalist_internship")

    bought = await demo.post(
        f"{MY}/student/purchase",
        headers=student,
        json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "full", **AGREE},
    )
    assert bought.status_code == 200, bought.text
    page = bought.json()
    assert page["can_buy"] is False
    [mine] = page["my_courses"]
    assert mine["course_code"] == course["code"]
    assert mine["teacher_name"] == "Demo Teacher"
    assert mine["batch_name"] == DEMO_BATCH
    assert (mine["classes_held"], mine["classes_total"]) == (0, 2)
    assert mine["confirmed"] is False
    assert mine["approval_status"] == "payment_due"
    assert page["payments"]["payment_plan"] == "single_shot"
    assert page["next_payment"]["payment_type"] == "full"
    assert float(page["next_payment"]["amount"]) == float(course["full"]["total"])

    # A second purchase is refused while this one is held.
    again = await demo.post(
        f"{MY}/student/purchase",
        headers=student,
        json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "emi", **AGREE},
    )
    assert again.status_code == 400

    paid = await demo.post(
        f"{MY}/student/payments",
        headers=student,
        data={"mode": "upi", "transaction_id": "DEMO-TXN-1"},
        files=SCREENSHOT,
    )
    assert paid.status_code == 200, paid.text
    page = paid.json()
    [entry] = page["payments"]["entries"]
    assert entry["status"] == "awaiting"
    assert entry["submitted_by_student"] is True
    assert entry["proof_urls"]
    assert page["next_payment"] is None
    assert page["my_courses"][0]["approval_status"] == "awaiting_approval"
    # The course page's classes and recordings wait for both approvals.
    assert page["classes"] == []
    demo_class = await ClassSession.find_one({"batch_id": (await Student.find_one({"email": STUDENT})).batch_id})
    await demo_class.set({"recording_url": "https://drive.google.com/file/d/demo-recording/view"})
    recording_url = f"{MY}/student/classes/{demo_class.id}/recording"
    assert (await demo.post(recording_url, headers=student)).status_code == 403

    student_record = await Student.find_one({"email": STUDENT})
    lead = await Lead.get(student_record.purchase_lead_id)
    assert lead.status == LeadStatus.FINANCIAL_APPROVAL
    # Finance and the coordinators are told.
    told = {
        (await User.get(n.user_id)).email
        for n in await Notification.find({"category": NotificationCategory.PAYMENT_SUBMITTED}).to_list()
    }
    assert {FINANCE, COORDINATOR} <= told

    invoice_url = f"{MY}/student/payments/{entry['index']}/invoice.pdf"
    assert (await demo.get(invoice_url, headers=student)).status_code == 403

    # Finance approves on Income Approvals.
    finance = await login(demo, FINANCE)
    approved = await demo.post(f"/api/v1/leads/{lead.id}/finance-approve", headers=finance)
    assert approved.status_code == 200, approved.text
    student_record = await Student.get(student_record.id)
    assert student_record.lead_id == lead.id
    # Still in the batch they were placed in.
    assert (await Batch.get(student_record.batch_id)).lead_batch == DEMO_BATCH
    assert (await demo.get(invoice_url, headers=student)).status_code == 403

    # The HR Coordinator approves on the Student Portal.
    coordinator = await login(demo, COORDINATOR)
    coordinated = await demo.post(
        f"/api/v1/student-portal/students/{student_record.id}/payments/{entry['index']}/coordinator-approve",
        headers=coordinator,
    )
    assert coordinated.status_code == 200, coordinated.text

    page = (await demo.get(f"{MY}/student", headers=student)).json()
    [entry] = page["payments"]["entries"]
    assert entry["status"] == "approved"
    [mine] = page["my_courses"]
    assert mine["confirmed"] is True
    assert mine["approval_status"] == "approved"
    assert float(mine["paid_percent"]) == 100
    # Now the course is open: its lessons are the batch's classes.
    assert [c["sequence"] for c in page["classes"]] == [1, 2]
    opened = await demo.post(recording_url, headers=student)
    assert opened.status_code == 200, opened.text
    assert opened.json()["url"] == "https://drive.google.com/file/d/demo-recording/view"
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert next(c for c in page["classes"] if c["id"] == str(demo_class.id))["watched"] is True
    assert entry["invoice_available"] is True
    invoice = await demo.get(invoice_url, headers=student)
    assert invoice.status_code == 200, invoice.text
    assert invoice.content.startswith(b"%PDF")


async def test_emi_pays_one_installment_at_a_time(demo, uploads):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = next(c for c in page["courses"] if c["code"] == "only_recruitment")
    page = (
        await demo.post(
            f"{MY}/student/purchase",
            headers=student,
            json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "emi", **AGREE},
        )
    ).json()
    first = course["emi"]["installments"][0]
    assert page["next_payment"]["payment_type"] == "emi"
    assert float(page["next_payment"]["amount"]) == float(first)

    page = (
        await demo.post(f"{MY}/student/payments", headers=student, data={"mode": "card"}, files=SCREENSHOT)
    ).json()
    assert float(page["payments"]["entries"][0]["amount"]) == float(first)
    assert page["payments"]["balance_due_at"] is not None
    # Not again until Finance has checked it.
    again = await demo.post(f"{MY}/student/payments", headers=student, data={"mode": "card"}, files=SCREENSHOT)
    assert again.status_code == 400


async def test_terms_come_before_the_first_purchase(demo):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert page["terms_signed_at"] is None
    assert page["terms_title"]
    course = page["courses"][0]
    order = {"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "full"}

    refused = await demo.post(f"{MY}/student/purchase", headers=student, json=order)
    assert refused.status_code == 400
    assert "Terms" in refused.json()["message"]
    assert (await demo.get(f"{MY}/student", headers=student)).json()["can_buy"] is True

    unsigned = await demo.post(
        f"{MY}/student/purchase", headers=student, json={**order, "agree_terms": True, "signed_name": " "}
    )
    assert unsigned.status_code == 400

    bought = await demo.post(f"{MY}/student/purchase", headers=student, json={**order, **AGREE})
    assert bought.status_code == 200, bought.text
    assert bought.json()["terms_signed_at"] is not None
    record = await Student.find_one({"email": STUDENT})
    assert record.terms.source == "portal"
    assert record.terms.signed_name == "Demo Student"


async def test_purchase_rejects_a_course_that_does_not_exist(demo):
    response = await demo.post(
        f"{MY}/student/purchase",
        headers=await login(demo, STUDENT),
        json={"course_code": "nope", "program_value": "nope", "option": "full", **AGREE},
    )
    assert response.status_code == 400


async def test_demo_accounts_restore_a_deleted_role(seeded):
    """A database where the Student role was deleted: its name is still taken
    in the unique index, so it is restored rather than made again."""
    from app.models.role import Role

    role = await Role.find_one({"name": "Student"})
    role.soft_delete(reason="Not used")
    await role.save()

    assert await seed_demo_accounts() is True
    restored = await Role.get(role.id)
    assert restored.is_deleted is False
    for email in (STUDENT, TEACHER, FINANCE, COORDINATOR):
        assert await User.find_one({"email": email}) is not None
    assert (await seeded.get(f"{MY}/student", headers=await login(seeded, STUDENT))).status_code == 200


async def test_demo_accounts_finish_a_half_done_run(seeded):
    """Logins made by an earlier run that stopped before the classroom get
    their student and teacher profiles on the next one."""
    from app.database.demo_accounts import DEMO_USERS, _account

    for row in DEMO_USERS:
        await _account(*row)
    assert await Student.find_one({"email": STUDENT}) is None

    assert await seed_demo_accounts() is True
    student = await Student.find_one({"email": STUDENT})
    assert (await Batch.get(student.batch_id)).lead_batch == DEMO_BATCH
    teacher = await User.find_one({"email": TEACHER})
    assert await Tutor.find_one({"user_id": teacher.id}) is not None
    page = (await seeded.get(f"{MY}/teacher", headers=await login(seeded, TEACHER))).json()
    assert [b["name"] for b in page["batches"]] == [DEMO_BATCH]


async def test_two_shot_pays_half_and_half(demo, uploads):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    course = next(c for c in page["courses"] if c["code"] == "only_recruitment")
    page = (
        await demo.post(
            f"{MY}/student/purchase",
            headers=student,
            json={"course_code": course["code"], "program_value": course["programs"][0]["value"], "option": "two_shot", **AGREE},
        )
    ).json()
    half = course["two_shot"]["installments"][0]
    assert page["payments"]["payment_plan"] == "two_shot"
    assert page["next_payment"]["label"] == "Half payment 1 of 2"
    assert float(page["next_payment"]["amount"]) == float(half)
    assert page["my_courses"][0]["approval_status"] == "payment_due"

    page = (
        await demo.post(f"{MY}/student/payments", headers=student, data={"mode": "upi"}, files=SCREENSHOT)
    ).json()
    assert float(page["payments"]["entries"][0]["amount"]) == float(half)
    assert float(page["payments"]["pending_amount"]) == float(course["two_shot"]["total"]) - float(half)
    assert page["my_courses"][0]["approval_status"] == "awaiting_approval"


async def test_student_fills_in_their_profile(demo, uploads):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    assert page["profile"]["documents"] == []

    response = await demo.put(
        f"{MY}/student/profile",
        headers=student,
        json={
            "personal": {"gender": "Female", "date_of_birth": "2001-04-05", "whatsapp_number": " 9876543210 "},
            "current_location": {"city": "Chennai", "state": "Tamil Nadu", "pincode": "600001"},
            "native_same_as_current": True,
            "native_location": {"city": "Somewhere else"},
            "education": {"highest_qualification": "UG", "degree": "B.Com", "year_of_passing": "2022"},
            "professional": {"experience_level": "Fresher", "skills": ""},
            "links": {"linkedin_url": "linkedin.com/in/demo", "github_url": "javascript:alert(1)"},
        },
    )
    assert response.status_code == 200, response.text
    profile = response.json()["profile"]
    assert profile["personal"]["date_of_birth"] == "2001-04-05"
    assert profile["personal"]["whatsapp_number"] == "9876543210"
    assert profile["native_location"]["city"] == "Chennai"
    assert profile["professional"]["skills"] is None
    assert profile["links"]["linkedin_url"] == "https://linkedin.com/in/demo"
    assert profile["links"]["github_url"].startswith("https://")
    assert profile["updated_at"]

    upload = await demo.post(
        f"{MY}/student/profile/documents",
        headers=student,
        data={"label": "Resume"},
        files={"file": ("resume.png", PNG, "image/png")},
    )
    assert upload.status_code == 200, upload.text
    [document] = upload.json()["profile"]["documents"]
    assert document["label"] == "Resume"
    assert document["file_name"] == "resume.png"

    # Saving the form again keeps the uploaded documents.
    again = await demo.put(f"{MY}/student/profile", headers=student, json={"personal": {"date_of_birth": ""}, "education": {"degree": "B.Sc"}})
    assert again.status_code == 200, again.text
    assert len(again.json()["profile"]["documents"]) == 1
    assert again.json()["profile"]["current_location"]["city"] is None
    assert again.json()["profile"]["personal"]["date_of_birth"] is None

    removed = await demo.delete(f"{MY}/student/profile/documents/0", headers=student)
    assert removed.status_code == 200, removed.text
    assert removed.json()["profile"]["documents"] == []
    assert (await demo.delete(f"{MY}/student/profile/documents/0", headers=student)).status_code == 404

    # The profile picture: an image only, saved under its type's extension.
    assert page["photo_url"] is None
    photo = await demo.post(
        f"{MY}/student/profile/photo", headers=student, files={"file": ("me.html", PNG, "image/png")}
    )
    assert photo.status_code == 200, photo.text
    assert photo.json()["photo_url"].startswith("/uploads/students/photos/")
    assert photo.json()["photo_url"].endswith(".png")
    assert (await demo.get(f"{MY}/student", headers=student)).json()["photo_url"] == photo.json()["photo_url"]
    not_an_image = await demo.post(
        f"{MY}/student/profile/photo", headers=student, files={"file": ("me.pdf", b"%PDF-1.4", "application/pdf")}
    )
    assert not_an_image.status_code == 400
    cleared = await demo.delete(f"{MY}/student/profile/photo", headers=student)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["photo_url"] is None

    teacher = await login(demo, TEACHER)
    assert (await demo.delete(f"{MY}/student/profile/photo", headers=teacher)).status_code == 403
    assert (await demo.put(f"{MY}/student/profile", headers=teacher, json={})).status_code == 403
