# ============================================================================
# WebSocket Server for eKYC Pipeline
# ============================================================================
# A thin relay that connects the frontend to the backend (main2.py).
# This server has ZERO knowledge of agents, tools, or ML models.
# It only handles transport: decode images, forward to EKYCSession, return response.
# Anti-spoof streaming is also routed through EKYCSession (same as chat).
#
# Run: python websocket_server.py [--host 0.0.0.0] [--port 8765]
# Deps: pip install websockets
#
# Client -> Server (JSON):
#   {"message": "user text", "images": [{"name": "selfie.jpg", "data": "<base64>"}]}
#   "images" is optional. "message" can be empty if only images are sent.
#
#   Anti-spoof streaming:
#   {"type": "anti_spoof_start"}
#   {"type": "anti_spoof_frame", "frame": "<base64 JPEG>"}
#   {"type": "anti_spoof_stop"}
#
# Server -> Client (JSON):
#   {"type": "response"|"error"|"connected", "content": "...", "service": "..."}
#   "service" indicates the current service: chat, face_matching, signature_verification,
#   document_fraud, anti_spoof, or connection (for initial handshake).
#   {"type": "anti_spoof_ready", "service": "anti_spoof"}
#   {"type": "anti_spoof_result", "frame": "<base64 JPEG>", "state": {...}, "service": "anti_spoof"}
#   {"type": "anti_spoof_complete", "content": "...", "state": {...}, "service": "anti_spoof"}
# ============================================================================
import re
import sys
import os
import json
import base64
import tempfile
import asyncio
import uuid
import traceback
from pathlib import Path
from typing import List, Optional, Union, Any

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from main2 import EKYCSession, _current_ekyc_session
from functions.internal_functions.face_func import face_matching_tool
from audit_sink import log_audit_event
from typed_workflow_policy import (
    build_liveness_block_message,
    evaluate_webcam_liveness,
    validate_typed_images,
)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8765
MAX_MESSAGE_SIZE = 20 * 1024 * 1024  # 20 MB (video frames can be large)
TEMP_IMAGE_DIR = Path(tempfile.gettempdir()) / "ekyc_ws_images"
TEMP_IMAGE_DIR.mkdir(parents=True, exist_ok=True)


def _check_runtime_python() -> bool:
    v = sys.version_info
    if v.major == 3 and v.minor in (11, 12):
        return True

    print(
        f"[WARN] Detected Python {v.major}.{v.minor}.{v.micro} at {sys.executable}. "
        "Recommended runtime is Python 3.11 or 3.12.",
        file=sys.stderr,
    )
    if v.major == 3 and v.minor >= 13:
        print(
            "[ERROR] Python 3.13 is known to fail with NumPy/OpenCV for this backend. "
            "Use: py -3.12 websocket_server.py",
            file=sys.stderr,
        )
        return False
    return True


def _safe_import_cv_stack() -> tuple[Optional[Any], Optional[Any]]:
    try:
        import numpy as np  # type: ignore
        import cv2  # type: ignore

        return np, cv2
    except Exception as exc:
        print(f"[WARN] NumPy/OpenCV unavailable for anti-spoof frame decode: {exc}")
        return None, None

# ---------------------------------------------------------------------------
# Image helpers (transport-level concern only)
# ---------------------------------------------------------------------------
def _decode_base64_image(b64: str, prefix: str = "img", ext: str = ".png") -> Optional[Path]:
    if not b64 or not isinstance(b64, str):
        return None
    raw = b64.split(",", 1)[1] if "," in b64 else b64
    try:
        data = base64.b64decode(raw, validate=True)
    except Exception:
        return None
    path = TEMP_IMAGE_DIR / f"{prefix}_{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)
    return path


def _cleanup_paths(paths: List[Optional[Path]]) -> None:
    for p in paths:
        if p and p.exists():
            try:
                p.unlink()
            except Exception:
                pass


def _build_message_with_images(text: str, images: list) -> tuple[str, List[Path]]:
    """Decode base64 images to temp files and append their paths to the message."""
    saved_paths: List[Path] = []
    parts = []
    if text.strip():
        parts.append(text.strip())

    if images:
        image_lines = []
        for img in images:
            name = img.get("name", "image.png")
            data = img.get("data", "")
            path = _decode_base64_image(data, prefix="img")
            if path:
                saved_paths.append(path)
                image_lines.append(f"  - {name} -> {path}")
        if image_lines:
            parts.append("Attached images:\n" + "\n".join(image_lines))

    return "\n\n".join(parts) if parts else "", saved_paths


