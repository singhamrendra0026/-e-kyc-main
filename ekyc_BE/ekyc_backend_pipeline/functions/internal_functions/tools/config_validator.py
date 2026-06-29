"""
Hybrid Document Fraud Detection — Configuration Validator

Single public function: validate_hybrid_config(base_dir)
Called by ModelManager.initialize() to validate and cache the hybrid feature config.
"""

import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────
# Defaults (used when env var is absent or invalid)
# ──────────────────────────────────────────────────────────────
_DEFAULTS: dict = {
    "hybrid_enabled": False,
    "weight_visual": 0.50,
    "weight_structural": 0.30,
    "weight_textual": 0.15,
    "weight_biometric": 0.05,
    "inconclusive_lower": 0.45,
    "inconclusive_upper": 0.65,
    "structural_high_risk_threshold": 0.90,
    "textual_high_risk_threshold": 0.85,
    "biometric_low_quality_threshold": 0.20,
    "fallback_mode": "cnn_only",
    "svm_structural_model": "svm_structural.pkl",
    "rf_textual_model": "rf_textual.pkl",
    "rf_biometric_model": "rf_biometric.pkl",
    "log_domain_scores": True,
    "log_feature_vectors": False,
}

_VALID_FALLBACK_MODES = {"cnn_only", "heuristic", "fail_safe"}


# ──────────────────────────────────────────────────────────────
# Internal env-reading helpers (same pattern as server.py)
# ──────────────────────────────────────────────────────────────
def _env_float(name: str, default: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
    raw = os.getenv(name, "").strip()
    try:
        value = float(raw) if raw else default
    except Exception:
        value = default
    return max(min_value, min(max_value, value))


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("true", "1", "yes")


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name, "").strip()
    return raw if raw else default


# ──────────────────────────────────────────────────────────────
# Model file resolution
# ──────────────────────────────────────────────────────────────
def _candidate_model_dirs(base_dir: Path) -> list:
    """Ordered candidate directories for ML assets (mirrors model_manager logic)."""
    return [
        base_dir / "models",
        base_dir / "models" / "models",
    ]


def _find_model_file(filename: str, base_dir: Path) -> tuple:
    """Return (exists: bool, resolved_path: str | None) for a model filename."""
    for candidate in _candidate_model_dirs(base_dir):
        path = candidate / filename
        if path.is_file():
            return True, str(path)
    return False, None


