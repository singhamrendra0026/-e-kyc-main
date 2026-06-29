import os
from typing import Optional


def env_bool(name: str, default: bool) -> bool:
    raw = str(os.getenv(name, "")).strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def policy_liveness_decision() -> str:
    decision = str(os.getenv("FACE_LIVENESS_FAIL_DECISION", "REVIEW")).strip().upper()
    return decision if decision in {"REJECT", "REVIEW"} else "REVIEW"


def validate_typed_images(msg_type: str, image_map: dict) -> Optional[str]:
    if msg_type == "face_match":
        if not image_map.get("image-id1") or not image_map.get("image-id2"):
            return "Face matching requires both ID document and selfie images."
    elif msg_type == "signature_match":
        if not image_map.get("image-id1") or not image_map.get("image-id2"):
            return "Signature verification requires two signature images."
    elif msg_type == "morph_detect":
        if not image_map.get("image-id1"):
            return "Document fraud detection requires one document image."
    return None


def evaluate_webcam_liveness(metadata: dict) -> Optional[dict]:
    selfie_source = str(metadata.get("selfie_source", "unknown"))
    liveness_passed = bool(metadata.get("liveness_passed", False))
    liveness_required = env_bool("FACE_REQUIRE_LIVENESS_FOR_WEBCAM", True)

    if selfie_source == "webcam_capture" and liveness_required and not liveness_passed:
        decision = policy_liveness_decision()
        return {
            "decision": decision,
            "reason_code": "LIVENESS_REQUIRED_NOT_PASSED",
            "note": "Webcam selfie requires successful liveness verification before face matching.",
        }
    return None


def build_liveness_block_message(policy_outcome: dict) -> str:
    decision = policy_outcome.get("decision", "REVIEW")
    icon = "❌" if decision == "REJECT" else "⚠️"
    return (
        f"{icon} Decision: {decision}\n"
        "- Reason Code: LIVENESS_REQUIRED_NOT_PASSED\n"
        "- Note: Webcam selfie requires successful liveness verification before face matching.\n"
    )
