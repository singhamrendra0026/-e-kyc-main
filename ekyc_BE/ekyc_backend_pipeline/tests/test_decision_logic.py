from functions.internal_functions.morph_func import (
    _format_hybrid_breakdown,
    _should_structural_override,
)


def test_structural_override_true_for_very_high_ela():
    assert _should_structural_override(["VERY_HIGH_ELA"]) is True


def test_structural_override_true_for_high_structural_risk():
    assert _should_structural_override(["HIGH_STRUCTURAL_RISK", "OTHER"]) is True


def test_structural_override_false_for_unrelated_flags():
    assert _should_structural_override(["NO_FACE_DETECTED", "LOW_VISUAL_FRAUD_SCORE"]) is False


def test_hybrid_breakdown_contains_domain_rows_and_reason():
    breakdown = _format_hybrid_breakdown(
        domain_scores={
            "Visual": 0.65,
            "Structural": 0.92,
            "Textual": 0.81,
            "Biometric": 0.50,
        },
        feature_flags=["VERY_HIGH_ELA", "INCONSISTENT_TEXT_SPACING"],
        decision_reason="Structural high-risk override",
    )

    assert "Analysis Breakdown:" in breakdown
    assert "Visual Analysis" in breakdown
    assert "Structural Analysis" in breakdown
    assert "Text Layout Analysis" in breakdown
    assert "Biometric Analysis" in breakdown
    assert "Decision Reason: Structural high-risk override" in breakdown
    assert "VERY_HIGH_ELA" in breakdown
