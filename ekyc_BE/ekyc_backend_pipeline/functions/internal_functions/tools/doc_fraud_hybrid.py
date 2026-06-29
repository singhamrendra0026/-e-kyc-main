"""
Hybrid document fraud analyzer.

This module implements a multi-domain fraud scoring pipeline:
- Visual domain (existing CNN)
- Structural domain (ELA + sharpness + noise)
- Textual domain (text layout consistency)
- Biometric domain (face quality and consistency)

Design goals:
- Never raise from the per-domain analyze flow
- Gracefully degrade when optional classifiers are missing
- Preserve backward-compatible top-level output keys
"""

from __future__ import annotations

import io
import math
import os
import pickle
import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np
from PIL import Image


logger = logging.getLogger(__name__)


# Decision labels
LABEL_AUTHENTIC = "AUTHENTIC"
LABEL_INCONCLUSIVE = "INCONCLUSIVE"
LABEL_FRAUDULENT = "FRAUDULENT"


# Domain names used across output payloads
DOMAIN_VISUAL = "Visual"
DOMAIN_STRUCTURAL = "Structural"
DOMAIN_TEXTUAL = "Textual"
DOMAIN_BIOMETRIC = "Biometric"


# Constants for per-domain heuristics
_EPS = 1e-8
_DEFAULT_THRESHOLD = 0.65
_DEFAULT_LOWER = 0.45


def _clip01(value: float) -> float:
    return float(max(0.0, min(1.0, value)))


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
        if math.isnan(out) or math.isinf(out):
            return default
        return out
    except Exception:
        return default


def _image_ok(image_array: np.ndarray) -> bool:
    return isinstance(image_array, np.ndarray) and image_array.ndim == 3 and image_array.shape[2] in (3, 4)


def _to_gray(image_array: np.ndarray) -> np.ndarray:
    if image_array.shape[2] == 4:
        image_array = cv2.cvtColor(image_array, cv2.COLOR_BGRA2BGR)
    return cv2.cvtColor(image_array, cv2.COLOR_BGR2GRAY)


@dataclass
class DomainResult:
    """Result payload produced by each domain extractor."""

    domain_name: str
    score: float
    confidence: float
    features: dict[str, float] = field(default_factory=dict)
    feature_flags: list[str] = field(default_factory=list)
    execution_time_ms: float = 0.0
    error: str | None = None
    success: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain_name": self.domain_name,
            "score": _clip01(self.score),
            "confidence": _clip01(self.confidence),
            "features": self.features,
            "feature_flags": list(self.feature_flags),
            "execution_time_ms": max(0.0, float(self.execution_time_ms)),
            "error": self.error,
            "success": bool(self.success),
        }

    def is_high_risk(self, threshold: float = 0.75) -> bool:
        return self.success and _safe_float(self.score) >= threshold

    def get_explanation(self) -> str:
        if not self.success:
            return f"{self.domain_name}: unavailable ({self.error or 'unknown error'})"
        if self.score >= 0.75:
            level = "high risk"
        elif self.score >= 0.50:
            level = "moderate risk"
        else:
            level = "low risk"
        return f"{self.domain_name}: {level} (score={self.score:.3f}, confidence={self.confidence:.3f})"


class DomainExtractor(ABC):
    """Base class for all fraud analysis domains."""

    def __init__(self, name: str, weight: float, model: Any = None):
        self.name = name
        self.weight = _clip01(weight)
        self.model = model
        self._available = True

    @property
    def available(self) -> bool:
        return self._available

    @abstractmethod
    def extract_features(self, image_array: np.ndarray) -> Any:
        raise NotImplementedError

    @abstractmethod
    def predict(self, features: Any) -> float:
        raise NotImplementedError

    def _generate_flags(self, features: dict[str, float], score: float) -> list[str]:
        return []

    def _calculate_confidence(self, features: dict[str, float], score: float) -> float:
        # Default confidence centers around distance from uncertainty (0.5)
        return _clip01(0.55 + 0.7 * abs(score - 0.5))

    def analyze(self, image_array: np.ndarray) -> DomainResult:
        start = time.perf_counter()
        if not self.available:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return DomainResult(
                domain_name=self.name,
                score=0.5,
                confidence=0.0,
                features={},
                feature_flags=[],
                execution_time_ms=elapsed_ms,
                error="domain_unavailable",
                success=False,
            )

        try:
            features = self.extract_features(image_array)
            score = _clip01(self.predict(features))
            feature_dict = features if isinstance(features, dict) else {}
            flags = self._generate_flags(feature_dict, score)
            confidence = _clip01(self._calculate_confidence(feature_dict, score))
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return DomainResult(
                domain_name=self.name,
                score=score,
                confidence=confidence,
                features=feature_dict,
                feature_flags=flags,
                execution_time_ms=elapsed_ms,
                error=None,
                success=True,
            )
        except Exception as exc:
            logger.exception("%s domain analysis failed", self.name)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            return DomainResult(
                domain_name=self.name,
                score=0.5,
                confidence=0.0,
                features={},
                feature_flags=[],
                execution_time_ms=elapsed_ms,
                error=str(exc),
                success=False,
            )


