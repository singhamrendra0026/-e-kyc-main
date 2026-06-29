from audit_sink import log_audit_event


def test_audit_rotation_creates_rotated_file(monkeypatch, tmp_path):
    out = tmp_path / "ekyc_audit.jsonl"
    monkeypatch.setenv("AUDIT_LOG_ENABLED", "true")
    monkeypatch.setenv("AUDIT_LOG_PATH", str(out))
    monkeypatch.setenv("AUDIT_LOG_MAX_BYTES", "1")
    monkeypatch.setenv("AUDIT_LOG_MAX_FILES", "3")

    log_audit_event("first", {"value": 1})
    log_audit_event("second", {"value": 2})

    rotated = tmp_path / "ekyc_audit.1.jsonl"
    assert rotated.exists()
    assert out.exists()
    assert "second" in out.read_text(encoding="utf-8")
