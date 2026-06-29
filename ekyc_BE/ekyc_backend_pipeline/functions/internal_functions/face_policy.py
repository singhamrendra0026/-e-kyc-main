import os


def env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def normalize_percent(value: float) -> float:
    if value <= 1.0:
        value *= 100.0
    return max(0.0, min(100.0, value))


def face_decision(similarity_percent: float) -> tuple[str, str, str, float, float]:
    threshold = normalize_percent(env_float("FACE_MATCH_THRESHOLD", 0.70))
    review_margin = normalize_percent(env_float("FACE_REVIEW_MARGIN", 0.05))

    if abs(similarity_percent - threshold) < review_margin:
        return (
            "REVIEW",
            "FACE_SCORE_BORDERLINE",
            "Score is near threshold. Route to manual review.",
            threshold,
            review_margin,
        )
    if similarity_percent >= threshold:
        return (
            "APPROVE",
            "FACE_MATCH_APPROVED",
            "The selfie and ID likely belong to the same person.",
            threshold,
            review_margin,
        )
    return (
        "REJECT",
        "FACE_MATCH_REJECTED",
        "The selfie and ID likely do not belong to the same person.",
        threshold,
        review_margin,
    )
