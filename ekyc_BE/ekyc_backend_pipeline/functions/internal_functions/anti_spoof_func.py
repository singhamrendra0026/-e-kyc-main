"""
Anti-Spoofing Tool – two modes:

1. **Agent / CLI mode** (`anti_spoof_tool`):
   Uses a persistent MCP server to run the original camera-based pipeline.

2. **WebSocket streaming mode** (`AntiSpoofPipeline`):
   Stateful, frame-by-frame processor for real-time streaming from a
   browser.  No cv2.VideoCapture, no cv2.imshow.
"""
import os
import json
import time
import math
import asyncio
import sys
from typing import Optional
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import cv2
import numpy as np
import mediapipe as mp


class AntiSpoofingAgent:
    """
    Singleton wrapper class to manage MCP session for anti-spoofing verification.
    The server is initialized ONCE and reused for all calls.
    """
    _instance = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.session = None
            cls._instance.exit_stack = None
        return cls._instance
        
    async def initialize(self):
        """Setup MCP Session - only runs once, subsequent calls are no-op"""
        if AntiSpoofingAgent._initialized and self.session is not None:
            print("✅ MCP Session already initialized for Anti-Spoofing (reusing)")
            return
        
        print("🚀 Starting MCP server for Anti-Spoofing (loading models)...")
        
        self.exit_stack = AsyncExitStack()
        
        script_dir = os.path.dirname(os.path.abspath(__file__))
        tools_dir = os.path.join(script_dir, "tools")
        server_path = os.path.join(tools_dir, "server.py")
        # main2 directory (where model_manager.py lives)
        main2_path = os.path.dirname(os.path.dirname(script_dir))
        python_exe = sys.executable

        env = os.environ.copy()
        # Include BOTH tools path AND main2 path so server.py can import model_manager
        env['PYTHONPATH'] = tools_dir + os.pathsep + main2_path + os.pathsep + env.get('PYTHONPATH', '')

        server_params = StdioServerParameters(
            command=python_exe,
            args=["-u", server_path],
            env=env
        )

        # Connect to MCP server
        read, write = await self.exit_stack.enter_async_context(
            stdio_client(server_params)
        )

        self.session = await self.exit_stack.enter_async_context(
            ClientSession(read, write)
        )
        await self.session.initialize()
        AntiSpoofingAgent._initialized = True
        print("✅ MCP Session initialized for Anti-Spoofing (models loaded)")

    async def request_anti_spoof_ui(self) -> dict:
        """Request the frontend to open the anti-spoof/liveness UI (browser camera).
        Returns JSON with trigger and message for the WebSocket server to forward."""
        try:
            print("🔍 Requesting anti-spoof UI (trigger via MCP)...")
            result = await self.session.call_tool(
                "request_anti_spoof_ui",
                arguments={}
            )
            if result.content and len(result.content) > 0:
                raw_text = result.content[0].text
                if raw_text:
                    return json.loads(raw_text)
            return {"trigger": "anti_spoof", "message": "Opening liveness verification."}
        except Exception as e:
            print(f"❌ request_anti_spoof_ui error: {e}")
            return {"error": str(e)}

    async def run_anti_spoof_pipeline(self) -> dict:
        """Run the anti-spoofing liveness detection pipeline (local camera)."""
        try:
            print(f"🔍 Running anti-spoofing liveness verification...")
            result = await self.session.call_tool(
                "run_pipeline",
                arguments={}
            )
            if result.content and len(result.content) > 0:
                print(f"✅ Anti-spoofing verification completed")
                raw_text = result.content[0].text
                if not raw_text or raw_text.strip() == "":
                    return {"error": "Empty response from anti-spoofing pipeline"}
                try:
                    return json.loads(raw_text)
                except json.JSONDecodeError as je:
                    print(f"⚠️ JSON parse error: {je}, raw response: {raw_text[:200]}")
                    # If it's not JSON, treat the raw text as the result
                    if raw_text.startswith("Error:") or raw_text.startswith("ERROR:"):
                        return {"error": raw_text}
                    return {"result": raw_text}
            return {"error": "No result from anti-spoofing pipeline"}
        except Exception as e:
            print(f"❌ Anti-spoofing verification error: {e}")
            return {"error": f"Anti-spoofing verification failed: {str(e)}"}

    async def cleanup(self):
        """Cleanup resources - only call when shutting down"""
        if self.exit_stack:
            try:
                await self.exit_stack.aclose()
            except RuntimeError as e:
                # Ignore "cancel scope in different task" errors (common with Streamlit)
                if "cancel scope" in str(e).lower() or "different task" in str(e).lower():
                    pass
                else:
                    print(f"⚠️ Cleanup warning: {e}")
            except Exception:
                pass  # Ignore cleanup errors
            finally:
                self.session = None
                self.exit_stack = None
                AntiSpoofingAgent._initialized = False


