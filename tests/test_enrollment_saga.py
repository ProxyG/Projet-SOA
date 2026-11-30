"""UC4 - Inscription : la saga et ses compensations (modèle DTP appliqué aux microservices)."""

from tests.conftest import API


def saga_steps(client, enrollment_id):
    trace = client.get(f"{API}/enrollments/{enrollment_id}/saga").json()
    return [(s["step"], s["status"]) for s in trace["steps"]]


def reserved_seats(client, session_id):
    return client.get(f"{API}/sessions/{session_id}").json()["reserved_seats"]


def test_successful_saga_confirms_enrollment(client, create_course, create_session, enroll):
    session = create_session(create_course()["id"])
    response = enroll("ING-001", session["id"])

    assert response.status_code == 201
    enrollment = response.json()
    assert enrollment["status"] == "CONFIRMED"
    assert reserved_seats(client, session["id"]) == 1
    assert saga_steps(client, enrollment["id"]) == [
        ("create_enrollment", "SUCCEEDED"),
        ("reserve_seat", "SUCCEEDED"),
        ("verify_engineer", "SUCCEEDED"),
        ("confirm_enrollment", "SUCCEEDED"),
    ]


def test_unknown_engineer_triggers_compensation(client, create_course, create_session, enroll):
    session = create_session(create_course()["id"])
    response = enroll("ING-999", session["id"])

    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "SagaFailedError"
    assert body["saga_id"]
    # La place réservée à l'étape 2 a été libérée par la compensation.
    assert reserved_seats(client, session["id"]) == 0
    enrollment = client.get(f"{API}/enrollments/{body['enrollment_id']}").json()
    assert enrollment["status"] == "FAILED"
    assert "inconnu" in enrollment["failure_reason"]
    assert saga_steps(client, body["enrollment_id"]) == [
        ("create_enrollment", "SUCCEEDED"),
        ("reserve_seat", "SUCCEEDED"),
        ("verify_engineer", "FAILED"),
        ("reserve_seat", "COMPENSATED"),
        ("create_enrollment", "COMPENSATED"),
    ]


def test_profile_service_down_returns_503_and_compensates(
    client, profiles, create_course, create_session, enroll
):
    session = create_session(create_course()["id"])
    profiles.available = False

    response = enroll("ING-001", session["id"])

    assert response.status_code == 503
    assert reserved_seats(client, session["id"]) == 0
    profiles.available = True
    # Une fois le service rétabli, l'ingénieur peut réessayer.
    assert enroll("ING-001", session["id"]).status_code == 201


def test_full_session_fails_at_reservation_step(client, create_course, create_session, enroll):
    session = create_session(create_course()["id"], capacity=1)
    assert enroll("ING-001", session["id"]).status_code == 201

    response = enroll("ING-002", session["id"])

    assert response.status_code == 409
    assert reserved_seats(client, session["id"]) == 1
    assert saga_steps(client, response.json()["enrollment_id"]) == [
        ("create_enrollment", "SUCCEEDED"),
        ("reserve_seat", "FAILED"),
        ("create_enrollment", "COMPENSATED"),
    ]


def test_double_enrollment_is_rejected_before_saga(client, create_course, create_session, enroll):
    session = create_session(create_course()["id"])
    enroll("ING-001", session["id"])
    response = enroll("ING-001", session["id"])
    assert response.status_code == 409
    assert response.json()["error"] == "ConflictError"
    assert reserved_seats(client, session["id"]) == 1


def test_prerequisites_are_enforced(client, create_course, create_session, enroll):
    base = create_course("IA-101")
    advanced = create_course("IA-201", prerequisite_ids=[base["id"]])
    session = create_session(advanced["id"])
    response = enroll("ING-001", session["id"])
    assert response.status_code == 422
    assert "IA-101" in response.json()["message"]


def test_cancel_releases_seat(client, create_course, create_session, enroll):
    session = create_session(create_course()["id"])
    enrollment = enroll("ING-001", session["id"]).json()

    response = client.post(f"{API}/enrollments/{enrollment['id']}/cancel")

    assert response.json()["status"] == "CANCELLED"
    assert reserved_seats(client, session["id"]) == 0
    assert client.post(f"{API}/enrollments/{enrollment['id']}/cancel").status_code == 422


def test_list_enrollments_by_status(client, create_course, create_session, enroll):
    session = create_session(create_course()["id"])
    enroll("ING-001", session["id"])
    enroll("ING-999", session["id"])
    failed = client.get(f"{API}/enrollments?status=FAILED").json()
    assert [e["engineer_id"] for e in failed] == ["ING-999"]