class VisualDomainExtractor(DomainExtractor):
    """Visual domain built on top of the existing morph CNN model."""

    def __init__(self, model_manager: Any, weight: float):
        model = None
        self.img_size = (1024, 500)
        try:
            model = model_manager.get_morph_model()
            self.img_size = tuple(model_manager.get_morph_img_size())
        except Exception:
            model = None

        super().__init__(DOMAIN_VISUAL, weight, model=model)
        self._available = self.model is not None

    def extract_features(self, image_array: np.ndarray) -> dict[str, Any]:
        if not _image_ok(image_array):
            raise ValueError("invalid_image_array")

        rgb = cv2.cvtColor(image_array, cv2.COLOR_BGR2RGB)
        resized = cv2.resize(rgb, self.img_size)
        preprocessed = resized.astype("float32")
        preprocessed = np.expand_dims(preprocessed, axis=0)

        return {
            "preprocessed": preprocessed,
            "mean_intensity": float(np.mean(resized)),
            "std_intensity": float(np.std(resized)),
        }

    def predict(self, features: dict[str, Any]) -> float:
        arr = features["preprocessed"]
        pred = self.model.predict(arr, verbose=0)
        score = _safe_float(np.squeeze(pred), default=0.5)
        return _clip01(score)

    def _calculate_confidence(self, features: dict[str, float], score: float) -> float:
        conf = 1.0 - (2.0 * abs(score - 0.5)) + 0.1
        return max(0.5, min(1.0, conf))

    def _generate_flags(self, features: dict[str, float], score: float) -> list[str]:
        flags: list[str] = []
        if score > 0.90:
            flags.append("VERY_HIGH_VISUAL_FRAUD_SCORE")
        elif score > 0.70:
            flags.append("HIGH_VISUAL_FRAUD_SCORE")
        elif score > 0.50:
            flags.append("MODERATE_VISUAL_FRAUD_SCORE")
        elif score < 0.30:
            flags.append("LOW_VISUAL_FRAUD_SCORE")
        return flags