# Global singleton instance
_agent_instance: Optional[AntiSpoofingAgent] = None


async def get_agent() -> AntiSpoofingAgent:
    """Get or create the singleton agent instance"""
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = AntiSpoofingAgent()
    if not AntiSpoofingAgent._initialized:
        await _agent_instance.initialize()
    return _agent_instance


async def anti_spoof_tool():
    """
    Execute the anti-spoofing liveness verification pipeline.
    
    In web context: requests the frontend to open the anti-spoof UI (browser camera).
    In CLI context: runs the local camera pipeline via MCP.
    
    The pipeline uses real-time face mesh tracking (468 3D facial landmarks), 
    blink detection, head movement analysis, and hand gesture recognition to 
    detect spoofing attacks including photos, masks, videos, and deepfakes.
    
    Returns:
        A formatted string with the anti-spoofing verification result
    """
    from main2 import _current_ekyc_session

    start = time.time()
    
    try:
        # Get persistent agent (initializes only on first call)
        agent = await get_agent()
        
        session = _current_ekyc_session.get()
        if session is not None:
            session.set_current_service("anti_spoof")
            # Web context: request UI trigger via MCP (browser camera)
            print("\n🛡️ Requesting anti-spoof UI for web (browser camera)...")
            result = await agent.request_anti_spoof_ui()
            if "error" in result:
                return f"\n❌ Anti-spoofing request failed: {result['error']}\n"
            # Set trigger for websocket_server to send to frontend
            session.set_pending_trigger(result)
            msg = result.get("message", "Opening liveness verification.")
            return (
                f"I'll start the liveness check. {msg}\n"
                f"Please follow the on-screen instructions when the verification UI opens."
            )
        
        # CLI context: run local camera pipeline (session is None here)
        print("\n🛡️ Running Anti-Spoofing Liveness Verification (local camera)...")
        print("   Please follow the on-screen instructions during verification.")
        result = await agent.run_anti_spoof_pipeline()
        
        # Extract verification results
        if "error" in result:
            error_msg = f"\n❌ Anti-spoofing verification failed: {result['error']}\n"
            return error_msg
        
        # Check if pipeline executed successfully
        pipeline_result = result.get('result', '')
        
        stop = time.time()
        diff = stop - start
        
        print(f"\n")
        print(f"FINAL RESULT:")
        
        if "identity approved" in pipeline_result.lower():
            # VERIFIED - Liveness confirmed
            result_str = (
                         f"✅ **VERIFIED** - Liveness Detection Passed\n"
                         f"Anti-Spoofing DONE\n"
                         f"Review: The user has successfully completed all liveness challenges.\n"
                         f"   - Recommendation: APPROVE for identity verification.\n"
                         )
        else:
            # NOT VERIFIED - Liveness failed
            result_str = (
                         f"❌ **NOT VERIFIED** - Liveness Detection Failed\n"
                         f"Anti-Spoofing FAILED\n"
                         f"Review: The user failed to complete liveness verification challenges.\n"
                         f"   - Recommendation: REJECT and escalate for manual review.\n"
                         )
        
        print(f"\n⏱️ Total execution time: {diff:.2f} seconds")
        return result_str
        
    except Exception as e:
        error_msg = f"\n❌ Anti-spoofing verification failed: {str(e)}\n"
        print(error_msg)
        return error_msg
    
    # NOTE: No cleanup() call here! Server stays alive for next call.


async def cleanup_anti_spoofing():
    """Call this only when shutting down the application"""
    global _agent_instance
    if _agent_instance:
        await _agent_instance.cleanup()
        _agent_instance = None


# =====================================================================
# AntiSpoofPipeline – stateful, frame-by-frame processor for WebSocket
# =====================================================================

os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

_TOOLS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools")
_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_TOOLS_DIR)))


def _build_model_dirs() -> list[str]:
    """Return ordered candidate directories for anti-spoof model assets."""
    candidates = [
        os.path.join(_TOOLS_DIR, "models"),
        os.path.join(_TOOLS_DIR, "models", "models"),
        os.path.join(os.path.dirname(_TOOLS_DIR), "models"),
        os.path.join(_BACKEND_ROOT, "models"),
        os.path.join(_BACKEND_ROOT, "models", "models"),
    ]

    unique = []
    for d in candidates:
        if d not in unique:
            unique.append(d)
    return unique


