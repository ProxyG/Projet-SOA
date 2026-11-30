"""UC1 Catalogue, UC2 Parcours, UC3 Sessions."""

from datetime import date, timedelta

from tests.conftest import API


def test_create_and_get_course(client, create_course):
    course = create_course("IA-101")
    assert course["code"] == "IA-101"
    assert [m["position"] for m in course["modules"]] == [1, 2]
    assert course["has_assessment"] is False
    assert client.get(f"{API}/courses/{course['id']}").json()["title"] == "Formation IA-101"


def test_duplicate_course_code_is_rejected(client, create_course):
    create_course("IA-101")
    response = client.post(
        f"{API}/courses",
        json={
            "code": "IA-101",
            "title": "Doublon",
            "domain": "IA",
            "level": "DEBUTANT",
            "modality": "DISTANCIEL",
            "duration_hours": 5,
        },
    )
    assert response.status_code == 409


def test_unknown_course_returns_404(client):
    response = client.get(f"{API}/courses/999")
    assert response.status_code == 404
    assert response.json()["error"] == "NotFoundError"


def test_filter_courses(client, create_course):
    create_course("IA-101", skills=["Python"])
    create_course("CLOUD-101", domain="CLOUD", skills=["Kubernetes"])
    assert [c["code"] for c in client.get(f"{API}/courses?domain=CLOUD").json()] == ["CLOUD-101"]
    assert [c["code"] for c in client.get(f"{API}/courses?skill=kuber").json()] == ["CLOUD-101"]
    assert len(client.get(f"{API}/courses?q=formation").json()) == 2


def test_prerequisite_cycle_is_rejected(client, create_course):
    base = create_course("IA-101")
    advanced = create_course("IA-201", prerequisite_ids=[base["id"]])
    response = client.patch(
        f"{API}/courses/{base['id']}", json={"prerequisite_ids": [advanced["id"]]}
    )
    assert response.status_code == 422


def test_add_module(client, create_course):
    course = create_course()
    response = client.post(f"{API}/courses/{course['id']}/modules", json={"title": "Module 3"})
    assert response.status_code == 201
    assert response.json()["modules"][-1] == {
        "id": response.json()["modules"][-1]["id"],
        "title": "Module 3",
        "position": 3,
    }


def test_learning_path_keeps_order_and_sums_hours(client, create_course):
    first = create_course("IA-101", duration_hours=10)
    second = create_course("IA-201", duration_hours=15)
    response = client.post(
        f"{API}/paths",
        json={
            "title": "Ingénieur IA",
            "target_role": "Ingénieur IA",
            "course_ids": [second["id"], first["id"]],
        },
    )
    assert response.status_code == 201
    path = response.json()
    assert [s["course"]["code"] for s in path["steps"]] == ["IA-201", "IA-101"]
    assert path["total_hours"] == 25


def test_learning_path_rejects_duplicates_and_unknown_courses(client, create_course):
    course = create_course()
    body = {"title": "Parcours", "target_role": "Ingénieur"}
    dup = client.post(f"{API}/paths", json={**body, "course_ids": [course["id"], course["id"]]})
    assert dup.status_code == 422
    unknown = client.post(f"{API}/paths", json={**body, "course_ids": [course["id"], 999]})
    assert unknown.status_code == 404


def test_session_in_the_past_is_rejected(client, create_course):
    course = create_course()
    yesterday = date.today() - timedelta(days=1)
    response = client.post(
        f"{API}/sessions",
        json={
            "course_id": course["id"],
            "start_date": yesterday.isoformat(),
            "end_date": yesterday.isoformat(),
            "trainer": "Formateur",
            "capacity": 5,
        },
    )
    assert response.status_code == 422


def test_session_capacity_cannot_drop_below_reservations(
    client, create_course, create_session, enroll
):
    session = create_session(create_course()["id"], capacity=3)
    enroll("ING-001", session["id"])
    enroll("ING-002", session["id"])
    response = client.patch(f"{API}/sessions/{session['id']}", json={"capacity": 1})
    assert response.status_code == 422
    assert client.patch(f"{API}/sessions/{session['id']}", json={"capacity": 2}).status_code == 200


def test_cannot_delete_session_or_course_with_active_enrollments(
    client, create_course, create_session, enroll
):
    course = create_course()
    session = create_session(course["id"])
    enroll("ING-001", session["id"])
    assert client.delete(f"{API}/sessions/{session['id']}").status_code == 409
    assert client.delete(f"{API}/courses/{course['id']}").status_code == 409
