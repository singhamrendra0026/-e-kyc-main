"""
Offline trainer for hybrid document fraud domain classifiers.

Outputs:
- svm_structural.pkl
- rf_textual.pkl
- rf_biometric.pkl

Usage:
    python functions/internal_functions/tools/train_domain_classifiers.py \
      --data-dir test_cases/morph_doc_data \
      --output-dir models
"""

from __future__ import annotations

import argparse
import hashlib
import pickle
from pathlib import Path

import cv2
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.svm import SVC


IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def _iter_images(folder: Path) -> list[Path]:
    out: list[Path] = []
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix.lower() in IMG_EXTS:
            out.append(path)
    return sorted(out)


def load_dataset(data_dir: Path) -> tuple[list[Path], np.ndarray]:
    fraud_dir = data_dir / "fraud"
    not_fraud_dir = data_dir / "not-fraud"
    if not fraud_dir.exists() or not not_fraud_dir.exists():
        raise FileNotFoundError(
            f"Expected folders not found: {fraud_dir} and {not_fraud_dir}"
        )

    fraud_paths = _iter_images(fraud_dir)
    clean_paths = _iter_images(not_fraud_dir)

    if len(fraud_paths) < 200 or len(clean_paths) < 200:
        raise ValueError(
            f"Minimum 200 images per class required. Found fraud={len(fraud_paths)}, not-fraud={len(clean_paths)}"
        )

    image_paths = fraud_paths + clean_paths
    labels = np.array([1] * len(fraud_paths) + [0] * len(clean_paths), dtype=np.int32)

    print(f"Loaded dataset: total={len(image_paths)} fraud={len(fraud_paths)} not-fraud={len(clean_paths)}")
    return image_paths, labels


def _safe_imread(path: Path) -> np.ndarray | None:
    img = cv2.imread(str(path))
    if img is None or img.size == 0:
        return None
    return img


def _block_variance(gray: np.ndarray, block: int = 16) -> tuple[np.ndarray, int]:
    h, w = gray.shape
    vals = []
    n = 0
    for y in range(0, h - block + 1, block):
        for x in range(0, w - block + 1, block):
            patch = gray[y : y + block, x : x + block]
            if patch.size == 0:
                continue
            vals.append(float(np.var(patch)))
            n += 1
    if not vals:
        return np.zeros((0,), dtype=np.float32), 0
    return np.array(vals, dtype=np.float32), n


def extract_structural_features(images: list[Path]) -> tuple[np.ndarray, np.ndarray]:
    feats: list[list[float]] = []
    kept_idx: list[int] = []
    for idx, path in enumerate(images):
        img = _safe_imread(path)
        if img is None:
            continue

        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        encode_ok, enc = cv2.imencode(".jpg", rgb, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if not encode_ok:
            continue
        rec = cv2.imdecode(enc, cv2.IMREAD_COLOR)
        if rec is None:
            continue

        ela = cv2.absdiff(rgb, cv2.cvtColor(rec, cv2.COLOR_BGR2RGB))
        ela_gray = cv2.cvtColor(ela, cv2.COLOR_RGB2GRAY)

        ela_mean = float(np.mean(ela_gray))
        ela_max = float(np.max(ela_gray))
        ela_std = float(np.std(ela_gray))
        ela_blocks, _ = _block_variance(ela_gray, block=16)
        ela_block_variance = float(np.var(ela_blocks)) if ela_blocks.size else 0.0

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_64F)
        sharp_abs = np.abs(lap).astype(np.uint8)
        sharp_blocks, _ = _block_variance(sharp_abs, block=16)
        sharp_mean = float(np.mean(sharp_blocks)) if sharp_blocks.size else 0.0
        sharp_std = float(np.std(sharp_blocks)) if sharp_blocks.size else 0.0
        sharp_cv = float(sharp_std / (sharp_mean + 1e-8))
        sharp_range = float(
            (np.max(sharp_blocks) - np.min(sharp_blocks)) if sharp_blocks.size else 0.0
        )

        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        noise = cv2.subtract(gray, blur)
        noise_blocks, _ = _block_variance(noise, block=16)
        noise_block_variance = float(np.var(noise_blocks)) if noise_blocks.size else 0.0
        smooth_block_count = float(np.sum(noise_blocks < 5.0)) if noise_blocks.size else 0.0

        feats.append(
            [
                ela_mean,
                ela_max,
                ela_std,
                ela_block_variance,
                sharp_cv,
                sharp_range,
                noise_block_variance,
                smooth_block_count,
            ]
        )
        kept_idx.append(idx)

    return np.asarray(feats, dtype=np.float32), np.asarray(kept_idx, dtype=np.int32)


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
    cleaned = cv2.morphologyEx(thr, cv2.MORPH_OPEN, kernel)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel)

    n_labels, _, stats, _ = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
    h, w = gray.shape
    image_area = float(h * w)
    regions: list[tuple[int, int, int, int]] = []
    for i in range(1, n_labels):
        x, y, rw, rh, area = stats[i]
        if area < 50 or area > 0.5 * image_area:
            continue
        if rw <= 5 or rh <= 5:
            continue
        ar = rw / float(rh + 1e-8)
        if 0.1 <= ar <= 10.0:
            regions.append((int(x), int(y), int(rw), int(rh)))
    return regions


