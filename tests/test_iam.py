from app import db_models
from tests.test_api import auth_header, login_user, register_user
from tests.test_files import VALID_PDF


def _set_user_role(db_session, email: str, role: str) -> None:
    user = db_session.query(db_models.User).filter(db_models.User.email == email).first()
    assert user is not None
    user.role = role
    db_session.commit()


def test_iam_me_and_admin_policies_endpoint(client, db_session):
    register_user(client, "member@example.com")
    register_user(client, "admin@example.com")
    _set_user_role(db_session, "admin@example.com", "admin")

    member_headers = auth_header(login_user(client, "member@example.com"))
    admin_headers = auth_header(login_user(client, "admin@example.com"))

    me = client.get("/iam/me", headers=member_headers)
    assert me.status_code == 200
    body = me.json()
    assert body["role"] == "member"
    assert body["principal"].startswith("urn:task-api:user:")
    assert "tasks:create" in body["statements"][0]["actions"]

    # Non-admin member cannot inspect system policy definitions
    assert client.get("/iam/policies", headers=member_headers).status_code == 403

    # Admin can inspect system policy definitions
    policies = client.get("/iam/policies", headers=admin_headers)
    assert policies.status_code == 200
    assert "readonly" in policies.json()
    assert "admin" in policies.json()


def test_readonly_role_can_read_but_cannot_mutate(client, db_session):
    register_user(client, "reader@example.com")
    headers = auth_header(login_user(client, "reader@example.com"))

    # Create one task and upload one file while still member
    task = client.post(
        "/tasks",
        headers=headers,
        json={"title": "Existing task", "completed": False},
    )
    assert task.status_code == 201
    task_id = task.json()["id"]

    uploaded = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("doc.pdf", VALID_PDF, "application/pdf")},
    )
    assert uploaded.status_code == 201
    file_id = uploaded.json()["id"]

    # Downgrade account to readonly
    _set_user_role(db_session, "reader@example.com", "readonly")

    # Read operations succeed
    assert client.get("/tasks", headers=headers).status_code == 200
    assert client.get(f"/tasks/{task_id}", headers=headers).status_code == 200
    assert client.get("/files", headers=headers).status_code == 200
    assert client.get(f"/files/{file_id}/download", headers=headers).status_code == 200

    # Mutating operations are denied with 403 Forbidden
    assert client.post(
        "/tasks",
        headers=headers,
        json={"title": "Blocked", "completed": False},
    ).status_code == 403
    assert client.put(
        f"/tasks/{task_id}",
        headers=headers,
        json={"title": "Blocked update"},
    ).status_code == 403
    assert client.delete(f"/tasks/{task_id}", headers=headers).status_code == 403
    assert client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("blocked.pdf", VALID_PDF, "application/pdf")},
    ).status_code == 403
    assert client.delete(f"/files/{file_id}", headers=headers).status_code == 403
