from functions.internal_functions.face_policy import face_decision


def test_face_decision_approve(monkeypatch):
    monkeypatch.setenv("FACE_MATCH_THRESHOLD", "0.70")
    monkeypatch.setenv("FACE_REVIEW_MARGIN", "0.05")

    decision, reason, *_ = face_decision(88.0)
    assert decision == "APPROVE"
    assert reason == "FACE_MATCH_APPROVED"


def test_face_decision_review_borderline(monkeypatch):
    monkeypatch.setenv("FACE_MATCH_THRESHOLD", "0.70")
    monkeypatch.setenv("FACE_REVIEW_MARGIN", "0.05")

    decision, reason, *_ = face_decision(71.0)
    assert decision == "REVIEW"
    assert reason == "FACE_SCORE_BORDERLINE"


def test_face_decision_reject(monkeypatch):
    monkeypatch.setenv("FACE_MATCH_THRESHOLD", "0.70")
    monkeypatch.setenv("FACE_REVIEW_MARGIN", "0.05")

    decision, reason, *_ = face_decision(52.0)
    assert decision == "REJECT"
    assert reason == "FACE_MATCH_REJECTED"