class StructuralDomainExtractor(DomainExtractor):
    """Structural domain using ELA/artifact/texture consistency features."""

    def __init__(self, model_manager: Any, config: dict[str, Any], weight: float):
        model = None
        try:
            model = model_manager.get_structural_svm()
        except Exception:
            model = None

        model_path = (
            config.get("model_paths", {}).get("svm_structural")
            if isinstance(config, dict)
            else None
        )
        if model is None and model_path and os.path.exists(model_path):
            try:
                with open(model_path, "rb") as f:
                    model = pickle.load(f)
            except Exception:
                logger.warning("Failed to load structural SVM from %s; using heuristics", model_path)
                model = None

        super().__init__(DOMAIN_STRUCTURAL, weight, model=model)
        self._available = True

    @staticmethod
    def _block_stats(gray: np.ndarray, block: int = 16) -> tuple[list[float], int]:
        h, w = gray.shape
        variances: list[float] = []
        count = 0
        for y in range(0, h - block + 1, block):
            for x in range(0, w - block + 1, block):
                patch = gray[y : y + block, x : x + block]
                if patch.size == 0:
                    continue
                variances.append(float(np.var(patch)))
                count += 1
        return variances, count

    def extract_features(self, image_array: np.ndarray) -> dict[str, float]:
        if not _image_ok(image_array):
            raise ValueError("invalid_image_array")

        rgb = cv2.cvtColor(image_array, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)

        buf = io.BytesIO()
        pil_img.save(buf, format="JPEG", quality=90)
        buf.seek(0)
        recompressed = Image.open(buf).convert("RGB")

        orig_arr = np.asarray(pil_img, dtype=np.float32)
        rec_arr = np.asarray(recompressed, dtype=np.float32)
        ela = np.abs(orig_arr - rec_arr)
        ela_gray = cv2.cvtColor(ela.astype(np.uint8), cv2.COLOR_RGB2GRAY)

        ela_mean = float(np.mean(ela_gray))
        ela_max = float(np.max(ela_gray))
        ela_std = float(np.std(ela_gray))
        ela_p95 = float(np.percentile(ela_gray, 95))
        ela_vars, ela_blocks = self._block_stats(ela_gray)
        ela_block_variance = float(np.var(ela_vars)) if ela_vars else 0.0
        ela_high_blocks = int(sum(v > 120.0 for v in ela_vars))

        gray = _to_gray(image_array)

        lap = cv2.Laplacian(gray, cv2.CV_64F)
        sharp_global = float(np.var(lap))
        sharp_vars, _ = self._block_stats(np.abs(lap).astype(np.uint8))
        sharp_mean = float(np.mean(sharp_vars)) if sharp_vars else 0.0
        sharp_std = float(np.std(sharp_vars)) if sharp_vars else 0.0
        sharp_range = float((max(sharp_vars) - min(sharp_vars)) if sharp_vars else 0.0)
        sharp_cv = float(sharp_std / (sharp_mean + _EPS))
        sharp_outliers = int(sum(v > (sharp_mean + 2.0 * sharp_std) for v in sharp_vars)) if sharp_vars else 0

        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        noise = cv2.subtract(gray, blur)
        noise_std = float(np.std(noise))
        noise_vars, _ = self._block_stats(noise)
        noise_block_variance = float(np.var(noise_vars)) if noise_vars else 0.0
        smooth_block_count = int(sum(v < 5.0 for v in noise_vars)) if noise_vars else 0

        return {
            "ela_mean": ela_mean,
            "ela_max": ela_max,
            "ela_std": ela_std,
            "ela_p95": ela_p95,
            "ela_block_variance": ela_block_variance,
            "ela_high_block_count": float(ela_high_blocks),
            "ela_block_count": float(ela_blocks),
            "sharpness_global_var": sharp_global,
            "sharpness_block_mean": sharp_mean,
            "sharpness_block_std": sharp_std,
            "sharpness_range": sharp_range,
            "sharpness_cv": sharp_cv,
            "sharpness_outlier_count": float(sharp_outliers),
            "noise_std": noise_std,
            "noise_block_variance": noise_block_variance,
            "smooth_block_count": float(smooth_block_count),
        }

    def _predict_heuristic(self, features: dict[str, float]) -> float:
        score = 0.0
        score += min(0.25, features.get("ela_mean", 0.0) / 120.0)
        score += min(0.20, features.get("ela_std", 0.0) / 100.0)
        score += min(0.20, features.get("sharpness_cv", 0.0) / 2.0)
        score += min(0.20, features.get("noise_block_variance", 0.0) / 150.0)
        score += min(0.15, features.get("smooth_block_count", 0.0) / 60.0)
        return _clip01(score)

    def predict(self, features: dict[str, float]) -> float:
        if self.model is not None and hasattr(self.model, "predict_proba"):
            vector = np.array(
                [
                    [
                        features.get("ela_mean", 0.0),
                        features.get("ela_max", 0.0),
                        features.get("ela_std", 0.0),
                        features.get("ela_block_variance", 0.0),
                        features.get("sharpness_cv", 0.0),
                        features.get("sharpness_range", 0.0),
                        features.get("noise_block_variance", 0.0),
                        features.get("smooth_block_count", 0.0),
                    ]
                ],
                dtype=np.float32,
            )
            probs = self.model.predict_proba(vector)
            if isinstance(probs, np.ndarray) and probs.ndim == 2 and probs.shape[1] >= 2:
                return _clip01(_safe_float(probs[0][1], default=0.5))
        return self._predict_heuristic(features)

    def _generate_flags(self, features: dict[str, float], score: float) -> list[str]:
        flags: list[str] = []
        if features.get("ela_mean", 0.0) > 30.0:
            flags.append("VERY_HIGH_ELA")
        elif features.get("ela_mean", 0.0) > 15.0:
            flags.append("HIGH_ELA")
        if features.get("ela_max", 0.0) > 100.0:
            flags.append("STRONG_LOCALIZED_ARTIFACT")
        if features.get("sharpness_cv", 0.0) > 0.6:
            flags.append("INCONSISTENT_SHARPNESS")
        if features.get("noise_block_variance", 0.0) > 30.0:
            flags.append("INCONSISTENT_NOISE")
        if features.get("smooth_block_count", 0.0) > 10.0:
            flags.append("SUSPICIOUS_SMOOTH_REGIONS")
        if score >= 0.85:
            flags.append("HIGH_STRUCTURAL_RISK")
        return flags