def _resolve_model_asset(filename: str) -> str:
    """Resolve model file with fallback support (including backend models/models)."""
    candidates = [os.path.join(d, filename) for d in _build_model_dirs()]
    for path in candidates:
        if os.path.exists(path):
            if path == candidates[0]:
                print(f"Anti-spoof asset resolved [{filename}]: {path}", file=sys.stderr)
            else:
                print(f"Anti-spoof asset resolved [{filename}] via fallback: {path}", file=sys.stderr)
            return path

    print(
        f"Anti-spoof asset not found [{filename}]. Tried: {', '.join(candidates)}",
        file=sys.stderr,
    )
    # Return primary expected path so downstream errors are clear.
    return candidates[0]


_FACE_MODEL = _resolve_model_asset("face_landmarker.task")
_HAND_MODEL = _resolve_model_asset("hand_landmarker.task")
_TFLITE_MODEL = _resolve_model_asset("keypoint_classifier.tflite")

_HEAD_YAW_LEFT_THRESH = 8.0
_HEAD_YAW_RIGHT_THRESH = -8.0
_BLINK_RATIO_THRESHOLD = 3.0
_CLOSED_EYES_FRAME = 2
_CALIBRATION_DURATION = 5.0
_MIN_BLINKS_Q1 = 3
_STABLE_FRAMES = 5
_QUESTION_TIMEOUT = 10
_MIN_REQUIRED = 5
_TOTAL_QUESTIONS = 7

_POSE_2D_IDX = [33, 263, 1, 61, 291, 199]
_POSE_3D_MODEL = np.array([
    [-30, 30, -30], [30, 30, -30], [0, 0, 0],
    [-25, -35, -30], [25, -35, -30], [0, -70, -10],
], dtype=np.float64)
_RIGHT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]


