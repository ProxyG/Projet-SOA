"""UC5 Progression, UC6 Évaluation et certification, UC8 Statistiques."""

import pytest

from tests.conftest import API

QUIZ = {
    "passing_score": 50,
    "max_attempts": 2,
    "questions": [
        {"question": "Combien font 2 + 2 ?", "choices": ["3", "4"], "answer": 1},
        {"question": "Python est-il typé dynamiquement ?", "choices": ["Oui", "Non"], "answer": 0},
    ],
}


@pytest.fixture()
def confirmed(client, create_course, create_session, enroll):
    """Une formation à 2 modules avec QCM, et une inscription confirmée de ING-001."""
    course = create_course("IA-101", skills=["Python", "LLM"])
    client.put(f"{API}/courses/{course['id']}/assessment", json=QUIZ)
    session = create_session(course["id"])
    enrollment = enroll("ING-001", session["id"]).json()
    return course, enrollment


def complete_all(client, course, enrollment):
    for module in course["modules"]:
        response = client.post(
            f"{API}/enrollments/{enrollment['id']}/modules/{module['id']}/complete"
        )
    return response.json()


def test_progress_reaches_completed(client, confirmed):
    course, enrollment = confirmed
    first = course["modules"][0]["id"]
    progress = client.post(f"{API}/enrollments/{enrollment['id']}/modules/{first}/complete").json()
    assert progress["percent"] == 50.0
    assert progress["status"] == "CONFIRMED"
    # Valider deux fois le même module ne compte qu'une fois.
    client.post(f"{API}/enrollments/{enrollment['id']}/modules/{first}/complete")
    assert client.get(f"{API}/enrollments/{enrollment['id']}/progress").json()["percent"] == 50.0

    final = complete_all(client, course, enrollment)
    assert final["percent"] == 100.0
    assert final["status"] == "COMPLETED"
    assert len(client.get(f"{API}/engineers/ING-001/progress").json()) == 1


def test_module_from_other_course_is_rejected(client, confirmed, create_course):
    _, enrollment = confirmed
    other = create_course("CLOUD-101")
    module_id = other["modules"][0]["id"]
    response = client.post(f"{API}/enrollments/{enrollment['id']}/modules/{module_id}/complete")
    assert response.status_code == 404


def test_path_progress_suggests_next_course(client, confirmed, create_course):
    course, enrollment = confirmed
    next_course = create_course("IA-201")
    path = client.post(
        f"{API}/paths",
        json={
            "title": "Ingénieur IA",
            "target_role": "Ingénieur IA",
            "course_ids": [course["id"], next_course["id"]],
        },
    ).json()
    complete_all(client, course, enrollment)

    progress = client.get(f"{API}/paths/{path['id']}/progress/ING-001").json()

    assert progress["percent"] == 50.0
    assert progress["next_course"]["code"] == "IA-201"


def test_public_assessment_hides_answers(client, confirmed):
    course, _ = confirmed
    assessment = client.get(f"{API}/courses/{course['id']}/assessment").json()
    assert "answer" not in assessment["questions"][0]
    assert client.get(f"{API}/courses/{course['id']}").json()["has_assessment"] is True


def test_invalid_answer_index_is_rejected(client, create_course):
    course = create_course()
    bad = {"questions": [{"question": "Question ?", "choices": ["A", "B"], "answer": 5}]}
    assert client.put(f"{API}/courses/{course['id']}/assessment", json=bad).status_code == 422


def test_attempt_requires_completed_course(client, confirmed):
    _, enrollment = confirmed
    response = client.post(
        f"{API}/enrollments/{enrollment['id']}/attempts", json={"answers": [1, 0]}
    )
    assert response.status_code == 422


def test_passing_attempt_issues_verifiable_certificate(client, confirmed):
    course, enrollment = confirmed
    complete_all(client, course, enrollment)

    result = client.post(
        f"{API}/enrollments/{enrollment['id']}/attempts", json={"answers": [1, 0]}
    ).json()

    assert result["passed"] is True
    assert result["score"] == 100.0
    code = result["certificate"]["code"]
    verified = client.get(f"{API}/certificates/{code}").json()
    assert verified["engineer_id"] == "ING-001"
    assert verified["course_title"] == course["title"]
    assert client.get(f"{API}/certificates/CERT-FAUX").status_code == 404
    again = client.post(f"{API}/enrollments/{enrollment['id']}/attempts", json={"answers": [1, 0]})
    assert again.status_code == 409


def test_attempts_are_limited(client, confirmed):
    course, enrollment = confirmed
    complete_all(client, course, enrollment)
    url = f"{API}/enrollments/{enrollment['id']}/attempts"

    first = client.post(url, json={"answers": [0, 1]}).json()
    assert first["passed"] is False
    assert first["attempts_remaining"] == 1
    client.post(url, json={"answers": [0, 1]})

    assert client.post(url, json={"answers": [1, 0]}).status_code == 422
    assert client.post(url, json={"answers": [1]}).status_code == 422
    assert len(client.get(url).json()) == 2


def test_statistics(client, confirmed, create_course, create_session, enroll):
    course, enrollment = confirmed
    other_session = create_session(create_course("CLOUD-101", skills=["Kubernetes"])["id"])
    enroll("ING-002", other_session["id"])
    enroll("ING-003", other_session["id"])
    complete_all(client, course, enrollment)
    client.post(f"{API}/enrollments/{enrollment['id']}/attempts", json={"answers": [1, 0]})

    overview = client.get(f"{API}/stats/overview").json()
    assert overview["courses"] == 2
    assert overview["enrollments_by_status"]["CONFIRMED"] == 2
    assert overview["enrollments_by_status"]["COMPLETED"] == 1
    assert overview["certificates_issued"] == 1
    assert overview["certification_rate"] == 100.0

    top = client.get(f"{API}/stats/top-courses?limit=1").json()
    assert top[0]["code"] == "CLOUD-101" and top[0]["enrollments"] == 2

    pass_rates = client.get(f"{API}/stats/pass-rates").json()
    assert pass_rates == [
        {
            "course_id": course["id"],
            "code": "IA-101",
            "title": course["title"],
            "candidates": 1,
            "certified": 1,
            "pass_rate": 100.0,
            "average_score": 100.0,
        }
    ]

    skills = {s["skill"]: s["enrollments"] for s in client.get(f"{API}/stats/skills").json()}
    assert skills == {"Kubernetes": 2, "Python": 1, "LLM": 1}

    fill = client.get(f"{API}/stats/sessions-fill").json()
    assert {f["reserved_seats"] for f in fill} == {1, 2}


def test_health(client):
    assert client.get("/health").json()["status"] == "UP"


def test_web_interface_is_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "Formation Service" in page.text
    assert client.get("/ui/app.js").status_code == 200
    assert client.get("/ui/config").json() == {"api_prefix": "/api/v1"}