# ──────────────────────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────────────────────
def validate_hybrid_config(base_dir: Path) -> dict:
    """
    Validate and return the hybrid document fraud detection configuration.

    Reads DOC_HYBRID_* / DOC_DOMAIN_WEIGHT_* environment variables and applies:
      - Weight normalisation if weights do not sum to 1.0
      - Threshold ordering enforcement (LOWER < UPPER; reverts to defaults on violation)
      - Fallback-mode whitelist check
      - Model-file existence check (INFO if absent pre-training, WARNING if hybrid enabled)

    Args:
        base_dir: Root directory of the application (parent of the ``models/`` folder).

    Returns:
        A fully validated configuration dictionary consumed by HybridDocumentFraudAnalyzer.
    """
    hybrid_enabled = _env_bool("DOC_HYBRID_ENABLED", _DEFAULTS["hybrid_enabled"])

    # ── Domain weights ──────────────────────────────────────
    w_visual = _env_float("DOC_DOMAIN_WEIGHT_VISUAL", _DEFAULTS["weight_visual"])
    w_structural = _env_float("DOC_DOMAIN_WEIGHT_STRUCTURAL", _DEFAULTS["weight_structural"])
    w_textual = _env_float("DOC_DOMAIN_WEIGHT_TEXTUAL", _DEFAULTS["weight_textual"])
    w_biometric = _env_float("DOC_DOMAIN_WEIGHT_BIOMETRIC", _DEFAULTS["weight_biometric"])

    total = w_visual + w_structural + w_textual + w_biometric
    if abs(total - 1.0) > 1e-6:
        if total > 0:
            logger.info(
                "DOC_DOMAIN_WEIGHT_* sum to %.4f != 1.0 — normalising automatically", total
            )
            w_visual /= total
            w_structural /= total
            w_textual /= total
            w_biometric /= total
        else:
            logger.warning("DOC_DOMAIN_WEIGHT_* all zero — reverting to defaults")
            w_visual = _DEFAULTS["weight_visual"]
            w_structural = _DEFAULTS["weight_structural"]
            w_textual = _DEFAULTS["weight_textual"]
            w_biometric = _DEFAULTS["weight_biometric"]

    # ── Decision thresholds ─────────────────────────────────
    inconclusive_lower = _env_float(
        "DOC_HYBRID_INCONCLUSIVE_LOWER", _DEFAULTS["inconclusive_lower"]
    )
    inconclusive_upper = _env_float(
        "DOC_HYBRID_INCONCLUSIVE_UPPER", _DEFAULTS["inconclusive_upper"]
    )

    if inconclusive_lower >= inconclusive_upper:
        logger.warning(
            "DOC_HYBRID_INCONCLUSIVE_LOWER (%.2f) >= DOC_HYBRID_INCONCLUSIVE_UPPER (%.2f) — "
            "reverting both to defaults (%.2f, %.2f)",
            inconclusive_lower,
            inconclusive_upper,
            _DEFAULTS["inconclusive_lower"],
            _DEFAULTS["inconclusive_upper"],
        )
        inconclusive_lower = _DEFAULTS["inconclusive_lower"]
        inconclusive_upper = _DEFAULTS["inconclusive_upper"]

    structural_hr = _env_float(
        "DOC_STRUCTURAL_HIGH_RISK_THRESHOLD", _DEFAULTS["structural_high_risk_threshold"]
    )
    textual_hr = _env_float(
        "DOC_TEXTUAL_HIGH_RISK_THRESHOLD", _DEFAULTS["textual_high_risk_threshold"]
    )
    biometric_lq = _env_float(
        "DOC_BIOMETRIC_LOW_QUALITY_THRESHOLD", _DEFAULTS["biometric_low_quality_threshold"]
    )

    # ── Fallback mode ───────────────────────────────────────
    fallback_mode = _env_str("DOC_HYBRID_FALLBACK_MODE", _DEFAULTS["fallback_mode"])
    if fallback_mode not in _VALID_FALLBACK_MODES:
        logger.warning(
            "DOC_HYBRID_FALLBACK_MODE '%s' unrecognised — defaulting to 'cnn_only'",
            fallback_mode,
        )
        fallback_mode = "cnn_only"

    # ── Model filenames ─────────────────────────────────────
    svm_structural_fname = _env_str(
        "DOC_SVM_STRUCTURAL_MODEL", _DEFAULTS["svm_structural_model"]
    )
    rf_textual_fname = _env_str("DOC_RF_TEXTUAL_MODEL", _DEFAULTS["rf_textual_model"])
    rf_biometric_fname = _env_str("DOC_RF_BIOMETRIC_MODEL", _DEFAULTS["rf_biometric_model"])

    log_domain_scores = _env_bool(
        "DOC_HYBRID_LOG_DOMAIN_SCORES", _DEFAULTS["log_domain_scores"]
    )
    log_feature_vectors = _env_bool(
        "DOC_HYBRID_LOG_FEATURE_VECTORS", _DEFAULTS["log_feature_vectors"]
    )

    # ── Model file availability ─────────────────────────────
    model_availability: dict = {}
    model_paths: dict = {}

    for key, filename in [
        ("svm_structural", svm_structural_fname),
        ("rf_textual", rf_textual_fname),
        ("rf_biometric", rf_biometric_fname),
    ]:
        found, resolved = _find_model_file(filename, base_dir)
        model_availability[key] = found
        model_paths[key] = resolved
        if not found:
            if hybrid_enabled:
                logger.warning(
                    "DOC_HYBRID_ENABLED=true but '%s' not found — "
                    "domain will use heuristic fallback",
                    filename,
                )
            else:
                logger.info(
                    "Domain model '%s' not found (expected before Phase 6 training)", filename
                )

    config = {
        "hybrid_enabled": hybrid_enabled,
        "weights": {
            "visual": round(w_visual, 6),
            "structural": round(w_structural, 6),
            "textual": round(w_textual, 6),
            "biometric": round(w_biometric, 6),
        },
        "inconclusive_lower": inconclusive_lower,
        "inconclusive_upper": inconclusive_upper,
        "structural_high_risk_threshold": structural_hr,
        "textual_high_risk_threshold": textual_hr,
        "biometric_low_quality_threshold": biometric_lq,
        "fallback_mode": fallback_mode,
        "model_filenames": {
            "svm_structural": svm_structural_fname,
            "rf_textual": rf_textual_fname,
            "rf_biometric": rf_biometric_fname,
        },
        "model_availability": model_availability,
        "model_paths": model_paths,
        "log_domain_scores": log_domain_scores,
        "log_feature_vectors": log_feature_vectors,
    }

    logger.info(
        "Hybrid fraud config loaded: enabled=%s | weights=V%.2f/S%.2f/T%.2f/B%.2f | "
        "thresholds=[%.2f, %.2f) | models=%s",
        hybrid_enabled,
        w_visual,
        w_structural,
        w_textual,
        w_biometric,
        inconclusive_lower,
        inconclusive_upper,
        model_availability,
    )

    return config
