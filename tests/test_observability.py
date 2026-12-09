import json
import logging

from app.database import get_db
from app.logging_config import JsonFormatter
from app.main import app


def test_request_id_header_is_generated_and_preserved(client):
    r_auto = client.get("/health")
    assert r_auto.status_code == 200
    assert r_auto.headers.get("X-Request-ID")

    r_custom = client.get("/health", headers={"X-Request-ID": "req-abc-123"})
    assert r_custom.status_code == 200
    assert r_custom.headers.get("X-Request-ID") == "req-abc-123"


def test_readiness_endpoint_reports_ok_and_degraded_states(client, fake_s3):
    ok_resp = client.get("/health/ready")
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {
        "status": "ready",
        "checks": {"database": "ok", "storage": "ok"},
    }

    # Storage failure degrades readiness cleanly with 503
    fake_s3.fail_on_head = True
    s3_down = client.get("/health/ready")
    assert s3_down.status_code == 503
    assert s3_down.json() == {
        "status": "degraded",
        "checks": {"database": "ok", "storage": "error"},
    }
    fake_s3.fail_on_head = False

    # Database failure degrades readiness cleanly with 503
    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("DB unreachable")

    prev_override = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        db_down = client.get("/health/ready")
    finally:
        app.dependency_overrides[get_db] = prev_override

    assert db_down.status_code == 503
    assert db_down.json() == {
        "status": "degraded",
        "checks": {"database": "error", "storage": "ok"},
    }


def test_json_log_formatter_serializes_structured_fields():
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="task_api",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request_completed",
        args=(),
        exc_info=None,
    )
    record.fields = {"request_id": "req-1", "status_code": 200}
    parsed = json.loads(formatter.format(record))
    assert parsed["level"] == "INFO"
    assert parsed["message"] == "request_completed"
    assert parsed["request_id"] == "req-1"
    assert parsed["status_code"] == 200
