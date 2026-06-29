"""Unit tests for config_validator.validate_hybrid_config (Phase 1)."""

import pytest
from pathlib import Path
from functions.internal_functions.tools.config_validator import validate_hybrid_config


# ──────────────────────────────────────────────────────────────
# Weight normalisation
# ──────────────────────────────────────────────────────────────
class TestWeightNormalisation:
    def test_weights_normalised_when_sum_not_one(self, monkeypatch, tmp_path):
        """Equal weights of 1.0 each should be normalised to 0.25 per domain."""
        for key in ("VISUAL", "STRUCTURAL", "TEXTUAL", "BIOMETRIC"):
            monkeypatch.setenv(f"DOC_DOMAIN_WEIGHT_{key}", "1.0")
        config = validate_hybrid_config(tmp_path)
        weights = config["weights"]
        assert abs(sum(weights.values()) - 1.0) < 1e-5
        assert weights["visual"] == pytest.approx(0.25, abs=1e-5)
        assert weights["structural"] == pytest.approx(0.25, abs=1e-5)

    def test_provided_weights_that_sum_to_one_are_unchanged(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DOC_DOMAIN_WEIGHT_VISUAL", "0.50")
        monkeypatch.setenv("DOC_DOMAIN_WEIGHT_STRUCTURAL", "0.30")
        monkeypatch.setenv("DOC_DOMAIN_WEIGHT_TEXTUAL", "0.15")
        monkeypatch.setenv("DOC_DOMAIN_WEIGHT_BIOMETRIC", "0.05")
        config = validate_hybrid_config(tmp_path)
        weights = config["weights"]
        assert abs(sum(weights.values()) - 1.0) < 1e-5
        assert weights["visual"] == pytest.approx(0.50, abs=1e-5)

    def test_weights_revert_to_defaults_when_all_zero(self, monkeypatch, tmp_path):
        for key in ("VISUAL", "STRUCTURAL", "TEXTUAL", "BIOMETRIC"):
            monkeypatch.setenv(f"DOC_DOMAIN_WEIGHT_{key}", "0.0")
        config = validate_hybrid_config(tmp_path)
        weights = config["weights"]
        assert abs(sum(weights.values()) - 1.0) < 1e-5
        assert weights["visual"] == pytest.approx(0.50)


# ──────────────────────────────────────────────────────────────
# Threshold validation
# ──────────────────────────────────────────────────────────────
class TestThresholdValidation:
    def test_lower_equal_upper_reverts_to_defaults(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DOC_HYBRID_INCONCLUSIVE_LOWER", "0.65")
        monkeypatch.setenv("DOC_HYBRID_INCONCLUSIVE_UPPER", "0.65")
        config = validate_hybrid_config(tmp_path)
        assert config["inconclusive_lower"] == pytest.approx(0.45)
        assert config["inconclusive_upper"] == pytest.approx(0.65)

    def test_lower_greater_than_upper_reverts_to_defaults(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DOC_HYBRID_INCONCLUSIVE_LOWER", "0.80")
        monkeypatch.setenv("DOC_HYBRID_INCONCLUSIVE_UPPER", "0.30")
        config = validate_hybrid_config(tmp_path)
        assert config["inconclusive_lower"] < config["inconclusive_upper"]
        assert config["inconclusive_lower"] == pytest.approx(0.45)
        assert config["inconclusive_upper"] == pytest.approx(0.65)

    def test_valid_thresholds_preserved(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DOC_HYBRID_INCONCLUSIVE_LOWER", "0.40")
        monkeypatch.setenv("DOC_HYBRID_INCONCLUSIVE_UPPER", "0.70")
        config = validate_hybrid_config(tmp_path)
        assert config["inconclusive_lower"] == pytest.approx(0.40)
        assert config["inconclusive_upper"] == pytest.approx(0.70)


# ──────────────────────────────────────────────────────────────
# Model file availability
# ──────────────────────────────────────────────────────────────
class TestModelAvailability:
    def test_all_false_when_no_models_dir(self, tmp_path):
        config = validate_hybrid_config(tmp_path)
        assert config["model_availability"] == {
            "svm_structural": False,
            "rf_textual": False,
            "rf_biometric": False,
        }

    def test_all_paths_none_when_missing(self, tmp_path):
        config = validate_hybrid_config(tmp_path)
        for v in config["model_paths"].values():
            assert v is None

    def test_true_when_model_file_present_in_models_dir(self, monkeypatch, tmp_path):
        models_dir = tmp_path / "models"
        models_dir.mkdir()
        (models_dir / "svm_structural.pkl").write_bytes(b"dummy")
        monkeypatch.setenv("DOC_SVM_STRUCTURAL_MODEL", "svm_structural.pkl")
        config = validate_hybrid_config(tmp_path)
        assert config["model_availability"]["svm_structural"] is True
        assert config["model_paths"]["svm_structural"] is not None

    def test_nested_models_dir_also_checked(self, monkeypatch, tmp_path):
        nested = tmp_path / "models" / "models"
        nested.mkdir(parents=True)
        (nested / "rf_textual.pkl").write_bytes(b"dummy")
        monkeypatch.setenv("DOC_RF_TEXTUAL_MODEL", "rf_textual.pkl")
        config = validate_hybrid_config(tmp_path)
        assert config["model_availability"]["rf_textual"] is True


# ──────────────────────────────────────────────────────────────
# Full round-trip
# ──────────────────────────────────────────────────────────────
class TestFullRoundTrip:
    def test_all_expected_top_level_keys_present(self, tmp_path):
        config = validate_hybrid_config(tmp_path)
        required_keys = {
            "hybrid_enabled",
            "weights",
            "inconclusive_lower",
            "inconclusive_upper",
            "structural_high_risk_threshold",
            "textual_high_risk_threshold",
            "biometric_low_quality_threshold",
            "fallback_mode",
            "model_filenames",
            "model_availability",
            "model_paths",
            "log_domain_scores",
            "log_feature_vectors",
        }
        assert required_keys.issubset(config.keys())

    def test_weights_subkeys_present(self, tmp_path):
        config = validate_hybrid_config(tmp_path)
        assert set(config["weights"].keys()) == {"visual", "structural", "textual", "biometric"}

    def test_model_filenames_subkeys_present(self, tmp_path):
        config = validate_hybrid_config(tmp_path)
        assert set(config["model_filenames"].keys()) == {
            "svm_structural", "rf_textual", "rf_biometric"
        }

    def test_default_hybrid_enabled_is_false(self, monkeypatch, tmp_path):
        monkeypatch.delenv("DOC_HYBRID_ENABLED", raising=False)
        config = validate_hybrid_config(tmp_path)
        assert config["hybrid_enabled"] is False

    def test_hybrid_enabled_true_when_set(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DOC_HYBRID_ENABLED", "true")
        config = validate_hybrid_config(tmp_path)
        assert config["hybrid_enabled"] is True

    def test_invalid_fallback_mode_defaults_to_cnn_only(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DOC_HYBRID_FALLBACK_MODE", "unknown_mode")
        config = validate_hybrid_config(tmp_path)
        assert config["fallback_mode"] == "cnn_only"

    def test_valid_fallback_modes_accepted(self, monkeypatch, tmp_path):
        for mode in ("cnn_only", "heuristic", "fail_safe"):
            monkeypatch.setenv("DOC_HYBRID_FALLBACK_MODE", mode)
            config = validate_hybrid_config(tmp_path)
            assert config["fallback_mode"] == mode