class TextualDomainExtractor(DomainExtractor):
    """Textual domain that measures text layout regularity and background consistency."""

    def __init__(self, model_manager: Any, config: dict[str, Any], weight: float):
        model = None
        try:
            model = model_manager.get_textual_rf()
        except Exception:
            model = None

        model_path = (
            config.get("model_paths", {}).get("rf_textual")
            if isinstance(config, dict)
            else None
        )
        if model is None and model_path and os.path.exists(model_path):
            try:
                with open(model_path, "rb") as f:
                    model = pickle.load(f)
            except Exception:
                logger.warning("Failed to load textual RF from %s; using heuristics", model_path)
                model = None
        super().__init__(DOMAIN_TEXTUAL, weight, model=model)
        self._available = True

    @staticmethod
    def _detect_text_regions(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
        thr = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,
            11,
            2,
        )
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        opened = cv2.morphologyEx(thr, cv2.MORPH_OPEN, kernel)
        cleaned = cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel)

        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
        h, w = gray.shape
        img_area = float(h * w)
        regions: list[tuple[int, int, int, int]] = []
        for idx in range(1, num_labels):
            x, y, rw, rh, area = stats[idx]
            if area < 50 or area > 0.5 * img_area:
                continue
            if rw <= 5 or rh <= 5:
                continue
            aspect = rw / float(rh + _EPS)
            if not (0.1 <= aspect <= 10.0):
                continue
            regions.append((int(x), int(y), int(rw), int(rh)))
        return regions

    def extract_features(self, image_array: np.ndarray) -> dict[str, float]:
        if not _image_ok(image_array):
            raise ValueError("invalid_image_array")
        gray = _to_gray(image_array)
        h, w = gray.shape
        img_area = float(h * w)

        regions = self._detect_text_regions(gray)
        if not regions:
            return {
                "global_text_density": 0.0,
                "text_density_cv": 0.0,
                "spacing_cv": 0.0,
                "horizontal_spacing_cv": 0.0,
                "vertical_spacing_cv": 0.0,
                "block_area_cv": 0.0,
                "alignment_score": 0.0,
                "mean_background_std": 0.0,
                "text_block_count": 0.0,
                "anomalous_cells_count": 0.0,
                "anomalous_pair_count": 0.0,
            }

        areas = [rw * rh for _, _, rw, rh in regions]
        total_text_area = float(sum(areas))
        global_density = total_text_area / (img_area + _EPS)

        # 4x4 grid density metrics
        gx, gy = 4, 4
        cell_w = max(1, w // gx)
        cell_h = max(1, h // gy)
        cell_densities: list[float] = []
        for yi in range(gy):
            for xi in range(gx):
                x0, y0 = xi * cell_w, yi * cell_h
                x1 = w if xi == gx - 1 else (xi + 1) * cell_w
                y1 = h if yi == gy - 1 else (yi + 1) * cell_h
                c_area = float((x1 - x0) * (y1 - y0))
                overlap = 0.0
                for rx, ry, rw, rh in regions:
                    ix0 = max(x0, rx)
                    iy0 = max(y0, ry)
                    ix1 = min(x1, rx + rw)
                    iy1 = min(y1, ry + rh)
                    if ix1 > ix0 and iy1 > iy0:
                        overlap += float((ix1 - ix0) * (iy1 - iy0))
                cell_densities.append(overlap / (c_area + _EPS))

        density_mean = float(np.mean(cell_densities))
        density_std = float(np.std(cell_densities))
        density_cv = density_std / (density_mean + _EPS)
        anomalous_cells = int(sum(abs(d - density_mean) > 2.0 * density_std for d in cell_densities))

        centers = [(x + rw / 2.0, y + rh / 2.0) for x, y, rw, rh in regions]
        h_dists: list[float] = []
        v_dists: list[float] = []
        all_dists: list[float] = []
        for i in range(len(centers)):
            for j in range(i + 1, len(centers)):
                dx = abs(centers[i][0] - centers[j][0])
                dy = abs(centers[i][1] - centers[j][1])
                dist = math.sqrt(dx * dx + dy * dy)
                if dist <= max(w, h) * 0.25:
                    all_dists.append(dist)
                    if dx >= dy:
                        h_dists.append(dx)
                    else:
                        v_dists.append(dy)

        spacing_cv = float(np.std(all_dists) / (np.mean(all_dists) + _EPS)) if all_dists else 0.0
        h_cv = float(np.std(h_dists) / (np.mean(h_dists) + _EPS)) if h_dists else 0.0
        v_cv = float(np.std(v_dists) / (np.mean(v_dists) + _EPS)) if v_dists else 0.0

        area_mean = float(np.mean(areas))
        area_cv = float(np.std(areas) / (area_mean + _EPS))
        aspect_ratios = [rw / float(rh + _EPS) for _, _, rw, rh in regions]
        _aspect_std = float(np.std(aspect_ratios))

        aligned_pairs = 0
        total_pairs = 0
        for i in range(len(centers)):
            for j in range(i + 1, len(centers)):
                total_pairs += 1
                if abs(centers[i][1] - centers[j][1]) < 8.0:
                    aligned_pairs += 1
        alignment_score = float(aligned_pairs / (total_pairs + _EPS))

        bg_stds: list[float] = []
        for x, y, rw, rh in regions:
            pad = 5
            x0 = max(0, x - pad)
            y0 = max(0, y - pad)
            x1 = min(w, x + rw + pad)
            y1 = min(h, y + rh + pad)
            roi = gray[y0:y1, x0:x1]
            if roi.size > 0:
                bg_stds.append(float(np.std(roi)))
        mean_bg_std = float(np.mean(bg_stds)) if bg_stds else 0.0

        anomalous_pair_count = int(
            sum(d > (np.mean(all_dists) + 2.0 * np.std(all_dists)) for d in all_dists)
        ) if all_dists else 0

        return {
            "global_text_density": global_density,
            "text_density_cv": density_cv,
            "spacing_cv": spacing_cv,
            "horizontal_spacing_cv": h_cv,
            "vertical_spacing_cv": v_cv,
            "block_area_cv": area_cv,
            "alignment_score": alignment_score,
            "mean_background_std": mean_bg_std,
            "text_block_count": float(len(regions)),
            "anomalous_cells_count": float(anomalous_cells),
            "anomalous_pair_count": float(anomalous_pair_count),
        }

    def _predict_heuristic(self, features: dict[str, float]) -> float:
        if int(features.get("text_block_count", 0.0)) == 0:
            return 0.5
        score = 0.0
        score += min(0.20, features.get("text_density_cv", 0.0) / 3.0)
        score += min(0.20, features.get("spacing_cv", 0.0) / 2.0)
        score += min(0.20, features.get("horizontal_spacing_cv", 0.0) / 2.0)
        score += min(0.20, features.get("block_area_cv", 0.0) / 2.0)
        score += min(0.20, max(0.0, 1.0 - features.get("alignment_score", 0.0)))
        return _clip01(score)

    def predict(self, features: dict[str, float]) -> float:
        if int(features.get("text_block_count", 0.0)) == 0:
            return 0.5
        if self.model is not None and hasattr(self.model, "predict_proba"):
            vector = np.array(
                [
                    [
                        features.get("global_text_density", 0.0),
                        features.get("text_density_cv", 0.0),
                        features.get("spacing_cv", 0.0),
                        features.get("horizontal_spacing_cv", 0.0),
                        features.get("block_area_cv", 0.0),
                        features.get("alignment_score", 0.0),
                        features.get("mean_background_std", 0.0),
                        features.get("text_block_count", 0.0),
                    ]
                ],
                dtype=np.float32,
            )
            probs = self.model.predict_proba(vector)
            if isinstance(probs, np.ndarray) and probs.ndim == 2 and probs.shape[1] >= 2:
                return _clip01(_safe_float(probs[0][1], default=0.5))
        return self._predict_heuristic(features)

    def _generate_flags(self, features: dict[str, float], score: float) -> list[str]:
        flags: list[str] = []
        if features.get("text_block_count", 0.0) < 3:
            flags.append("VERY_FEW_TEXT_BLOCKS")
        if features.get("spacing_cv", 0.0) > 0.7:
            flags.append("INCONSISTENT_TEXT_SPACING")
        if features.get("horizontal_spacing_cv", 0.0) > 0.8:
            flags.append("IRREGULAR_HORIZONTAL_SPACING")
        if features.get("block_area_cv", 0.0) > 1.0:
            flags.append("INCONSISTENT_TEXT_BLOCK_SIZES")
        if features.get("alignment_score", 0.0) < 0.5:
            flags.append("POOR_TEXT_ALIGNMENT")
        if features.get("mean_background_std", 0.0) > 30.0:
            flags.append("NOISY_TEXT_BACKGROUND")
        if score >= 0.85:
            flags.append("HIGH_TEXTUAL_RISK")
        return flags


class BiometricDomainExtractor(DomainExtractor):
    """Biometric domain based on face detection and face quality metrics."""

    def __init__(self, model_manager: Any, config: dict[str, Any], weight: float):
        yolo_model = None
        try:
            yolo_model = model_manager.get_yolo_face_model()
        except Exception:
            yolo_model = None

        super().__init__(DOMAIN_BIOMETRIC, weight, model=yolo_model)
        self.rf_model = None
        try:
            self.rf_model = model_manager.get_biometric_rf()
        except Exception:
            self.rf_model = None

        model_path = (
            config.get("model_paths", {}).get("rf_biometric")
            if isinstance(config, dict)
            else None
        )
        if self.rf_model is None and model_path and os.path.exists(model_path):
            try:
                with open(model_path, "rb") as f:
                    self.rf_model = pickle.load(f)
            except Exception:
                logger.warning("Failed to load biometric RF from %s; using heuristics", model_path)
                self.rf_model = None

        self._available = self.model is not None

    def _get_best_face(self, image_array: np.ndarray) -> tuple[np.ndarray | None, list[float] | None]:
        preds = self.model(image_array)
        best_box = None
        best_area = 0.0
        if not preds:
            return None, None
        first = preds[0]
        boxes = getattr(first, "boxes", None)
        if boxes is None:
            return None, None

        xyxy = getattr(boxes, "xyxy", None)
        conf = getattr(boxes, "conf", None)
        if xyxy is None:
            return None, None
        xyxy_arr = xyxy.cpu().numpy() if hasattr(xyxy, "cpu") else np.array(xyxy)
        conf_arr = conf.cpu().numpy() if hasattr(conf, "cpu") else np.array(conf) if conf is not None else np.ones((len(xyxy_arr),), dtype=np.float32)

        h, w, _ = image_array.shape
        for i, box in enumerate(xyxy_arr):
            c = float(conf_arr[i]) if i < len(conf_arr) else 1.0
            if c < 0.5:
                continue
            x1, y1, x2, y2 = [int(v) for v in box[:4]]
            x1 = max(0, min(w - 1, x1))
            y1 = max(0, min(h - 1, y1))
            x2 = max(0, min(w, x2))
            y2 = max(0, min(h, y2))
            if x2 <= x1 or y2 <= y1:
                continue
            area = float((x2 - x1) * (y2 - y1))
            if area > best_area:
                best_area = area
                best_box = [float(x1), float(y1), float(x2), float(y2)]
        if best_box is None:
            return None, None
        x1, y1, x2, y2 = [int(v) for v in best_box]
        return image_array[y1:y2, x1:x2], best_box

    def extract_features(self, image_array: np.ndarray) -> dict[str, float]:
        if not _image_ok(image_array):
            raise ValueError("invalid_image_array")

        face, box = self._get_best_face(image_array)
        if face is None or box is None or face.size == 0:
            return {
                "face_detected": 0.0,
                "resolution_score": 0.0,
                "sharpness_score": 0.0,
                "mean_brightness": 0.0,
                "lighting_asymmetry": 0.0,
                "mean_saturation": 0.0,
                "overexposure_ratio": 0.0,
                "underexposure_ratio": 0.0,
                "is_grayscale": 0.0,
                "color_cast_score": 0.0,
            }

        face_h, face_w = face.shape[:2]
        face_area = float(face_h * face_w)
        expected_area = 200.0 * 250.0
        resolution_score = min(1.0, face_area / expected_area)

        gray = _to_gray(face)
        sharp_var = float(np.var(cv2.Laplacian(gray, cv2.CV_64F)))
        sharpness_score = min(1.0, sharp_var / 500.0)

        mean_brightness = float(np.mean(gray))
        over = float(np.mean(gray > 240))
        under = float(np.mean(gray < 15))

        mid = gray.shape[1] // 2
        left = gray[:, :mid] if mid > 0 else gray
        right = gray[:, mid:] if mid > 0 else gray
        asymmetry = abs(float(np.mean(left)) - float(np.mean(right)))

        hsv = cv2.cvtColor(face, cv2.COLOR_BGR2HSV)
        mean_sat = float(np.mean(hsv[:, :, 1]))
        is_grayscale = 1.0 if mean_sat < 20.0 else 0.0

        lab = cv2.cvtColor(face, cv2.COLOR_BGR2LAB)
        a_mean = float(np.mean(lab[:, :, 1]))
        b_mean = float(np.mean(lab[:, :, 2]))
        color_cast_score = min(1.0, (abs(a_mean - 128.0) + abs(b_mean - 128.0)) / 100.0)

        return {
            "face_detected": 1.0,
            "resolution_score": resolution_score,
            "sharpness_score": sharpness_score,
            "mean_brightness": mean_brightness,
            "lighting_asymmetry": asymmetry,
            "mean_saturation": mean_sat,
            "overexposure_ratio": over,
            "underexposure_ratio": under,
            "is_grayscale": is_grayscale,
            "color_cast_score": color_cast_score,
        }

    def _predict_heuristic(self, features: dict[str, float]) -> float:
        if features.get("face_detected", 0.0) < 0.5:
            return 0.5
        score = 0.0
        score += min(0.30, max(0.0, 1.0 - features.get("resolution_score", 0.0)))
        score += min(0.25, max(0.0, 1.0 - features.get("sharpness_score", 0.0)))
        score += min(0.15, features.get("overexposure_ratio", 0.0) * 2.0)
        score += min(0.15, features.get("underexposure_ratio", 0.0) * 2.0)
        score += min(0.15, features.get("lighting_asymmetry", 0.0) / 80.0)
        return _clip01(score)

    def predict(self, features: dict[str, float]) -> float:
        if features.get("face_detected", 0.0) < 0.5:
            return 0.5
        if self.rf_model is not None and hasattr(self.rf_model, "predict_proba"):
            vector = np.array(
                [
                    [
                        features.get("face_detected", 0.0),
                        features.get("resolution_score", 0.0),
                        features.get("sharpness_score", 0.0),
                        features.get("mean_brightness", 0.0),
                        features.get("lighting_asymmetry", 0.0),
                        features.get("mean_saturation", 0.0),
                        features.get("overexposure_ratio", 0.0),
                    ]
                ],
                dtype=np.float32,
            )
            probs = self.rf_model.predict_proba(vector)
            if isinstance(probs, np.ndarray) and probs.ndim == 2 and probs.shape[1] >= 2:
                return _clip01(_safe_float(probs[0][1], default=0.5))
        return self._predict_heuristic(features)

    def _generate_flags(self, features: dict[str, float], score: float) -> list[str]:
        flags: list[str] = []
        if features.get("face_detected", 0.0) < 0.5:
            flags.append("NO_FACE_DETECTED")
            return flags
        if features.get("resolution_score", 1.0) < 0.5:
            flags.append("LOW_FACE_RESOLUTION")
        if features.get("sharpness_score", 1.0) < 0.3:
            flags.append("VERY_BLURRY_FACE")
        if features.get("overexposure_ratio", 0.0) > 0.1:
            flags.append("OVEREXPOSED_FACE")
        if features.get("lighting_asymmetry", 0.0) > 30.0:
            flags.append("UNEVEN_FACE_LIGHTING")
        if features.get("is_grayscale", 0.0) > 0.5:
            flags.append("GRAYSCALE_FACE_ON_COLOR_DOC")
        if score >= 0.8:
            flags.append("HIGH_BIOMETRIC_RISK")
        return flags


class EnsembleFuser:
    """Fuses domain outputs into a final decision with override rules."""

    def __init__(self, config: dict[str, Any]):
        self.config = config or {}
        weights = self.config.get("weights", {})
        self.weights = {
            DOMAIN_VISUAL: _safe_float(weights.get("visual", 0.5), 0.5),
            DOMAIN_STRUCTURAL: _safe_float(weights.get("structural", 0.3), 0.3),
            DOMAIN_TEXTUAL: _safe_float(weights.get("textual", 0.15), 0.15),
            DOMAIN_BIOMETRIC: _safe_float(weights.get("biometric", 0.05), 0.05),
        }
        self.lower = _safe_float(self.config.get("inconclusive_lower", _DEFAULT_LOWER), _DEFAULT_LOWER)
        self.upper = _safe_float(self.config.get("inconclusive_upper", _DEFAULT_THRESHOLD), _DEFAULT_THRESHOLD)
        self.structural_high_risk = _safe_float(self.config.get("structural_high_risk_threshold", 0.90), 0.90)
        self.textual_high_risk = _safe_float(self.config.get("textual_high_risk_threshold", 0.85), 0.85)

    def _label_for_score(self, score: float) -> str:
        if score < self.lower:
            return LABEL_AUTHENTIC
        if score < self.upper:
            return LABEL_INCONCLUSIVE
        return LABEL_FRAUDULENT

    def fuse(self, results: list[DomainResult]) -> dict[str, Any]:
        domain_scores = {
            DOMAIN_VISUAL: None,
            DOMAIN_STRUCTURAL: None,
            DOMAIN_TEXTUAL: None,
            DOMAIN_BIOMETRIC: None,
        }
        successful: list[DomainResult] = []
        failed: list[str] = []
        all_flags: list[str] = []
        total_exec_ms = 0.0

        for r in results:
            total_exec_ms += max(0.0, r.execution_time_ms)
            domain_scores[r.domain_name] = _clip01(r.score)
            all_flags.extend(r.feature_flags)
            if r.success:
                successful.append(r)
            else:
                failed.append(r.domain_name)

        if not successful:
            return {
                "score": 0.5,
                "label": LABEL_INCONCLUSIVE,
                "confidence": 0.0,
                "decision_margin": abs(0.5 - self.upper),
                "threshold": self.upper,
                "domain_scores": domain_scores,
                "feature_flags": all_flags,
                "decision_reason": "No successful domains; neutral fallback",
                "total_execution_time_ms": total_exec_ms,
                "successful_domains": [],
                "failed_domains": failed,
            }

        weighted_sum = 0.0
        total_weight = 0.0
        for r in successful:
            w = self.weights.get(r.domain_name, 0.0)
            effective = max(0.0, w) * _clip01(r.confidence)
            weighted_sum += effective * _clip01(r.score)
            total_weight += effective

        if total_weight <= _EPS:
            score = float(np.mean([r.score for r in successful]))
        else:
            score = weighted_sum / total_weight
        score = _clip01(score)

        decision_reason = "Weighted ensemble"
        override_label = None

        # Override rule 1: structural high-risk pushes to INCONCLUSIVE
        structural = next((r for r in successful if r.domain_name == DOMAIN_STRUCTURAL), None)
        if structural is not None and structural.score >= self.structural_high_risk:
            override_label = LABEL_INCONCLUSIVE
            decision_reason = "Structural high-risk override"

        # Override rule 2: textual high-risk pushes to INCONCLUSIVE
        textual = next((r for r in successful if r.domain_name == DOMAIN_TEXTUAL), None)
        if textual is not None and textual.score >= self.textual_high_risk:
            override_label = LABEL_INCONCLUSIVE
            decision_reason = "Textual high-risk override"

        # Override rule 3: 2+ domains with score >= 0.75 force FRAUDULENT
        high_risk_domains = [r for r in successful if r.score >= 0.75]
        if len(high_risk_domains) >= 2:
            score = _clip01(float(np.mean([r.score for r in high_risk_domains])))
            override_label = LABEL_FRAUDULENT
            decision_reason = "Multi-domain consensus high risk"

        label = override_label or self._label_for_score(score)
        decision_margin = abs(score - self.upper)

        domain_conf = [r.confidence for r in successful]
        domain_scores_vals = [r.score for r in successful]
        avg_conf = float(np.mean(domain_conf)) if domain_conf else 0.0
        std_scores = float(np.std(domain_scores_vals)) if domain_scores_vals else 0.0
        ensemble_conf = _clip01(avg_conf + 0.2 * (1.0 - std_scores))

        return {
            "score": score,
            "label": label,
            "confidence": ensemble_conf,
            "decision_margin": decision_margin,
            "threshold": self.upper,
            "domain_scores": domain_scores,
            "feature_flags": sorted(set(all_flags)),
            "decision_reason": decision_reason,
            "total_execution_time_ms": total_exec_ms,
            "successful_domains": [r.domain_name for r in successful],
            "failed_domains": failed,
        }


class HybridDocumentFraudAnalyzer:
    """Orchestrates all domain extractors and combines their decisions."""

    def __init__(self, model_manager: Any):
        self.model_manager = model_manager
        self.config = model_manager.get_hybrid_config() or {}
        weights = self.config.get("weights", {})

        self.extractors: list[DomainExtractor] = [
            VisualDomainExtractor(model_manager, _safe_float(weights.get("visual", 0.5), 0.5)),
            StructuralDomainExtractor(model_manager, self.config, _safe_float(weights.get("structural", 0.3), 0.3)),
            TextualDomainExtractor(model_manager, self.config, _safe_float(weights.get("textual", 0.15), 0.15)),
            BiometricDomainExtractor(model_manager, self.config, _safe_float(weights.get("biometric", 0.05), 0.05)),
        ]
        self.fuser = EnsembleFuser(self.config)

    def get_available_domains(self) -> list[str]:
        return [e.name for e in self.extractors if e.available]

    def is_ready(self) -> bool:
        return len(self.get_available_domains()) > 0

    def analyze(self, image_path: str) -> dict[str, Any]:
        start = time.perf_counter()
        image = cv2.imread(image_path)
        if image is None:
            return self._create_error_result(f"Unable to read image: {image_path}")
        result = self.analyze_image(image)
        result["total_execution_time_ms"] = (time.perf_counter() - start) * 1000.0
        return result

    def analyze_image(self, image_array: np.ndarray) -> dict[str, Any]:
        if not _image_ok(image_array):
            return self._create_error_result("Invalid image array")

        domain_results = [extractor.analyze(image_array) for extractor in self.extractors]
        return self.fuser.fuse(domain_results)

    def _create_error_result(self, error: str) -> dict[str, Any]:
        threshold = _safe_float(self.config.get("inconclusive_upper", _DEFAULT_THRESHOLD), _DEFAULT_THRESHOLD)
        return {
            "score": 0.5,
            "label": LABEL_INCONCLUSIVE,
            "confidence": 0.0,
            "decision_margin": abs(0.5 - threshold),
            "threshold": threshold,
            "domain_scores": {
                DOMAIN_VISUAL: None,
                DOMAIN_STRUCTURAL: None,
                DOMAIN_TEXTUAL: None,
                DOMAIN_BIOMETRIC: None,
            },
            "feature_flags": ["ANALYSIS_ERROR"],
            "decision_reason": error,
            "total_execution_time_ms": 0.0,
            "successful_domains": [],
            "failed_domains": [e.name for e in self.extractors],
        }


__all__ = [
    "DomainResult",
    "DomainExtractor",
    "VisualDomainExtractor",
    "StructuralDomainExtractor",
    "TextualDomainExtractor",
    "BiometricDomainExtractor",
    "EnsembleFuser",
    "HybridDocumentFraudAnalyzer",
]


if __name__ == "__main__":
    # Syntax/runtime smoke entrypoint for Phase 2 completion checklist.
    print("doc_fraud_hybrid.py loaded successfully")
