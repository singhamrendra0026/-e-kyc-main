from typed_workflow_policy import (
    evaluate_webcam_liveness,
    policy_liveness_decision,
    validate_typed_images,
)


def test_policy_liveness_decision_defaults_to_review(monkeypatch):
    monkeypatch.setenv("FACE_LIVENESS_FAIL_DECISION", "UNKNOWN")
    assert policy_liveness_decision() == "REVIEW"


def test_evaluate_webcam_liveness_block(monkeypatch):
    monkeypatch.setenv("FACE_REQUIRE_LIVENESS_FOR_WEBCAM", "true")
    monkeypatch.setenv("FACE_LIVENESS_FAIL_DECISION", "REJECT")

    result = evaluate_webcam_liveness(
        {"selfie_source": "webcam_capture", "liveness_passed": False}
    )
    assert result is not None
    assert result["decision"] == "REJECT"
    assert result["reason_code"] == "LIVENESS_REQUIRED_NOT_PASSED"


def test_evaluate_webcam_liveness_allows_non_webcam(monkeypatch):
    monkeypatch.setenv("FACE_REQUIRE_LIVENESS_FOR_WEBCAM", "true")

    result = evaluate_webcam_liveness(
        {"selfie_source": "uploaded_selfie", "liveness_passed": False}
    )
    assert result is None


def test_validate_typed_images_errors_for_missing_payloads():
    assert validate_typed_images("face_match", {"image-id1": "a"})
    assert validate_typed_images("signature_match", {"image-id2": "b"})
    assert validate_typed_images("morph_detect", {})


def test_validate_typed_images_passes_for_valid_payloads():
    assert validate_typed_images("face_match", {"image-id1": "a", "image-id2": "b"}) is None
    assert validate_typed_images("signature_match", {"image-id1": "a", "image-id2": "b"}) is None
    assert validate_typed_images("morph_detect", {"image-id1": "a"}) is None