def _euclidean(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _blink_ratio(lm, idx):
    try:
        hor = _euclidean(lm[idx[0]], lm[idx[8]])
        ver = max(1e-6, _euclidean(lm[idx[12]], lm[idx[4]]))
        return hor / ver
    except Exception:
        return 0.0


def _head_pose(lm_px, fsize):
    ih, iw = fsize
    try:
        if len(lm_px) <= max(_POSE_2D_IDX):
            return None
        pts = np.array([lm_px[i] for i in _POSE_2D_IDX], dtype=np.float64)
        cam = np.array([[iw, 0, iw/2], [0, iw, ih/2], [0, 0, 1]], dtype="double")
        ok, rv, tv = cv2.solvePnP(_POSE_3D_MODEL, pts, cam, np.zeros((4, 1)), flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            return None
        R, _ = cv2.Rodrigues(rv)
        _, _, _, _, _, _, ea = cv2.decomposeProjectionMatrix(cv2.hconcat((R, tv)))
        return float(ea[0][0]), float(ea[1][0]), float(ea[2][0])
    except Exception:
        return None


class _GestureClf:
    def __init__(self, path):
        self.interp = None
        if not path or not os.path.exists(path):
            return
        try:
            from tensorflow.lite.python.interpreter import Interpreter
            self.interp = Interpreter(path)
            self.interp.allocate_tensors()
            self._i = self.interp.get_input_details()
            self._o = self.interp.get_output_details()
        except Exception:
            self.interp = None

    def predict(self, lm21):
        if not self.interp:
            return None, None
        try:
            d = np.array(lm21, dtype=np.float32)
            d -= d[0].copy()
            mx = np.max(np.abs(d))
            if mx > 0:
                d /= mx
            flat = d.flatten().astype(np.float32).reshape(self._i[0]["shape"])
            self.interp.set_tensor(self._i[0]["index"], flat)
            self.interp.invoke()
            out = self.interp.get_tensor(self._o[0]["index"])
            probs = out[0] if out.ndim == 2 else out
            idx = int(np.argmax(probs))
            return idx, float(probs[idx])
        except Exception:
            return None, None


class AntiSpoofPipeline:
    """Stateful, frame-by-frame anti-spoof processor for WebSocket streaming."""

    def __init__(self):
        self._face = None
        self._hand = None
        self._gcf = None
        self._started = False
        self._closed = False

    def start(self):
        face_opts = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=_FACE_MODEL),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        hand_opts = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=_HAND_MODEL),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._face = mp.tasks.vision.FaceLandmarker.create_from_options(face_opts)
        self._hand = mp.tasks.vision.HandLandmarker.create_from_options(hand_opts)
        self._gcf = _GestureClf(_TFLITE_MODEL)
        self._fc = 0
        self._ts = 0
        self._cef = 0
        self._blinks = 0
        self._t0 = time.time()
        self._cal_done = False
        self._step = 0
        self._qc = {i: 0 for i in range(1, 8)}
        self._qt0 = None
        self._val = set()
        self._exit = False
        self._result = None
        self._rf = 0
        self._started = True

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._face:
            self._face.close()
        if self._hand:
            self._hand.close()

    def process_frame(self, frame: np.ndarray) -> tuple:
        """Process one BGR frame. Returns (jpeg_bytes, state_dict)."""
        if not self._started:
            raise RuntimeError("Call start() before process_frame()")

        if self._result and self._rf >= 60:
            return self._enc(frame, "complete")

        fh, fw = frame.shape[:2]
        self._fc += 1
        elapsed = time.time() - self._t0

        if not self._cal_done:
            if elapsed < _CALIBRATION_DURATION:
                self._cef = 0
                self._blinks = 0
                rem = int(_CALIBRATION_DURATION - elapsed) + 1
                cv2.putText(frame, f"Calibrating... {rem}s", (10, 150),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                return self._enc(frame, "calibrating")
            else:
                self._cal_done = True
                self._cef = 0
                self._blinks = 0
                self._step = 1
                self._qt0 = time.time()

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mi = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        fr = self._face.detect_for_video(mi, self._ts)
        hr = self._hand.detect_for_video(mi, self._ts)
        self._ts += 33

        head_dir = "UNKNOWN"
        head_pose = None
        g_left = None

        if fr.face_landmarks and len(fr.face_landmarks) > 0:
            fl = fr.face_landmarks[0]
            lm = [(int(p.x * fw), int(p.y * fh)) for p in fl]
            hp = _head_pose(lm, (fh, fw))
            if hp:
                head_pose = hp
                _, yaw, _ = hp
                if yaw > _HEAD_YAW_LEFT_THRESH:
                    head_dir = "RIGHT"
                elif yaw < _HEAD_YAW_RIGHT_THRESH:
                    head_dir = "LEFT"
                else:
                    head_dir = "CENTER"

            br = _blink_ratio(lm, _RIGHT_EYE)
            if self._cal_done:
                if br > _BLINK_RATIO_THRESHOLD:
                    self._cef += 1
                else:
                    if self._cef > _CLOSED_EYES_FRAME:
                        self._blinks += 1
                    self._cef = 0

            cv2.putText(frame, f"Blinks:{self._blinks}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
            if head_pose:
                cv2.putText(frame, f"Head: {head_dir}", (10, 55),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 200), 2)

        if hr.hand_landmarks and hr.handedness:
            for hlm, hlist in zip(hr.hand_landmarks, hr.handedness):
                label = hlist[0].category_name if hlist else "Unknown"
                if label.upper() == "LEFT" and self._gcf and self._gcf.interp:
                    lm21 = [(l.x, l.y) for l in hlm]
                    g, _ = self._gcf.predict(lm21)
                    if g is not None:
                        g_left = g

        if self._cal_done and self._step > 0 and self._qt0:
            if time.time() - self._qt0 > _QUESTION_TIMEOUT:
                self._step += 1
                self._qt0 = time.time()
                if self._step > _TOTAL_QUESTIONS:
                    self._exit = True
                rem_q = _TOTAL_QUESTIONS - self._step + 1
                if len(self._val) + max(0, rem_q) < _MIN_REQUIRED:
                    self._exit = True

        prompt = ""
        counter = ""
        if self._cal_done and not self._exit:
            s = self._step
            if s == 1:
                prompt = f"Q1: Please blink your eyes ({_MIN_BLINKS_Q1}x)"
                self._qc[1] = self._qc[1] + 1 if self._blinks >= _MIN_BLINKS_Q1 else 0
                counter = f"{self._qc[1]}/{_STABLE_FRAMES}"
                if self._qc[1] >= _STABLE_FRAMES:
                    self._val.add(1)
                    self._adv()
            elif s == 2:
                prompt = "Q2: Please move your head to the left"
                self._qc[2] = self._qc[2] + 1 if head_dir == "LEFT" else 0
                counter = f"{self._qc[2]}/{_STABLE_FRAMES}"
                if self._qc[2] >= _STABLE_FRAMES:
                    self._val.add(2)
                    self._adv()
            elif s == 3:
                prompt = 'Q3: Please make an "Ok" with your LEFT hand'
                self._qc[3] = self._qc[3] + 1 if g_left == 3 else 0
                counter = f"{self._qc[3]}/{_STABLE_FRAMES}"
                if self._qc[3] >= _STABLE_FRAMES:
                    self._val.add(3)
                    self._adv()
            elif s == 4:
                prompt = "Q4: Show your LEFT hand pointer/index finger"
                self._qc[4] = self._qc[4] + 1 if g_left == 2 else 0
                counter = f"{self._qc[4]}/{_STABLE_FRAMES}"
                if self._qc[4] >= _STABLE_FRAMES:
                    self._val.add(4)
                    self._adv()
            elif s == 5:
                prompt = "Q5: Please move your head to the right"
                self._qc[5] = self._qc[5] + 1 if head_dir == "RIGHT" else 0
                counter = f"{self._qc[5]}/{_STABLE_FRAMES}"
                if self._qc[5] >= _STABLE_FRAMES:
                    self._val.add(5)
                    self._adv()
            elif s == 6:
                prompt = "Q6: Show your open palm with LEFT hand"
                self._qc[6] = self._qc[6] + 1 if g_left == 0 else 0
                counter = f"{self._qc[6]}/{_STABLE_FRAMES}"
                if self._qc[6] >= _STABLE_FRAMES:
                    self._val.add(6)
                    self._adv()
            elif s == 7:
                prompt = "Q7: Show your closed fist with LEFT hand"
                self._qc[7] = self._qc[7] + 1 if g_left == 1 else 0
                counter = f"{self._qc[7]}/{_STABLE_FRAMES}"
                if self._qc[7] >= _STABLE_FRAMES:
                    self._val.add(7)
                    self._exit = True

        if prompt:
            cv2.putText(frame, prompt, (10, fh - 80),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        if counter:
            cv2.putText(frame, f"Hold: {counter}", (10, fh - 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        rem_time = None
        if self._cal_done and self._step > 0 and self._qt0:
            rem_time = max(0, int(_QUESTION_TIMEOUT - (time.time() - self._qt0)))
            clr = (0, 255, 255) if rem_time > 3 else (0, 0, 255)
            cv2.putText(frame, f"Time left: {rem_time}s", (10, fh - 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, clr, 2)

        if self._exit and self._result is None:
            self._result = "IDENTITY APPROVED" if len(self._val) >= _MIN_REQUIRED else "IDENTITY REJECTED"

        if self._result:
            self._rf += 1
            clr = (0, 255, 0) if "APPROVED" in self._result else (0, 0, 255)
            ov = frame.copy()
            cv2.rectangle(ov, (0, 0), (fw, fh), (0, 0, 0), -1)
            frame = cv2.addWeighted(ov, 0.5, frame, 0.5, 0)
            ts = cv2.getTextSize(self._result, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 3)[0]
            cv2.putText(frame, self._result, ((fw - ts[0]) // 2, (fh + ts[1]) // 2),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, clr, 3)
            sc = f"Score: {len(self._val)}/{_TOTAL_QUESTIONS}"
            ss = cv2.getTextSize(sc, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)[0]
            cv2.putText(frame, sc, ((fw - ss[0]) // 2, (fh + ts[1]) // 2 + 35),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            status = "complete" if self._rf >= 60 else "in_progress"
            return self._enc(frame, status, prompt, counter, rem_time)

        return self._enc(frame, "in_progress", prompt, counter, rem_time)

    def _adv(self):
        self._step += 1
        self._qt0 = time.time()
        if self._step > _TOTAL_QUESTIONS:
            self._exit = True

    def _state(self, status, prompt="", counter="", rem=None):
        return {
            "status": status,
            "calibration_remaining": (
                max(0, int(_CALIBRATION_DURATION - (time.time() - self._t0)) + 1)
                if not self._cal_done else None
            ),
            "question_step": self._step,
            "question_text": prompt,
            "hold_progress": counter,
            "remaining_time": rem,
            "validated_count": len(self._val),
            "total_questions": _TOTAL_QUESTIONS,
            "min_required": _MIN_REQUIRED,
            "result": self._result,
        }

    def _enc(self, frame, status, prompt="", counter="", rem=None):
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
        return buf.tobytes(), self._state(status, prompt, counter, rem)


# Standalone test
if __name__ == "__main__":
    async def test():
        result = await anti_spoof_tool()
        print(result)
    
    asyncio.run(test())