def _image_data_map(images: list) -> dict:
    out = {}
    for idx, img in enumerate(images or []):
        key = (img.get("name") or f"image-{idx}").strip()
        out[key] = img.get("data", "")
    return out


# ---------------------------------------------------------------------------
# Anti-spoof frame decoding
# ---------------------------------------------------------------------------
def _decode_frame(b64: str) -> Optional[Any]:
    """Decode base64-encoded JPEG into a BGR numpy array."""
    np, cv2 = _safe_import_cv_stack()
    if np is None or cv2 is None:
        return None

    raw = b64.split(",", 1)[1] if "," in b64 else b64
    try:
        data = base64.b64decode(raw, validate=True)
    except Exception:
        return None
    arr = np.frombuffer(data, dtype=np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return frame


# ---------------------------------------------------------------------------
# Service intent detection (when no tool invoked)
# ---------------------------------------------------------------------------
def _infer_service_from_response(response: str) -> str:
    """
    Infer service from the chatbot's response when no tool was invoked.
    Uses the response (not the user message) because the chatbot's reply reflects
    the understood intent more reliably—user grammar/spelling errors are corrected.
    Returns the service if the response indicates the chatbot is OFFERING or
    PERFORMING it (e.g. "I'll help you with face matching"), else 'chat' for
    general informational replies.
    """
    msg = response.lower().strip()
    if not msg:
        return "chat"

    # Informational patterns - chatbot is explaining, not offering to perform
    if re.search(r"\b(is\s+a\s+\w+\s+(process|technique|method|feature)|"
                 r"works\s+by|how\s+it\s+works|here'?s\s+how|"
                 r"what\s+it\s+means|the\s+process\s+of)\b", msg):
        return "chat"
    if re.search(r"^(face\s+matching|signature\s+verification|document\s+fraud|anti[- ]?spoof)\s+"
                 r"(is|refers\s+to|means|works)\b", msg):
        return "chat"

    # Chatbot action/offering patterns - indicates service being performed or offered
    action_patterns = (
        r"\b(i'?ll\s+help\s+you\s+with|i'?m\s+(performing|running|doing|starting)|"
        r"please\s+upload|upload\s+your|for\s+face\s+match|for\s+signature\s+verif|"
        r"let\s+me\s+(perform|run|check|verify|do)|"
        r"i'?ve\s+(completed|finished|performed)|"
        r"to\s+perform\s+face|to\s+run\s+face|to\s+verify\s+signature|"
        r"starting\s+(face|signature|liveness|anti[- ]?spoof)|"
        r"opening\s+(face|liveness|anti[- ]?spoof)|"
        r"face\s+(match|verification)\s+(complete|done|result)|"
        r"signature\s+(verification|match)\s+(complete|done|result)|"
        r"document\s+(fraud|morph)\s+(check|verification|detection)|"
        r"liveness\s+(check|verification|detection))\b"
    )
    has_action = bool(re.search(action_patterns, msg))

    # Service keywords in action context → return that service
    if has_action:
        if re.search(r"face\s+match|match\s+face|face\s+verification|face\s+matching", msg):
            return "face_matching"
        if re.search(r"signature\s+(match|verif|compar)|signature\s+matching|verify\s+signature", msg):
            return "signature_verification"
        if re.search(
            r"document\s+fraud|morph\s+detection|morph\s+document|utility\s+bill|morph\s+doc|"
            r"document\s+morphing|morph\s+check|morphed\s+document|document\s+morph|"
            r"fraud\s+detection|morph\s+verification|check\s+morph|detect\s+morph"
        , msg):
            return "document_fraud"
        if re.search(r"anti\s*spoof|liveness\s+(check|verif|detection)", msg):
            return "anti_spoof"

    # Fallback: service keywords without strong action context (chatbot may still reference the service)
    if re.search(r"\b(i'?ll\s+help|please\s+provide|upload\s+for)\b.*\b(face\s+match|face\s+verif)", msg):
        return "face_matching"
    if re.search(r"\b(i'?ll\s+help|please\s+provide|upload\s+for)\b.*\b(signature\s+verif|signature\s+match)", msg):
        return "signature_verification"
    if re.search(r"\b(i'?ll\s+help|please\s+provide|check|verify)\b.*\b(document\s+fraud|morph|morphed)", msg):
        return "document_fraud"
    if re.search(r"\b(i'?ll\s+help|please\s+start|opening)\b.*\b(anti[- ]?spoof|liveness)", msg):
        return "anti_spoof"

    return "chat"


# ---------------------------------------------------------------------------
# Logging helpers (print all WebSocket communications)
# ---------------------------------------------------------------------------
def _log_incoming(raw: Union[str, bytes]) -> None:
    """Log message received from client (truncate large base64 payloads)."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    try:
        obj = json.loads(raw)
        # Build a copy for logging, truncating large fields
        log_obj = {}
        for k, v in obj.items():
            if isinstance(v, str) and len(v) > 200:
                log_obj[k] = f"{v[:80]}... [truncated, {len(v)} chars]"
            elif k == "images" and isinstance(v, list):
                log_obj[k] = [{"name": i.get("name", "?"), "data": f"<base64 {len(i.get('data',''))} chars>" if i.get("data") else "?"} for i in v]
            else:
                log_obj[k] = v
        print(f"[WS] CLIENT → SERVER: {json.dumps(log_obj, indent=2, default=str)}")
    except Exception:
        print(f"[WS] CLIENT → SERVER: <raw {len(raw)} bytes>")


def _log_outgoing(payload: dict) -> None:
    """Log message sent to client (truncate large base64 payloads)."""
    log_obj = {}
    for k, v in payload.items():
        if isinstance(v, str) and len(v) > 200:
            log_obj[k] = f"{v[:80]}... [truncated, {len(v)} chars]"
        else:
            log_obj[k] = v
    print(f"[WS] SERVER → CLIENT: {json.dumps(log_obj, indent=2, default=str)}")


# ---------------------------------------------------------------------------
# Reply helper
# ---------------------------------------------------------------------------
async def _reply(ws, msg_type: str, content: str, error: bool = False, service: Optional[str] = None, **extra):
    payload = {"type": msg_type, "content": content}
    if service is not None:
        payload["service"] = service
    if error:
        payload["error"] = True
    if extra:
        payload.update(extra)
    _log_outgoing(payload)
    await ws.send(json.dumps(payload))


# ---------------------------------------------------------------------------
# Per-connection handler
# ---------------------------------------------------------------------------
async def handle_client(ws, path=None):
    print(f"[WS] Client connected (path={path})")
    session = EKYCSession()
    # Keep uploaded images alive for the full WS session so follow-up
    # turns can safely reference earlier attachments.
    session_image_paths: List[Path] = []

    try:
        await _reply(ws, "connected", "bluetick-kyc server ready. Send a message to start chatting.", service="connection")
    except Exception as e:
        print(f"Welcome send failed: {e}")
        return

    try:
        async for raw in ws:
            _log_incoming(raw)
            try:
                msg = json.loads(raw)
            except Exception:
                await _reply(ws, "error", "Invalid JSON", error=True, service="chat")
                continue

            msg_type = msg.get("type", "")

            # ── Anti-spoof streaming (routed through EKYCSession) ─────
            if msg_type == "anti_spoof_start":
                try:
                    await asyncio.get_event_loop().run_in_executor(
                        None, session.start_anti_spoof
                    )
                    log_audit_event("anti_spoof_start", {"path": str(path or "")})
                    out = {"type": "anti_spoof_ready", "service": "anti_spoof"}
                    _log_outgoing(out)
                    await ws.send(json.dumps(out))
                except Exception as e:
                    traceback.print_exc()
                    await _reply(ws, "error", f"Anti-spoof init failed: {e}", error=True, service="anti_spoof")
                continue

            if msg_type == "anti_spoof_frame":
                frame_b64 = msg.get("frame", "")
                frame = _decode_frame(frame_b64)
                if frame is None:
                    continue
                try:
                    jpeg_bytes, state = await asyncio.get_event_loop().run_in_executor(
                        None, session.process_anti_spoof_frame, frame
                    )
                    out_b64 = base64.b64encode(jpeg_bytes).decode("ascii")

                    if state.get("status") == "complete":
                        out = {"type": "anti_spoof_complete", "frame": out_b64, "state": state, "content": _format_spoof_result(state), "service": "anti_spoof"}
                        _log_outgoing(out)
                        await ws.send(json.dumps(out))
                        session.stop_anti_spoof()
                    else:
                        out = {"type": "anti_spoof_result", "frame": out_b64, "state": state, "service": "anti_spoof"}
                        _log_outgoing(out)
                        await ws.send(json.dumps(out))
                except Exception as e:
                    print(f"Anti-spoof frame error: {e}")
                    traceback.print_exc()
                    session.stop_anti_spoof()
                    await _reply(ws, "error", f"Anti-spoof processing failed: {e}", error=True, service="anti_spoof")
                continue

            if msg_type == "anti_spoof_stop":
                session.stop_anti_spoof()
                continue

            # ── Typed upload workflows (deterministic routing) ───────────
            if msg_type in {"face_match", "signature_match", "morph_detect"}:
                images = msg.get("images") or []
                image_map = _image_data_map(images)
                metadata = msg.get("metadata") or {}
                log_audit_event(
                    "typed_request_received",
                    {
                        "type": msg_type,
                        "image_keys": list(image_map.keys()),
                        "metadata": metadata,
                    },
                )

                validation_error = validate_typed_images(msg_type, image_map)
                if validation_error:
                    service_name = {
                        "face_match": "face_matching",
                        "signature_match": "signature_verification",
                        "morph_detect": "document_fraud",
                    }.get(msg_type, "chat")
                    log_audit_event(
                        "typed_request_validation_failed",
                        {"type": msg_type, "error": validation_error},
                    )
                    await _reply(ws, "error", validation_error, error=True, service=service_name)
                    continue

                temp_paths: List[Optional[Path]] = []
                try:
                    if msg_type == "face_match":
                        liveness_policy = evaluate_webcam_liveness(metadata)
                        if liveness_policy:
                            msg_out = build_liveness_block_message(liveness_policy)
                            log_audit_event(
                                "face_match_blocked_liveness",
                                {
                                    "metadata": metadata,
                                    "decision": liveness_policy,
                                },
                            )
                            await _reply(ws, "response", msg_out, service="face_matching")
                            continue

                        id_b64 = image_map.get("image-id1", "")
                        selfie_b64 = image_map.get("image-id2", "")

                        id_path = _decode_base64_image(id_b64, prefix="face_id")
                        selfie_path = _decode_base64_image(selfie_b64, prefix="face_selfie")
                        temp_paths.extend([id_path, selfie_path])
                        if not id_path or not selfie_path:
                            await _reply(
                                ws,
                                "error",
                                "Invalid face matching image payload.",
                                error=True,
                                service="face_matching",
                            )
                            continue

                        token = _current_ekyc_session.set(session)
                        try:
                            response_text = await face_matching_tool(str(selfie_path), str(id_path))
                        finally:
                            _current_ekyc_session.reset(token)

                        decision_payload = None
                        content = response_text
                        try:
                            parsed = json.loads(response_text)
                            if isinstance(parsed, dict):
                                decision_payload = parsed
                                content = str(parsed.get("summary") or parsed)
                        except Exception:
                            pass

                        log_audit_event(
                            "face_match_completed",
                            {
                                "metadata": metadata,
                                "decision": decision_payload,
                            },
                        )

                        await _reply(
                            ws,
                            "response",
                            content,
                            service="face_matching",
                            decision=decision_payload,
                            metadata={
                                "selfie_source": metadata.get("selfie_source", "unknown"),
                                "liveness_passed": metadata.get("liveness_passed", False),
                                "liveness_session_id": metadata.get("liveness_session_id", "none"),
                                "selfie_quality_score": metadata.get("selfie_quality_score"),
                            },
                        )
                        continue

                    if msg_type == "signature_match":
                        ref_b64 = image_map.get("image-id1", "")
                        qry_b64 = image_map.get("image-id2", "")

                        ref_path = _decode_base64_image(ref_b64, prefix="sign_ref")
                        qry_path = _decode_base64_image(qry_b64, prefix="sign_query")
                        temp_paths.extend([ref_path, qry_path])
                        if not ref_path or not qry_path:
                            await _reply(
                                ws,
                                "error",
                                "Invalid signature image payload.",
                                error=True,
                                service="signature_verification",
                            )
                            continue

                        prompt = (
                            "Perform SIGNATURE VERIFICATION on the provided files.\n"
                            f"Reference signature path: {ref_path}\n"
                            f"Query signature path: {qry_path}\n"
                            "Use signature_verification_tool and provide a clear verdict with confidence if available."
                        )
                        token = _current_ekyc_session.set(session)
                        try:
                            response_text = await session.chat(prompt)
                        finally:
                            _current_ekyc_session.reset(token)

                        log_audit_event("signature_match_completed", {"status": "ok"})
                        await _reply(ws, "response", response_text, service="signature_verification")
                        continue

                    if msg_type == "morph_detect":
                        doc_b64 = image_map.get("image-id1", "")

                        doc_path = _decode_base64_image(doc_b64, prefix="doc")
                        temp_paths.append(doc_path)
                        if not doc_path:
                            await _reply(
                                ws,
                                "error",
                                "Invalid document image payload.",
                                error=True,
                                service="document_fraud",
                            )
                            continue

                        prompt = (
                            "Perform DOCUMENT FRAUD detection on the provided file.\n"
                            f"Document image path: {doc_path}\n"
                            "Use document_fraud_detection_tool and provide a clear fraud assessment."
                        )
                        token = _current_ekyc_session.set(session)
                        try:
                            response_text = await session.chat(prompt)
                        finally:
                            _current_ekyc_session.reset(token)

                        decision_payload = None
                        try:
                            parsed = json.loads(response_text)
                            if isinstance(parsed, dict):
                                decision_payload = parsed
                        except Exception:
                            pass

                        log_audit_event(
                            "morph_detect_completed",
                            {
                                "status": "ok",
                                "decision": decision_payload,
                            },
                        )
                        await _reply(ws, "response", response_text, service="document_fraud")
                        continue
                finally:
                    _cleanup_paths(temp_paths)

            # ── Normal chat / image messages ──────────────────────────
            text = (msg.get("message") or msg.get("text") or "").strip()
            images = msg.get("images") or []

            if not text and not images:
                await _reply(ws, "error", "Send a message or images.", error=True, service="chat")
                continue

            saved_paths: List[Path] = []
            try:
                full_message, saved_paths = _build_message_with_images(text, images)
                for p in saved_paths:
                    if p and p not in session_image_paths:
                        session_image_paths.append(p)
                if not full_message:
                    await _reply(ws, "error", "Could not process the message or images.", error=True, service="chat")
                    continue

                token = _current_ekyc_session.set(session)
                try:
                    response_text = await session.chat(full_message)
                finally:
                    _current_ekyc_session.reset(token)

                last_service = session.get_last_service()
                if last_service == "chat":
                    last_service = _infer_service_from_response(response_text)
                await _reply(ws, "response", response_text, service=last_service)

                # If anti-spoof tool requested UI trigger, send it to frontend
                trigger = session.get_pending_trigger()
                if trigger and trigger.get("trigger") == "anti_spoof":
                    out = {"type": "trigger_anti_spoof", "content": trigger.get("message", "Opening liveness verification."), "service": "anti_spoof"}
                    _log_outgoing(out)
                    await ws.send(json.dumps(out))
            except Exception as e:
                await _reply(ws, "error", str(e), error=True, service=session.get_last_service())

    except Exception as e:
        print(f"WebSocket handler error: {e}")
        traceback.print_exc()
        try:
            await _reply(ws, "error", str(e), error=True, service="chat")
        except Exception:
            pass
    finally:
        session.stop_anti_spoof()
        _cleanup_paths(session_image_paths)
        print("[WS] Client disconnected")


def _format_spoof_result(state: dict) -> str:
    """Build a human-readable summary from the final anti-spoof state."""
    result = state.get("result", "UNKNOWN")
    vc = state.get("validated_count", 0)
    total = state.get("total_questions", 7)
    if "APPROVED" in (result or ""):
        return (
            f"✅ **VERIFIED** - Liveness Detection Passed\n"
                         f"Anti-Spoofing DONE\n"
                         f"Review: The user has successfully completed all liveness challenges.\n"
                         f"   - Recommendation: APPROVE for identity verification.\n"
                         )
    return (
        f"❌ **NOT VERIFIED** - Liveness Detection Failed\n"
        f"Anti-Spoofing FAILED\n"
        f"Review: The user failed to complete liveness verification challenges.\n"
        f"   - Recommendation: REJECT and escalate for manual review.\n"
        )


# ---------------------------------------------------------------------------
# Server entrypoint
# ---------------------------------------------------------------------------
def run_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
    if not _check_runtime_python():
        sys.exit(2)

    try:
        import websockets
    except ImportError:
        print("Install websockets: pip install websockets")
        sys.exit(1)

    async def _serve():
        async with websockets.serve(
            handle_client, host, port,
            ping_interval=30, ping_timeout=10,
            max_size=MAX_MESSAGE_SIZE,
        ):
            print(f"bluetick-kyc WebSocket server listening on ws://{host}:{port}")
            await asyncio.Future()

    asyncio.run(_serve())


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description="bluetick-kyc WebSocket relay server")
    p.add_argument("--host", default=DEFAULT_HOST)
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = p.parse_args()
    run_server(host=args.host, port=args.port)
