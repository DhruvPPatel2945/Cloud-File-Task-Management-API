from tests.test_api import auth_header, login_user, register_user


VALID_PDF = b"%PDF-1.4\n%test content\n"
VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF"


def test_file_routes_require_authentication(client):
    assert client.get("/files").status_code == 401
    assert client.post(
        "/files/upload",
        files={"file": ("doc.pdf", VALID_PDF, "application/pdf")},
    ).status_code == 401
    assert client.get("/files/1/download").status_code == 401
    assert client.delete("/files/1").status_code == 401


def test_upload_list_download_and_delete_file(client, fake_s3):
    register_user(client, "alice@example.com")
    headers = auth_header(login_user(client, "alice@example.com"))

    # Create a task to attach a file to
    task_resp = client.post(
        "/tasks",
        headers=headers,
        json={"title": "Upload attachment", "completed": False},
    )
    assert task_resp.status_code == 201
    task_id = task_resp.json()["id"]

    upload = client.post(
        f"/files/upload?task_id={task_id}",
        headers=headers,
        files={"file": ("../../evil\\report.pdf", VALID_PDF, "application/pdf")},
    )
    assert upload.status_code == 201
    meta = upload.json()
    assert meta["original_filename"] == "report.pdf"
    assert meta["content_type"] == "application/pdf"
    assert meta["size_bytes"] == len(VALID_PDF)
    assert meta["task_id"] == task_id
    assert "object_key" not in meta
    assert len(fake_s3.objects) == 1

    # Stored S3 object key must be randomized and scoped under user's prefix
    stored_bucket, stored_key = next(iter(fake_s3.objects.keys()))
    assert stored_bucket == "test-task-files"
    assert stored_key.startswith("users/")
    assert "evil" not in stored_key
    assert "report.pdf" not in stored_key

    listed = client.get("/files", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == meta["id"]

    fetched = client.get(f"/files/{meta['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == meta["id"]

    download = client.get(f"/files/{meta['id']}/download", headers=headers)
    assert download.status_code == 200
    dl_body = download.json()
    assert dl_body["expires_in"] == 60
    assert stored_key in dl_body["download_url"]
    assert "X-Amz-Expires=60" in dl_body["download_url"]

    deleted = client.delete(f"/files/{meta['id']}", headers=headers)
    assert deleted.status_code == 200
    assert len(fake_s3.objects) == 0
    assert client.get(f"/files/{meta['id']}", headers=headers).status_code == 404


def test_file_validation_rejects_bad_types_magic_bytes_and_oversize(client, monkeypatch):
    register_user(client, "alice@example.com")
    headers = auth_header(login_user(client, "alice@example.com"))

    # Unsupported content type
    txt_resp = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert txt_resp.status_code == 415

    # Spoofed content type (text bytes pretending to be PDF)
    spoof_resp = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert spoof_resp.status_code == 415

    # Valid PNG and JPEG succeed
    png_resp = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("pic.png", VALID_PNG, "image/png")},
    )
    assert png_resp.status_code == 201

    jpg_resp = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("photo.jpg", VALID_JPEG, "image/jpeg")},
    )
    assert jpg_resp.status_code == 201

    # Oversized file rejected with 413
    from app.config import settings

    monkeypatch.setattr(settings, "max_upload_bytes", 16)
    big_pdf = VALID_PDF + b"A" * 32
    big_resp = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("big.pdf", big_pdf, "application/pdf")},
    )
    assert big_resp.status_code == 413


def test_users_cannot_access_each_others_files_or_tasks(client):
    register_user(client, "alice@example.com")
    register_user(client, "bob@example.com")
    alice_headers = auth_header(login_user(client, "alice@example.com"))
    bob_headers = auth_header(login_user(client, "bob@example.com"))

    alice_task = client.post(
        "/tasks",
        headers=alice_headers,
        json={"title": "Alice task", "completed": False},
    ).json()

    # Bob cannot attach a file to Alice's task
    bad_attach = client.post(
        f"/files/upload?task_id={alice_task['id']}",
        headers=bob_headers,
        files={"file": ("doc.pdf", VALID_PDF, "application/pdf")},
    )
    assert bad_attach.status_code == 404

    alice_file = client.post(
        "/files/upload",
        headers=alice_headers,
        files={"file": ("secret.pdf", VALID_PDF, "application/pdf")},
    ).json()
    file_id = alice_file["id"]

    # Bob cannot list, inspect, download, or delete Alice's file
    assert client.get("/files", headers=bob_headers).json() == []
    assert client.get(f"/files/{file_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/files/{file_id}/download", headers=bob_headers).status_code == 404
    assert client.delete(f"/files/{file_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/files/{file_id}", headers=alice_headers).status_code == 200


def test_s3_failure_returns_502(client, fake_s3):
    register_user(client, "alice@example.com")
    headers = auth_header(login_user(client, "alice@example.com"))

    fake_s3.fail_on_put = True
    resp = client.post(
        "/files/upload",
        headers=headers,
        files={"file": ("doc.pdf", VALID_PDF, "application/pdf")},
    )
    assert resp.status_code == 502
