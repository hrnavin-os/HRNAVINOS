"""A program's course: its page and its curriculum of modules and recorded
lessons, edited from the Programs screen, and what a student who bought the
program sees of it on their course page once it is approved."""
import pytest

from app.models.lead import Lead
from app.models.program import Program, ProgramCourse
from app.models.student import Student
from app.tests.test_part_payment import PNG
from app.tests.test_student_teacher_portals import AGREE, COORDINATOR, FINANCE, MY, SCREENSHOT, STUDENT, login

PROGRAMS = "/api/v1/programs"
PDF = b"%PDF-1.4\n%demo\n"
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


@pytest.fixture
def uploads(monkeypatch, tmp_path):
    from app.config.settings import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


async def first_program(client, headers) -> dict:
    listed = await client.get(PROGRAMS, headers=headers)
    assert listed.status_code == 200, listed.text
    return listed.json()["items"][0]


def a_course(video_url: str, file_url: str) -> dict:
    return {
        "subtitle": "  Hire well, from sourcing to offer  ",
        "level": "beginner",
        "language": "English",
        "learning_outcomes": ["Write a job description", "  ", "Screen resumes"],
        "requirements": ["A laptop"],
        "modules": [
            {
                "title": "Introduction",
                "lessons": [
                    {
                        "title": "What recruiters do",
                        "description": "The role, end to end.",
                        "video_url": video_url,
                        "duration_seconds": 754,
                        "resources": [
                            {"kind": "file", "title": "Notes", "url": file_url},
                            {"kind": "link", "title": "Reading", "url": "https://example.com/recruiting"},
                        ],
                    },
                    {"title": "Job descriptions", "video_url": "https://www.youtube.com/watch?v=abc123"},
                    {"title": "Still being recorded", "is_published": False},
                ],
            },
            {"title": "Drafts only", "lessons": [{"title": "Not yet", "is_published": False}]},
        ],
    }