def extract_textual_features(images: list[Path]) -> tuple[np.ndarray, np.ndarray]:
    feats: list[list[float]] = []
    kept_idx: list[int] = []
    for idx, path in enumerate(images):
        img = _safe_imread(path)
        if img is None:
            continue
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape
        image_area = float(h * w)

        regions = _detect_text_regions(gray)
        if not regions:
            feats.append([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
            kept_idx.append(idx)
            continue

        areas = np.array([rw * rh for _, _, rw, rh in regions], dtype=np.float32)
        global_text_density = float(np.sum(areas) / (image_area + 1e-8))

        gx, gy = 4, 4
        cell_w = max(1, w // gx)
        cell_h = max(1, h // gy)
        densities: list[float] = []
        for yi in range(gy):
            for xi in range(gx):
                x0, y0 = xi * cell_w, yi * cell_h
                x1 = w if xi == gx - 1 else (xi + 1) * cell_w
                y1 = h if yi == gy - 1 else (yi + 1) * cell_h
                cell_area = float((x1 - x0) * (y1 - y0))
                overlap = 0.0
                for rx, ry, rw, rh in regions:
                    ix0 = max(x0, rx)
                    iy0 = max(y0, ry)
                    ix1 = min(x1, rx + rw)
                    iy1 = min(y1, ry + rh)
                    if ix1 > ix0 and iy1 > iy0:
                        overlap += float((ix1 - ix0) * (iy1 - iy0))
                densities.append(overlap / (cell_area + 1e-8))
        text_density_cv = float(np.std(densities) / (np.mean(densities) + 1e-8))

        centers = [(x + rw / 2.0, y + rh / 2.0) for x, y, rw, rh in regions]
        h_d, all_d = [], []
        aligned_pairs = 0
        total_pairs = 0
        for i in range(len(centers)):
            for j in range(i + 1, len(centers)):
                dx = abs(centers[i][0] - centers[j][0])
                dy = abs(centers[i][1] - centers[j][1])
                d = float((dx * dx + dy * dy) ** 0.5)
                if d <= max(w, h) * 0.25:
                    all_d.append(d)
                    if dx >= dy:
                        h_d.append(dx)
                total_pairs += 1
                if dy < 8.0:
                    aligned_pairs += 1

        spacing_cv = float(np.std(all_d) / (np.mean(all_d) + 1e-8)) if all_d else 0.0
        horizontal_spacing_cv = float(np.std(h_d) / (np.mean(h_d) + 1e-8)) if h_d else 0.0
        block_area_cv = float(np.std(areas) / (np.mean(areas) + 1e-8)) if areas.size else 0.0
        alignment_score = float(aligned_pairs / (total_pairs + 1e-8)) if total_pairs else 0.0

        bg_stds: list[float] = []
        for x, y, rw, rh in regions:
            pad = 5
            x0 = max(0, x - pad)
            y0 = max(0, y - pad)
            x1 = min(w, x + rw + pad)
            y1 = min(h, y + rh + pad)
            roi = gray[y0:y1, x0:x1]
            if roi.size:
                bg_stds.append(float(np.std(roi)))
        mean_background_std = float(np.mean(bg_stds)) if bg_stds else 0.0

        text_block_count = float(len(regions))

        feats.append(
            [
                global_text_density,
                text_density_cv,
                spacing_cv,
                horizontal_spacing_cv,
                block_area_cv,
                alignment_score,
                mean_background_std,
                text_block_count,
            ]
        )
        kept_idx.append(idx)

    return np.asarray(feats, dtype=np.float32), np.asarray(kept_idx, dtype=np.int32)


def _get_haar_face_detector() -> cv2.CascadeClassifier:
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    return cv2.CascadeClassifier(cascade_path)


def extract_biometric_features(images: list[Path]) -> tuple[np.ndarray, np.ndarray]:
    detector = _get_haar_face_detector()
    feats: list[list[float]] = []
    kept_idx: list[int] = []

    for idx, path in enumerate(images):
        img = _safe_imread(path)
        if img is None:
            continue

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
        if len(faces) == 0:
            # Per spec: skip samples with no detectable face for biometric training.
            continue

        x, y, w, h = max(faces, key=lambda box: box[2] * box[3])
        face = img[y : y + h, x : x + w]
        face_gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)

        resolution_score = float(min(1.0, (w * h) / (200.0 * 250.0)))
        sharp_var = float(np.var(cv2.Laplacian(face_gray, cv2.CV_64F)))
        sharpness_score = float(min(1.0, sharp_var / 500.0))
        mean_brightness = float(np.mean(face_gray))

        mid = face_gray.shape[1] // 2
        left = face_gray[:, :mid] if mid > 0 else face_gray
        right = face_gray[:, mid:] if mid > 0 else face_gray
        lighting_asymmetry = float(abs(np.mean(left) - np.mean(right)))

        hsv = cv2.cvtColor(face, cv2.COLOR_BGR2HSV)
        mean_saturation = float(np.mean(hsv[:, :, 1]))
        overexposure_ratio = float(np.mean(face_gray > 240))

        feats.append(
            [
                1.0,
                resolution_score,
                sharpness_score,
                mean_brightness,
                lighting_asymmetry,
                mean_saturation,
                overexposure_ratio,
            ]
        )
        kept_idx.append(idx)

    return np.asarray(feats, dtype=np.float32), np.asarray(kept_idx, dtype=np.int32)


def _cv_metrics(clf, x: np.ndarray, y: np.ndarray) -> dict[str, float]:
    unique, counts = np.unique(y, return_counts=True)
    if len(unique) < 2:
        raise ValueError("Need at least two classes for training")
    min_class = int(np.min(counts))
    n_splits = min(5, min_class)
    if n_splits < 2:
        raise ValueError("Insufficient samples per class for cross-validation")

    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
    y_pred = cross_val_predict(clf, x, y, cv=cv, method="predict")
    return {
        "accuracy": float(accuracy_score(y, y_pred)),
        "precision": float(precision_score(y, y_pred, zero_division=0)),
        "recall": float(recall_score(y, y_pred, zero_division=0)),
        "f1": float(f1_score(y, y_pred, zero_division=0)),
    }


def train_svm(x: np.ndarray, y: np.ndarray) -> tuple[SVC, dict[str, float]]:
    clf = SVC(kernel="rbf", probability=True, random_state=42)
    metrics = _cv_metrics(clf, x, y)
    clf.fit(x, y)
    return clf, metrics


def train_random_forest(x: np.ndarray, y: np.ndarray) -> tuple[RandomForestClassifier, dict[str, float]]:
    clf = RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=-1)
    metrics = _cv_metrics(clf, x, y)
    clf.fit(x, y)
    return clf, metrics


def save_model_with_checksum(model, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = pickle.dumps(model)
    path.write_bytes(payload)
    sha256 = hashlib.sha256(payload).hexdigest()
    return sha256


def _print_report(name: str, metrics: dict[str, float], feature_names: list[str] | None = None, importances: np.ndarray | None = None):
    print(f"\n{name}")
    print("-" * len(name))
    print(
        "CV metrics: "
        f"accuracy={metrics['accuracy']:.4f}, "
        f"precision={metrics['precision']:.4f}, "
        f"recall={metrics['recall']:.4f}, "
        f"f1={metrics['f1']:.4f}"
    )
    if feature_names is not None and importances is not None:
        pairs = sorted(zip(feature_names, importances.tolist()), key=lambda t: t[1], reverse=True)
        print("Feature importance:")
        for fname, score in pairs:
            print(f"  - {fname}: {score:.6f}")


def main():
    parser = argparse.ArgumentParser(description="Train hybrid fraud domain classifiers offline")
    parser.add_argument("--data-dir", type=Path, default=Path("test_cases") / "morph_doc_data")
    parser.add_argument("--output-dir", type=Path, default=Path("models"))
    args = parser.parse_args()

    image_paths, labels = load_dataset(args.data_dir)

    # Structural
    x_s, keep_s = extract_structural_features(image_paths)
    y_s = labels[keep_s]
    svm_structural, m_s = train_svm(x_s, y_s)
    sha_s = save_model_with_checksum(svm_structural, args.output_dir / "svm_structural.pkl")
    _print_report(
        "Structural SVM",
        m_s,
        feature_names=[
            "ela_mean",
            "ela_max",
            "ela_std",
            "ela_block_variance",
            "sharpness_cv",
            "sharpness_range",
            "noise_block_variance",
            "smooth_block_count",
        ],
    )
    print(f"Saved: {args.output_dir / 'svm_structural.pkl'}")
    print(f"SHA256: {sha_s}")

    # Textual
    x_t, keep_t = extract_textual_features(image_paths)
    y_t = labels[keep_t]
    rf_textual, m_t = train_random_forest(x_t, y_t)
    sha_t = save_model_with_checksum(rf_textual, args.output_dir / "rf_textual.pkl")
    _print_report(
        "Textual RandomForest",
        m_t,
        feature_names=[
            "global_text_density",
            "text_density_cv",
            "spacing_cv",
            "horizontal_spacing_cv",
            "block_area_cv",
            "alignment_score",
            "mean_background_std",
            "text_block_count",
        ],
        importances=rf_textual.feature_importances_,
    )
    print(f"Saved: {args.output_dir / 'rf_textual.pkl'}")
    print(f"SHA256: {sha_t}")

    # Biometric (skip no-face samples)
    x_b, keep_b = extract_biometric_features(image_paths)
    y_b = labels[keep_b]
    if x_b.shape[0] == 0:
        raise ValueError("No biometric training samples found with detectable faces")
    rf_biometric, m_b = train_random_forest(x_b, y_b)
    sha_b = save_model_with_checksum(rf_biometric, args.output_dir / "rf_biometric.pkl")
    _print_report(
        "Biometric RandomForest",
        m_b,
        feature_names=[
            "face_detected",
            "resolution_score",
            "sharpness_score",
            "mean_brightness",
            "lighting_asymmetry",
            "mean_saturation",
            "overexposure_ratio",
        ],
        importances=rf_biometric.feature_importances_,
    )
    print(f"Saved: {args.output_dir / 'rf_biometric.pkl'}")
    print(f"SHA256: {sha_b}")


if __name__ == "__main__":
    main()
