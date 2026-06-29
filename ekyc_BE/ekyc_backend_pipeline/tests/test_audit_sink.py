import json

from audit_sink import log_audit_event


def test_audit_sink_writes_redacted_record(monkeypatch, tmp_path):
    out = tmp_path / "audit.jsonl"
    monkeypatch.setenv("AUDIT_LOG_ENABLED", "true")
    monkeypatch.setenv("AUDIT_LOG_PATH", str(out))

    log_audit_event(
        "face_match_completed",
        {
            "token": "abc123",
            "images": ["base64payload"],
            "metadata": {"selfie_source": "webcam_capture"},
        },
    )

    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["event"] == "face_match_completed"
    assert "redacted" in record["payload"]["token"]
    assert "redacted" in record["payload"]["images"]
    assert record["payload"]["metadata"]["selfie_source"] == "webcam_capture"


def test_morph_detect_completed_includes_decision_fields_when_present(monkeypatch, tmp_path):
    out = tmp_path / "audit.jsonl"
    monkeypatch.setenv("AUDIT_LOG_ENABLED", "true")
    monkeypatch.setenv("AUDIT_LOG_PATH", str(out))

    log_audit_event(
        "morph_detect_completed",
        {
            "status": "ok",
            "decision": {
                "score": 0.81,
                "label": "FRAUDULENT",
                "domain_scores": {"Structural": 0.92},
                "decision_reason": "Structural high-risk override",
                "feature_flags": ["VERY_HIGH_ELA"],
            },
        },
    )

    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["event"] == "morph_detect_completed"
    assert record["payload"]["status"] == "ok"
    assert record["payload"]["score"] == 0.81
    assert record["payload"]["label"] == "FRAUDULENT"
    assert record["payload"]["domain_scores"]["Structural"] == 0.92