async def test_admin_builds_a_course(seeded, auth_headers, uploads):
    program = await first_program(seeded, auth_headers)
    course_url = f"{PROGRAMS}/{program['id']}/course"

    empty = await seeded.get(course_url, headers=auth_headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["modules"] == []

    video = await seeded.post(
        f"{course_url}/uploads",
        headers=auth_headers,
        data={"kind": "video"},
        files={"file": ("intro.mp4", MP4, "video/mp4")},
    )
    assert video.status_code == 201, video.text
    video_url = video.json()["url"]
    assert video_url.startswith("/uploads/programs/videos/") and video_url.endswith(".mp4")
    assert (uploads / video_url.removeprefix("/uploads/")).read_bytes() == MP4

    notes = await seeded.post(
        f"{course_url}/uploads",
        headers=auth_headers,
        data={"kind": "file"},
        files={"file": ("notes.pdf", PDF, "application/pdf")},
    )
    assert notes.status_code == 201, notes.text
    assert notes.json()["file_name"] == "notes.pdf"

    thumb = await seeded.post(
        f"{course_url}/uploads", headers=auth_headers, data={"kind": "image"}, files={"file": ("t.png", PNG, "image/png")}
    )
    assert thumb.status_code == 201, thumb.text

    body = a_course(video_url, notes.json()["url"]) | {"thumbnail_url": thumb.json()["url"]}
    saved = await seeded.put(course_url, headers=auth_headers, json=body)
    assert saved.status_code == 200, saved.text
    course = saved.json()
    assert course["subtitle"] == "Hire well, from sourcing to offer"
    assert course["learning_outcomes"] == ["Write a job description", "Screen resumes"]
    first = course["modules"][0]["lessons"][0]
    assert first["id"] and first["duration_seconds"] == 754

    # Saving again with the ids keeps them: a student's ticks hang off them.
    course["modules"][0]["lessons"].reverse()
    again = await seeded.put(course_url, headers=auth_headers, json=course)
    assert again.status_code == 200, again.text
    assert again.json()["modules"][0]["lessons"][-1]["id"] == first["id"]

    # The list of programs still works and stays light.
    listed = await seeded.get(PROGRAMS, headers=auth_headers)
    assert "course" not in listed.json()["items"][0]


@pytest.mark.parametrize(
    "change",
    [
        {"thumbnail_url": "https://evil.example/x.png"},
        {"thumbnail_url": "/uploads/programs/../secrets/x"},
        {"intro_video_url": "https://evil.example/video.mp4"},
        {"intro_video_url": "http://www.youtube.com/watch?v=abc"},
        {"modules": [{"title": "M", "lessons": [{"title": "L", "resources": [{"kind": "link", "title": "x", "url": "javascript:alert(1)"}]}]}]},
        {"modules": [{"title": "M", "lessons": [{"title": "L", "resources": [{"kind": "file", "title": "x", "url": "/uploads/students/photos/a.png"}]}]}]},
        {"modules": [{"title": "M", "lessons": [{"title": ""}]}]},
    ],
)
async def test_course_rejects_what_it_should_not_show(seeded, auth_headers, change):
    program = await first_program(seeded, auth_headers)
    response = await seeded.put(f"{PROGRAMS}/{program['id']}/course", headers=auth_headers, json=change)
    assert response.status_code == 422, response.text


async def test_course_uploads_check_the_file(seeded, auth_headers, uploads):
    program = await first_program(seeded, auth_headers)
    url = f"{PROGRAMS}/{program['id']}/course/uploads"
    as_video = await seeded.post(url, headers=auth_headers, data={"kind": "video"}, files={"file": ("x.pdf", PDF, "application/pdf")})
    assert as_video.status_code == 400
    page = await seeded.post(url, headers=auth_headers, data={"kind": "file"}, files={"file": ("x.html", b"<p>", "text/html")})
    assert page.status_code == 400


async def test_course_is_editors_only(demo):
    student = await login(demo, STUDENT)
    program = await Program.find_one({"is_deleted": False})
    assert (await demo.get(f"{PROGRAMS}/{program.id}/course", headers=student)).status_code == 403
    assert (await demo.put(f"{PROGRAMS}/{program.id}/course", headers=student, json={})).status_code == 403


@pytest.fixture
async def demo(seeded):
    from app.database.demo_accounts import seed_demo_accounts

    assert await seed_demo_accounts() is True
    return seeded


async def test_student_studies_the_course_once_approved(demo, uploads):
    student = await login(demo, STUDENT)
    page = (await demo.get(f"{MY}/student", headers=student)).json()
    offer = page["courses"][0]
    program_value = offer["programs"][0]["value"]
    program = await Program.find_one({"value": program_value})
    # Validated first, so the lessons are stored with their ids.
    program.course = ProgramCourse.model_validate(a_course("https://vimeo.com/123456", "/uploads/programs/files/notes.pdf"))
    await program.save()
    program = await Program.get(program.id)
    lessons = program.course.lessons()
    published, draft = lessons[0], lessons[2]

    bought = await demo.post(
        f"{MY}/student/purchase",
        headers=student,
        json={"course_code": offer["code"], "program_value": program_value, "option": "full", **AGREE},
    )
    assert bought.status_code == 200, bought.text
    paid = await demo.post(f"{MY}/student/payments", headers=student, data={"mode": "upi"}, files=SCREENSHOT)
    assert paid.status_code == 200, paid.text
    assert paid.json()["course_content"] is None
    progress_url = f"{MY}/student/lessons/{published.id}/progress"
    assert (await demo.put(progress_url, headers=student, json={"completed": True})).status_code == 403

    record = await Student.find_one({"email": STUDENT})
    lead = await Lead.get(record.purchase_lead_id)
    finance = await login(demo, FINANCE)
    assert (await demo.post(f"/api/v1/leads/{lead.id}/finance-approve", headers=finance)).status_code == 200
    coordinator = await login(demo, COORDINATOR)
    coordinated = await demo.post(
        f"/api/v1/student-portal/students/{record.id}/payments/0/coordinator-approve", headers=coordinator
    )
    assert coordinated.status_code == 200, coordinated.text

    content = (await demo.get(f"{MY}/student", headers=student)).json()["course_content"]
    assert content["subtitle"] == "Hire well, from sourcing to offer"
    # Drafts are held back, and a module of nothing but drafts with them.
    assert [module["title"] for module in content["modules"]] == ["Introduction"]
    assert [lesson["title"] for lesson in content["modules"][0]["lessons"]] == ["What recruiters do", "Job descriptions"]
    assert (content["lessons_total"], content["lessons_completed"]) == (2, 0)

    done = await demo.put(progress_url, headers=student, json={"completed": True})
    assert done.status_code == 200, done.text
    assert done.json()["course_content"]["lessons_completed"] == 1
    assert done.json()["course_content"]["modules"][0]["lessons"][0]["completed"] is True
    # Ticking twice is still one lesson.
    twice = await demo.put(progress_url, headers=student, json={"completed": True})
    assert twice.json()["course_content"]["lessons_completed"] == 1

    undone = await demo.put(progress_url, headers=student, json={"completed": False})
    assert undone.json()["course_content"]["lessons_completed"] == 0

    hidden = await demo.put(f"{MY}/student/lessons/{draft.id}/progress", headers=student, json={"completed": True})
    assert hidden.status_code == 404
