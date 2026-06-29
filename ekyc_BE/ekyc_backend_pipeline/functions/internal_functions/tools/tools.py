
import io
import uuid
import importlib
import cv2
import mediapipe as mp
# from mediapipe import solutions
import numpy as np
import time
import sys
import os
import math

# Suppress verbose outputs BEFORE importing ML libraries
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'  # Windows
os.environ['ULTRALYTICS_DOWNLOAD'] = 'python' 
os.environ['GLOG_minloglevel'] = '2'  # 0=INFO, 1=WARNING, 2=ERROR, 3=FATAL
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['YOLO_VERBOSE'] = 'False'

import tensorflow as tf
# from tensorflow.keras import layers
from deepface import DeepFace
from contextlib import redirect_stdout, redirect_stderr
import keras
from keras import layers

# Import the model manager - models are preloaded once in main()
# This prevents loading models on every function call
from model_manager import model_manager

# Optional CPU/RAM monitor
try:
    import psutil
except Exception:
    psutil = None


# ======================================================
# Note: Models are NO LONGER loaded here at module level
# They are preloaded via model_manager.initialize() in main()
# ======================================================

# Script directory for model paths (kept for backward compatibility)
_script_dir = os.path.dirname(os.path.abspath(__file__))


def preprocess_image(image_path: str):
    """Preprocess image for morph/fraud detection model"""
    img = cv2.imread(image_path)
    if img is None:
        raise ValueError("Invalid image file")
    
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    img_size = model_manager.get_morph_img_size()
    img = cv2.resize(img, img_size) 
    img = img.astype("float32")
    img = np.expand_dims(img, axis=0)  # (1, 500, 1024, 3)
    return img

def yolo_face_detection(image_path):
    """
    Detect and extract face from an ID image using YOLO.
    Uses preloaded YOLO model from model_manager for fast inference.
    
    Returns:
        dict: Dictionary containing:
            - 'save_path': Path where the cropped face is saved
            - 'image_base64': Base64 encoded image for direct processing
            - 'dimensions': Dictionary with width and height
            - 'error': Error message if something went wrong
    """
    
    # Get preloaded YOLO model (no loading time!)
    model = model_manager.get_yolo_face_model()
    
    if model is None:
        return {"error": "YOLO face detection model not available - ensure model_manager.initialize() was called"}
    
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        try:
            # Perform prediction using preloaded model
            results = model.predict(
                image_path, 
                save=False,
                stream=False,
                verbose=False  # Explicitly disable verbose output
            )
        except Exception as e:
            # Loging errors to stderr 
            print(f"Error during YOLO prediction: {e}", file=sys.stderr)
            return {"error": f"prediction_failed: {str(e)}"}
    
    # Read the image
    img = cv2.imread(image_path)
    if img is None:
        print(f"Error: Could not read image at {image_path}", file=sys.stderr)
        return {"error": "invalid_image_path"}
    
    # Extract detected faces
    faces = results[0].boxes.xyxy

    # Check if any faces were detected
    if len(faces) == 0:
        print("No faces detected in the image.", file=sys.stderr)
        return {"error": "no_face_detected"}
    
    # Crop the first detected face
    x1, y1, x2, y2 = map(int, faces[0])
    cropped_face = img[y1:y2, x1:x2]
    
    # Generate unique filename and save
    save_path = f"ID_cropped_face{uuid.uuid4()}.jpg"
    cv2.imwrite(save_path, cropped_face)

    #encoding image to base64
    # _, buffer = cv2.imencode(".jpg", cropped_face)
    # image_base64 = base64.b64encode(buffer).decode("utf-8")
    # height, width = cropped_face.shape[:2]

    
    
    # Log success to stderr (for debugging, won't interfere with MCP)
    # print(f"Cropped face saved at: {save_path}", file=sys.stderr)
    
    # Return only the dictionary - DO NOT print to stdout
    # return {"save_path": save_path}

    print(f"Cropped Face saved to: {save_path}", file=sys.stderr)
    # print(f"Image dimensions: {height}x{width}", file=sys.stderr)

    return {
        "save_path": save_path,
        # "image_base64": image_base64,
        # "dimensions": {
        #     "width": width,
        #     "height": height
        # },
        "bbox": {
            "x1": int(x1),
            "y1": int(y1),
            "x2": int(x2),
            "y2": int(y2)
        }
    }

def deepface_recon(id_image_path, selfie_image_path):
    """
    Verify if the face from the ID image matches the selfie image using DeepFace.
    Args:
        id_image_path (str): Path to the ID image.
        selfie_image_path (str): Path to the selfie image.
    
    Returns:
        dict: Dictionary containing verification result with keys:
            - verified (bool): Whether the faces match
            - similarity_score (float): Confidence score (0-100)
            - distance (float): Euclidean distance between embeddings
            - message (str): Human readable result message
    """

    selfie_image_path = cv2.imread(selfie_image_path)
    id_image_path = cv2.imread(id_image_path)
    try:
        result = DeepFace.verify(
            img1_path=id_image_path,
            img2_path=selfie_image_path,
            model_name="Facenet512",
            enforce_detection=False
        )
        return result
        # similarity_score = result["confidence"]
        # verified = result["verified"]
        
        # if similarity_score >= 70.0:
        #     message = f"✅ VERIFIED: The persons in both images are the same (similarity score: {similarity_score})"
        #     return {
        #     "message": message,
        #     "verified": "True",
        #     "similarity_score": float(similarity_score),
            
        # }
        # else:
        #     message = f"❌ NOT VERIFIED: The persons in both images are not the same (similarity score: {similarity_score})"
        #     return {
        #     "message": message,
        #     "verified": "False",
        #     "similarity_score": float(similarity_score),
        # }
        
        
    except Exception as e:
        return {
            "message": f"❌ ERROR: Could not verify faces - {str(e)}",
            "verified": False,
            "error": f"Verification failed: {str(e)}",
        }


# ======================================================
# Signature Detection (uses preloaded YOLO model)
# ======================================================

def detect_sign(image_path: str) -> dict:
    """
    Detects signature in a document image and returns bounding box.
    Uses preloaded YOLO model from model_manager for fast inference.
    """
    # Get preloaded YOLO signature detector
    detector = model_manager.get_yolo_signature_model()
    
    if detector is None:
        return {"error": "YOLO signature detection model not available - ensure model_manager.initialize() was called"}
    image = cv2.imread(image_path)
    if image is None:
        return {"error": "Image not found"}

    results = detector(image)

    for r in results:
        for box in r.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            return {
                "found": True,
                "bbox": [x1, y1, x2, y2]
            }

    return {"found": False}


# ======================================================
# Note: Custom layers (L1Distance, L2Normalization) are now
# defined in model_manager.py and loaded with the siamese model
# ======================================================

# ======================================================
# Signature Preprocessing
# ======================================================

SIAMESE_IMG_SIZE = 224

def preprocess(path: str) -> np.ndarray:
    # img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    # if img is None:
    #     raise ValueError(f"Image not found: {path}")

    # img = cv2.resize(img, (SIAMESE_IMG_SIZE, SIAMESE_IMG_SIZE))
    # img = img.astype("float32") / 255.0
    # return img.reshape(1, SIAMESE_IMG_SIZE, SIAMESE_IMG_SIZE, 1)
    # raw = tf.io.read_file(path)
    # # Support both PNG and JPEG (signature images may be either)
    # try:
    #     image = tf.image.decode_png(raw, channels=1)
    # except Exception:
    #     image = tf.image.decode_jpeg(raw, channels=1)
    # image = tf.image.resize(image, [SIAMESE_IMG_SIZE, SIAMESE_IMG_SIZE])
    # image = tf.cast(image, tf.float32) / 255.0
    # # Model expects (batch, height, width, channels) -> add batch dim
    # image = tf.expand_dims(image, axis=0)  # shape: (1, 224, 224, 1)
    # return image
    raw = tf.io.read_file(path)
    try:
        image = tf.image.decode_png(raw, channels=1)
    except Exception:
        image = tf.image.decode_jpeg(raw, channels=1)
    image = tf.image.resize(image, [SIAMESE_IMG_SIZE, SIAMESE_IMG_SIZE])
    image = tf.cast(image, tf.float32) / 255.0
    image = tf.expand_dims(image, axis=0)  # (1, 224, 224, 1) for model
    return image


# ======================================================
# Signature Verification Function (uses preloaded siamese model)
# ======================================================

def sign_verify(ref_path: str, query_path: str, threshold: float = 0.5) -> dict:
    """
    Verify two signatures using the preloaded Siamese neural network.
    Uses preloaded model from model_manager for fast inference.
    """
    # Get preloaded siamese signature model
    siamese_model = model_manager.get_siamese_signature_model()
    
    if siamese_model is None:
        return {"error": "Siamese signature model not available - ensure model_manager.initialize() was called"}
    ref = preprocess(ref_path)
    qry = preprocess(query_path)
    # Use numpy with fixed shape to avoid "as_list() is not defined on an unknown TensorShape"
    ref = np.array(ref, dtype=np.float32)
    qry = np.array(qry, dtype=np.float32)

    similarity = float(siamese_model.predict([ref, qry], verbose=0)[0][0])

    return {
        "match": similarity >= threshold,
        "similarity_score": round(similarity, 4),
        "threshold": threshold
    }



# -------------------------------------------------
# Anti Spoofing Pipeline
# -------------------------------------------------

"""
pipeline.py

Single pipeline combining:
 - Face mesh (blink + gaze + head pose)
 - Hands (gesture detection + optional TFLite classification)

Uses MediaPipe Tasks API (modern, recommended approach).
Download required models:
 - Face Landmarker: https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task
 - Hand Landmarker: https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task

Place your keypoint_classifier.tflite (optional) in models folder and set TFLITE_MODEL variable.
"""

# import cv2
# import mediapipe as mp
# import time
# import numpy as np
# import math
# import os
# import sys

# # Suppress MediaPipe verbose output
# os.environ['GLOG_minloglevel'] = '2'  # 0=INFO, 1=WARNING, 2=ERROR, 3=FATAL
# os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
# os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'  # Windows

# # Optional CPU/RAM monitor
# try:
#     import psutil
# except Exception:
#     psutil = None

# _script_dir = os.path.dirname(os.path.abspath(__file__))

# # MediaPipe Tasks API (modern approach)
# BaseOptions = mp.tasks.BaseOptions
# FaceLandmarker = mp.tasks.vision.FaceLandmarker
# FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
# HandLandmarker = mp.tasks.vision.HandLandmarker
# HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
# VisionRunningMode = mp.tasks.vision.RunningMode

# # ----------------- CONFIG -----------------
# TFLITE_MODEL = os.path.join(_script_dir, "models", "keypoint_classifier.tflite")
# TFLITE_LABELS = None  # optional list of labels if you have them; else uses index

# # Camera
# CAM_INDEX = 0
# FRAME_RESIZE = 1.0  # scale factor, adjust to speed/accuracy tradeoff

# # Gaze thresholds (tweak for your camera/lighting)
# HORIZ_THRESH_LEFT = 0.66
# HORIZ_THRESH_RIGHT = 0.34
# VERT_UP_THRESH = 0.38
# VERT_DOWN_THRESH = 0.62

# # Blink threshold (tweak)
# BLINK_RATIO_THRESHOLD = 3.0
# CLOSED_EYES_FRAME = 2
# CALIBRATION_DURATION = 5.0  # seconds to ignore blinks and reset counter
# MIN_BLINKS_Q1 = 3   # minimum blinks required for Q1

# # Head pose compensation strength (0=no compensation, 1=full)
# HEAD_POSE_COMPENSATION = 0.6

# # Head yaw thresholds (in degrees) for left/right detection
# # Note: Due to camera mirroring, yaw signs may be inverted
# # Lower values = easier to trigger (less head turn needed)
# HEAD_YAW_LEFT_THRESH = 8.0     # User turns head LEFT -> positive yaw
# HEAD_YAW_RIGHT_THRESH = -8.0   # User turns head RIGHT -> negative yaw

# # How many consecutive frames to confirm each action
# STABLE_FRAMES = 5

# # Display toggles
# SHOW_HAND_LANDMARKS = False   # set True to show hand connections, False to hide
# SHOW_FACE_MESH = False        # optional matching toggle for face mesh

# # Model paths (relative to script directory)
# FACE_MODEL_PATH = os.path.join(_script_dir, 'models', 'face_landmarker.task')
# HAND_MODEL_PATH = os.path.join(_script_dir, 'models', 'hand_landmarker.task')
# # ------------------------------------------

# # Face indices for solvePnP (2D image points) - these are common choices
# POSE_2D_IDX = [33, 263, 1, 61, 291, 199]

# # Corresponding 3D model points (approximate) in mm from a generic face model
# POSE_3D_MODEL = np.array([
#     [-30.0,  30.0, -30.0],   # left eye outer
#     [ 30.0,  30.0, -30.0],   # right eye outer
#     [  0.0,   0.0,   0.0],   # nose tip
#     [-25.0, -35.0, -30.0],   # mouth left
#     [ 25.0, -35.0, -30.0],   # mouth right
#     [  0.0, -70.0, -10.0],   # chin
# ], dtype=np.float64)

# # Hand connections for drawing
# HAND_CONNECTIONS = [
#     (0, 1), (1, 2), (2, 3), (3, 4),  # Thumb
#     (0, 5), (5, 6), (6, 7), (7, 8),  # Index
#     (0, 9), (9, 10), (10, 11), (11, 12),  # Middle
#     (0, 13), (13, 14), (14, 15), (15, 16),  # Ring
#     (0, 17), (17, 18), (18, 19), (19, 20),  # Pinky
#     (5, 9), (9, 13), (13, 17)  # Palm
# ]

# # Face mesh contours connections (subset for performance)
# FACEMESH_CONTOURS = [
#     # Lips
#     (61, 146), (146, 91), (91, 181), (181, 84), (84, 17),
#     (17, 314), (314, 405), (405, 321), (321, 375), (375, 291),
#     (61, 185), (185, 40), (40, 39), (39, 37), (37, 0),
#     (0, 267), (267, 269), (269, 270), (270, 409), (409, 291),
#     # Left eye
#     (33, 7), (7, 163), (163, 144), (144, 145), (145, 153),
#     (153, 154), (154, 155), (155, 133), (133, 173), (173, 157),
#     (157, 158), (158, 159), (159, 160), (160, 161), (161, 246),
#     (246, 33),
#     # Right eye
#     (362, 382), (382, 381), (381, 380), (380, 374), (374, 373),
#     (373, 390), (390, 249), (249, 263), (263, 466), (466, 388),
#     (388, 387), (387, 386), (386, 385), (385, 384), (384, 398),
#     (398, 362),
#     # Face oval
#     (10, 338), (338, 297), (297, 332), (332, 284), (284, 251),
#     (251, 389), (389, 356), (356, 454), (454, 323), (323, 361),
#     (361, 288), (288, 397), (397, 365), (365, 379), (379, 378),
#     (378, 400), (400, 377), (377, 152), (152, 148), (148, 176),
#     (176, 149), (149, 150), (150, 136), (136, 172), (172, 58),
#     (58, 132), (132, 93), (93, 234), (234, 127), (127, 162),
# ]


# # ----------------- TFLite helper -----------------
# class TFLiteGestureClassifier:
#     def __init__(self, model_path):
#         self.model_path = model_path
#         self.interpreter = None
#         if not model_path or not os.path.exists(model_path):
#             print(f"[Gesture] model path not found: {model_path}. Gesture classification disabled.", file=sys.stderr)
#             return
#         try:
#             from tensorflow.lite.python.interpreter import Interpreter
#             self.interpreter = Interpreter(model_path)
#             self.interpreter.allocate_tensors()
#             self.input_details = self.interpreter.get_input_details()
#             self.output_details = self.interpreter.get_output_details()
#             print("[Gesture] Loaded TFLite model:", model_path, file=sys.stderr)
#         except Exception as e:
#             print("[Gesture] Failed to load tflite model:", e, file=sys.stderr)
#             self.interpreter = None

#     def predict(self, landmarks_21):
#         """
#         landmarks_21: list of 21 (x,y) in normalized image coordinates (0..1)
#         Returns predicted class index and score or (None, None) if disabled/error.
#         Preprocessing: mimic typical keypoint normalization: translate by wrist and scale by max dist.
#         """
#         if not self.interpreter:
#             return None, None
#         try:
#             data = np.array(landmarks_21, dtype=np.float32)  # shape (21,2)
#             # Translate so wrist (landmark 0) is origin
#             wrist = data[0].copy()
#             data -= wrist
#             # Scale by max distance to make scale-invariant
#             max_val = np.max(np.abs(data)) if np.max(np.abs(data)) > 0 else 1.0
#             data = data / max_val
#             flat = data.flatten().astype(np.float32)  # shape (42,)
#             # Check model input shape:
#             inp_shape = self.input_details[0]['shape']
#             input_data = flat.reshape(inp_shape).astype(np.float32)
#             self.interpreter.set_tensor(self.input_details[0]['index'], input_data)
#             self.interpreter.invoke()
#             out = self.interpreter.get_tensor(self.output_details[0]['index'])
#             if out.ndim == 2:
#                 probs = out[0]
#             else:
#                 probs = out
#             idx = int(np.argmax(probs))
#             score = float(probs[idx])
#             return idx, score
#         except Exception as e:
#             print("[Gesture] predict error:", e, file=sys.stderr)
#             return None, None


# # ----------------- Drawing utilities -----------------
# def draw_landmarks(frame, landmarks, connections, color=(0, 255, 0), thickness=2):
#     """Draw landmarks and connections on frame using modern MediaPipe Tasks API"""
#     h, w = frame.shape[:2]
    
#     # Draw connections
#     for connection in connections:
#         start_idx, end_idx = connection
#         if start_idx < len(landmarks) and end_idx < len(landmarks):
#             start = landmarks[start_idx]
#             end = landmarks[end_idx]
#             start_point = (int(start.x * w), int(start.y * h))
#             end_point = (int(end.x * w), int(end.y * h))
#             cv2.line(frame, start_point, end_point, color, thickness)
    
#     # Draw landmarks
#     for landmark in landmarks:
#         x = int(landmark.x * w)
#         y = int(landmark.y * h)
#         cv2.circle(frame, (x, y), 3, (0, 0, 255), -1)


# # ----------------- Utilities -----------------
# def euclidean(a, b):
#     return math.hypot(a[0] - b[0], a[1] - b[1])

# def safe_resize(frame, fx=1.0, fy=1.0):
#     if frame is None:
#         return None
#     if fx == 1.0 and fy == 1.0:
#         return frame
#     return cv2.resize(frame, None, fx=fx, fy=fy, interpolation=cv2.INTER_LINEAR)

# def compute_blink_ratio(landmarks, eye_indices):
#     # expects landmarks list of (x,y) in pixel coords
#     try:
#         rh = landmarks[eye_indices[0]]
#         rl = landmarks[eye_indices[8]]
#         rv_top = landmarks[eye_indices[12]]
#         rv_bottom = landmarks[eye_indices[4]]
#         hor = euclidean(rh, rl)
#         ver = max(1e-6, euclidean(rv_top, rv_bottom))
#         return hor / ver
#     except Exception:
#         return 0.0

# def eye_crop_from_mesh(frame_gray, eye_coords):
#     h, w = frame_gray.shape[:2]
#     mask = np.zeros((h, w), dtype=np.uint8)
#     cv2.fillPoly(mask, [np.array(eye_coords, dtype=np.int32)], 255)
#     eye = cv2.bitwise_and(frame_gray, frame_gray, mask=mask)
#     eye[mask == 0] = 155
#     xs = [p[0] for p in eye_coords]
#     ys = [p[1] for p in eye_coords]
#     x1, x2 = max(0, min(xs)), min(w, max(xs))
#     y1, y2 = max(0, min(ys)), min(h, max(ys))
#     if x2 - x1 <= 0 or y2 - y1 <= 0:
#         return None
#     cropped = eye[y1:y2, x1:x2]
#     return cropped

# def centroid_from_binary(binary_img):
#     ys, xs = np.where(binary_img == 0)  # pupil/iris black pixels after thresholding
#     if len(ys) == 0:
#         return None
#     cy = ys.mean()
#     cx = xs.mean()
#     return (cx, cy)

# def vertical_position_from_cropped(cropped_eye, up_thresh=VERT_UP_THRESH, down_thresh=VERT_DOWN_THRESH):
#     if cropped_eye is None or cropped_eye.size == 0:
#         return "UNKNOWN", None
#     blur = cv2.GaussianBlur(cropped_eye, (9, 9), 0)
#     med = cv2.medianBlur(blur, 3)
#     _, th = cv2.threshold(med, 130, 255, cv2.THRESH_BINARY)
#     cent = centroid_from_binary(th)
#     if cent is None:
#         return "CLOSED", None
#     cy = cent[1]
#     h = cropped_eye.shape[0]
#     cy_norm = cy / h
#     if cy_norm < up_thresh:
#         return "UP", cy_norm
#     elif cy_norm > down_thresh:
#         return "DOWN", cy_norm
#     else:
#         return "CENTER", cy_norm

# def horizontal_position_from_cropped(cropped_eye, left_thresh=HORIZ_THRESH_LEFT, right_thresh=HORIZ_THRESH_RIGHT):
#     if cropped_eye is None or cropped_eye.size == 0:
#         return "UNKNOWN", None
#     blur = cv2.GaussianBlur(cropped_eye, (9, 9), 0)
#     med = cv2.medianBlur(blur, 3)
#     _, th = cv2.threshold(med, 130, 255, cv2.THRESH_BINARY)
#     ys, xs = np.where(th == 0)
#     if len(xs) == 0:
#         return "UNKNOWN", None
#     cx = xs.mean()
#     w = cropped_eye.shape[1]
#     cx_norm = cx / w
#     if cx_norm < right_thresh:
#         return "RIGHT", cx_norm
#     elif cx_norm > left_thresh:
#         return "LEFT", cx_norm
#     else:
#         return "CENTER", cx_norm

# def head_pose_from_mesh(landmarks_px, frame_size):
#     img_h, img_w = frame_size
#     try:
#         # Check if we have enough landmarks
#         max_idx = max(POSE_2D_IDX)
#         if len(landmarks_px) <= max_idx:
#             print(f"[HeadPose] Not enough landmarks: {len(landmarks_px)} <= {max_idx}", file=sys.stderr)
#             return None
            
#         image_points = np.array([landmarks_px[idx] for idx in POSE_2D_IDX], dtype=np.float64)
#         focal_length = img_w
#         center = (img_w / 2, img_h / 2)
#         camera_matrix = np.array([
#             [focal_length, 0, center[0]],
#             [0, focal_length, center[1]],
#             [0, 0, 1]
#         ], dtype="double")
#         dist_coeffs = np.zeros((4, 1))  # assume no lens distortion
#         success, rotation_vec, translation_vec = cv2.solvePnP(
#             POSE_3D_MODEL, image_points, camera_matrix, dist_coeffs, flags=cv2.SOLVEPNP_ITERATIVE
#         )
#         if not success:
#             print("[HeadPose] solvePnP failed", file=sys.stderr)
#             return None
#         rot_mat, _ = cv2.Rodrigues(rotation_vec)
#         pose_mat = cv2.hconcat((rot_mat, translation_vec))
#         _, _, _, _, _, _, euler_angles = cv2.decomposeProjectionMatrix(pose_mat)
#         # euler_angles is returned as 2D array [[pitch], [yaw], [roll]], need to flatten
#         pitch = float(euler_angles[0][0])
#         yaw = float(euler_angles[1][0])
#         roll = float(euler_angles[2][0])
#         return pitch, yaw, roll
#     except Exception as e:
#         print(f"[HeadPose] Exception: {e}", file=sys.stderr)
#         return None

# # ----------------- MAIN -----------------
# def anti_spoof():
#     global SHOW_HAND_LANDMARKS, SHOW_FACE_MESH
#     gesture_clf = TFLiteGestureClassifier(TFLITE_MODEL if os.path.exists(TFLITE_MODEL) else None)

#     cap = cv2.VideoCapture(CAM_INDEX)
#     if not cap.isOpened():
#         print("Cannot open camera index", CAM_INDEX, file=sys.stderr)
#         return "ERROR: Cannot open camera - please check if camera is connected and accessible"

#     # Configure Face Landmarker (MediaPipe Tasks API)
#     face_options = FaceLandmarkerOptions(
#         base_options=BaseOptions(model_asset_path=FACE_MODEL_PATH),
#         running_mode=VisionRunningMode.VIDEO,
#         num_faces=1,
#         min_face_detection_confidence=0.5,
#         min_face_presence_confidence=0.5,
#         min_tracking_confidence=0.5
#     )

#     # Configure Hand Landmarker (MediaPipe Tasks API)
#     hand_options = HandLandmarkerOptions(
#         base_options=BaseOptions(model_asset_path=HAND_MODEL_PATH),
#         running_mode=VisionRunningMode.VIDEO,
#         num_hands=2,
#         min_hand_detection_confidence=0.5,
#         min_hand_presence_confidence=0.5,
#         min_tracking_confidence=0.5
#     )

#     frame_counter = 0
#     cef_counter = 0
#     total_blinks = 0
#     start_time = time.time()
#     frame_timestamp_ms = 0

#     calibration_done = False
#     question_step = 0  # 0 = none, 1..7 = active question

#     # per-question stability counters
#     q1_counter = q2_counter = q3_counter = q4_counter = q5_counter = q6_counter = q7_counter = 0

#     question_start_time = None
#     validated_questions = set()

#     QUESTION_TIMEOUT = 10        # seconds per question
#     MIN_REQUIRED_VALIDATIONS = 5
#     TOTAL_QUESTIONS = 7

#     prev_r_cy = None
#     prev_l_cy = None
#     alpha = 0.6  # smoothing factor

#     print("Starting pipeline. Press 'q' to quit.", file=sys.stderr)
#     print(f"Make sure model files exist: {FACE_MODEL_PATH}, {HAND_MODEL_PATH}", file=sys.stderr)
#     exit_after_validation = False

#     with FaceLandmarker.create_from_options(face_options) as face_landmarker, \
#          HandLandmarker.create_from_options(hand_options) as hand_landmarker:

#         while True:
#             ret, frame = cap.read()
#             if not ret or frame is None:
#                 print("Empty frame, retrying...", file=sys.stderr)
#                 time.sleep(0.01)
#                 continue

#             frame = safe_resize(frame, fx=FRAME_RESIZE, fy=FRAME_RESIZE)
#             frame_h, frame_w = frame.shape[:2]
#             frame_counter += 1

#             now = time.time()
#             elapsed = now - start_time

#             # ---- QUESTION TIMER DISPLAY ----
#             remaining_time = None
#             if calibration_done and question_step > 0 and question_start_time is not None:
#                 remaining_time = max(
#                     0,
#                     int(QUESTION_TIMEOUT - (time.time() - question_start_time))
#                 )
#             # ----- 5s calibration period -----
#             if not calibration_done:
#                 if elapsed < CALIBRATION_DURATION:
#                     cef_counter = 0
#                     total_blinks = 0
#                     remaining = int(CALIBRATION_DURATION - elapsed) + 1
#                     cv2.putText(
#                         frame,
#                         f"Calibrating... {remaining}s",
#                         (10, 150),
#                         cv2.FONT_HERSHEY_SIMPLEX,
#                         0.8,
#                         (0, 255, 255),
#                         2,
#                     )
#                 else:
#                     calibration_done = True
#                     cef_counter = 0
#                     total_blinks = 0
#                     question_step = 1  # start Q1
#                     question_start_time = time.time()

#             # Convert to RGB and create MediaPipe Image
#             rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
#             mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

#             # Detect faces and hands using Tasks API
#             face_results = face_landmarker.detect_for_video(mp_image, frame_timestamp_ms)
#             hands_results = hand_landmarker.detect_for_video(mp_image, frame_timestamp_ms)

#             blink_ratio = 0.0
#             eye_state_R = "UNKNOWN"
#             eye_state_L = "UNKNOWN"
#             gaze_R = "UNKNOWN"
#             gaze_L = "UNKNOWN"
#             head_pose = None
#             head_dir = "UNKNOWN"  # LEFT / RIGHT / CENTER / UNKNOWN

#             # Process face landmarks
#             if face_results.face_landmarks and len(face_results.face_landmarks) > 0:
#                 face_landmarks = face_results.face_landmarks[0]
#                 lm = [(int(p.x * frame_w), int(p.y * frame_h)) for p in face_landmarks]
                
#                 # Debug: print landmark count once
#                 if frame_counter == 1:
#                     print(f"[DEBUG] Face landmarks count: {len(lm)}", file=sys.stderr)

#                 hp = head_pose_from_mesh(lm, (frame_h, frame_w))
#                 if hp is not None:
#                     head_pose = hp
#                     pitch, yaw, roll = head_pose
                    
#                     # Debug: Print yaw every 30 frames to help diagnose direction
#                     if frame_counter % 30 == 0:
#                         print(f"[DEBUG] Yaw: {yaw:.1f}, Pitch: {pitch:.1f}, head_dir: {head_dir}", file=sys.stderr)
                    
#                     # Based on actual camera behavior:
#                     # - Positive yaw means head turned to user's RIGHT
#                     # - Negative yaw means head turned to user's LEFT
#                     if yaw > HEAD_YAW_LEFT_THRESH:
#                         head_dir = "RIGHT"
#                     elif yaw < HEAD_YAW_RIGHT_THRESH:
#                         head_dir = "LEFT"
#                     else:
#                         head_dir = "CENTER"
#                 else:
#                     # Debug: head pose calculation failed
#                     if frame_counter % 60 == 0:
#                         print(f"[DEBUG] head_pose is None, face landmarks: {len(lm)}", file=sys.stderr)

#                 RIGHT_EYE = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
#                 LEFT_EYE  = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]

#                 try:
#                     blink_ratio = compute_blink_ratio(lm, RIGHT_EYE)
#                 except Exception:
#                     blink_ratio = 0.0

#                 if calibration_done:
#                     if blink_ratio > BLINK_RATIO_THRESHOLD:
#                         cef_counter += 1
#                     else:
#                         if cef_counter > CLOSED_EYES_FRAME:
#                             total_blinks += 1
#                         cef_counter = 0
#                 else:
#                     cef_counter = 0
#                     total_blinks = 0

#                 if SHOW_FACE_MESH:
#                     draw_landmarks(frame, face_landmarks, FACEMESH_CONTOURS, (0, 255, 0), 1)

#                 gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
#                 right_coords = [lm[i] for i in RIGHT_EYE]
#                 left_coords  = [lm[i] for i in LEFT_EYE]
#                 crop_r = eye_crop_from_mesh(gray, right_coords)
#                 crop_l = eye_crop_from_mesh(gray, left_coords)

#                 hpos_r, cx_r = horizontal_position_from_cropped(crop_r)
#                 vpos_r, cy_r = vertical_position_from_cropped(crop_r)
#                 hpos_l, cx_l = horizontal_position_from_cropped(crop_l)
#                 vpos_l, cy_l = vertical_position_from_cropped(crop_l)

#                 if cy_r is not None:
#                     if prev_r_cy is None:
#                         prev_r_cy = cy_r
#                     sm_r = alpha * cy_r + (1 - alpha) * prev_r_cy
#                     prev_r_cy = sm_r
#                 else:
#                     sm_r = None
#                 if cy_l is not None:
#                     if prev_l_cy is None:
#                         prev_l_cy = cy_l
#                     sm_l = alpha * cy_l + (1 - alpha) * prev_l_cy
#                     prev_l_cy = sm_l
#                 else:
#                     sm_l = None

#                 if head_pose is not None and HEAD_POSE_COMPENSATION > 0:
#                     pitch, yaw, roll = head_pose
#                     pitch_norm = (pitch / 90.0)
#                     if sm_r is not None:
#                         sm_r = sm_r - HEAD_POSE_COMPENSATION * pitch_norm * 0.05
#                     if sm_l is not None:
#                         sm_l = sm_l - HEAD_POSE_COMPENSATION * pitch_norm * 0.05

#                 def decide_vertical_from_norm(cy_norm):
#                     if cy_norm is None:
#                         return "UNKNOWN"
#                     if cy_norm < VERT_UP_THRESH:
#                         return "UP"
#                     elif cy_norm > VERT_DOWN_THRESH:
#                         return "DOWN"
#                     else:
#                         return "CENTER"

#                 if sm_r is not None:
#                     gaze_R = decide_vertical_from_norm(sm_r)
#                 else:
#                     gaze_R = vpos_r
#                 if sm_l is not None:
#                     gaze_L = decide_vertical_from_norm(sm_l)
#                 else:
#                     gaze_L = vpos_l

#                 eye_state_R = hpos_r
#                 eye_state_L = hpos_l

#                 cv2.putText(frame, f"BlinkRatio:{blink_ratio:.2f}", (10, 20),
#                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
#                 cv2.putText(frame, f"Blinks:{total_blinks}", (10, 45),
#                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
#                 cv2.putText(frame, f"R:{eye_state_R}/{gaze_R}", (10, 70),
#                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
#                 cv2.putText(frame, f"L:{eye_state_L}/{gaze_L}", (10, 95),
#                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
#                 if head_pose is not None:
#                     pitch, yaw, roll = head_pose
#                     cv2.putText(frame, f"Pitch:{pitch:.1f} Yaw:{yaw:.1f} Roll:{roll:.1f}",
#                                (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 200), 2)
#                     # Show detected head direction with color coding
#                     head_color = (255, 255, 255)  # white for center
#                     if head_dir == "LEFT":
#                         head_color = (255, 0, 255)  # magenta for left
#                     elif head_dir == "RIGHT":
#                         head_color = (255, 165, 0)  # orange for right
#                     cv2.putText(frame, f"Head: {head_dir}", (10, 145),
#                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, head_color, 2)
#                     # Large yaw indicator at top of screen for easy debugging
#                     yaw_text = f"YAW: {yaw:.1f}"
#                     cv2.putText(frame, yaw_text, (frame_w - 150, 30),
#                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
#                 else:
#                     cv2.putText(frame, "HEAD POSE: NONE", (frame_w - 200, 30),
#                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

#             # Process hands - track left and right hand gestures separately
#             gesture_label = None
#             gesture_idx = None
#             gesture_idx_left = None   # Gesture from LEFT hand only
#             gesture_idx_right = None  # Gesture from RIGHT hand only
#             detected_hand = None      # Which hand was detected
            
#             if hands_results.hand_landmarks and hands_results.handedness:
#                 for idx, (hand_landmarks, handedness_list) in enumerate(zip(
#                     hands_results.hand_landmarks, 
#                     hands_results.handedness
#                 )):
#                     # Get handedness - MediaPipe returns "Left" or "Right"
#                     # For mirrored camera: MediaPipe "Left" = user's LEFT hand, "Right" = user's RIGHT hand
#                     hand_label = handedness_list[0].category_name if handedness_list else "Unknown"
#                     # Direct mapping (no inversion needed for this camera setup)
#                     user_hand = hand_label.upper() if hand_label in ["Left", "Right"] else "UNKNOWN"
                    
#                     if SHOW_HAND_LANDMARKS:
#                         # Color code: Green for left, Blue for right
#                         hand_color = (0, 255, 0) if user_hand == "LEFT" else (255, 0, 0)
#                         draw_landmarks(frame, hand_landmarks, HAND_CONNECTIONS, hand_color, 2)
                    
#                     lm21 = [(lm.x, lm.y) for lm in hand_landmarks]
#                     if gesture_clf and gesture_clf.interpreter:
#                         g_idx, score = gesture_clf.predict(lm21)
#                         if g_idx is not None:
#                             gesture_idx = g_idx
#                             detected_hand = user_hand
                            
#                             # Store gesture for specific hand
#                             if user_hand == "LEFT":
#                                 gesture_idx_left = g_idx
#                             elif user_hand == "RIGHT":
#                                 gesture_idx_right = g_idx
                            
#                             if TFLITE_LABELS and g_idx < len(TFLITE_LABELS):
#                                 gesture_label = f"{TFLITE_LABELS[g_idx]} ({score:.2f}) [{user_hand}]"
#                             else:
#                                 gesture_label = f"{g_idx} ({score:.2f}) [{user_hand}]"
#                     else:
#                         gesture_label = f"hand [{user_hand}]"
#                         detected_hand = user_hand

#             # ---- QUESTION TIMEOUT CHECK ----
#             if calibration_done and question_step > 0 and question_start_time is not None:
#                 if time.time() - question_start_time > QUESTION_TIMEOUT:
#                     print(f"Q{question_step} timed out", file=sys.stderr)
#                     question_step += 1
#                     question_start_time = time.time()
                    
#                     # Check if all questions are done (passed question 7)
#                     if question_step > TOTAL_QUESTIONS:
#                         print("All questions completed.", file=sys.stderr)
#                         exit_after_validation = True
                    
#                     # Check if it's impossible to reach minimum validations
#                     remaining_questions = TOTAL_QUESTIONS - question_step + 1
#                     max_possible = len(validated_questions) + remaining_questions
#                     if max_possible < MIN_REQUIRED_VALIDATIONS:
#                         print(f"Cannot reach minimum validations ({len(validated_questions)}/{MIN_REQUIRED_VALIDATIONS}). Exiting.", file=sys.stderr)
#                         exit_after_validation = True

#             # ---- QUESTION FLOW UI + COUNTERS ----
#             prompt_text = None
#             validation_text = None
#             counter_text = None

#             if calibration_done:
#                 # Q1: blink
#                 if question_step == 1:
#                     prompt_text = f"Q1: Please blink your eyes ({MIN_BLINKS_Q1}x)"
                    
#                     # Only start counting stable frames AFTER enough blinks
#                     if total_blinks >= MIN_BLINKS_Q1:
#                         q1_counter += 1
#                     else:
#                         q1_counter = 0

#                     counter_text = f"{q1_counter}/{STABLE_FRAMES}"

#                     if q1_counter >= STABLE_FRAMES:
#                         validation_text = "Blinks validated"
#                         question_step = 2
#                         q1_counter = 0
#                         validated_questions.add(1)
#                         question_start_time = time.time()

#                 # Q2: head left
#                 elif question_step == 2:
#                     prompt_text = "Q2: Please move your head to the left"
#                     if head_dir == "LEFT":
#                         q2_counter += 1
#                     else:
#                         q2_counter = 0
#                     counter_text = f"{q2_counter}/{STABLE_FRAMES}"
#                     if q2_counter >= STABLE_FRAMES:
#                         validation_text = "Detected"
#                         question_step = 3
#                         q2_counter = 0
#                         validated_questions.add(2)
#                         question_start_time = time.time()

#                 # Q3: OK gesture (idx 3) - LEFT HAND ONLY
#                 elif question_step == 3:
#                     prompt_text = 'Q3: Please make an "Ok" with your LEFT hand'
#                     if gesture_idx_left == 3:
#                         q3_counter += 1
#                     else:
#                         q3_counter = 0
#                     counter_text = f"{q3_counter}/{STABLE_FRAMES}"
#                     if q3_counter >= STABLE_FRAMES:
#                         validation_text = "Left hand gesture detected"
#                         question_step = 4
#                         q3_counter = 0
#                         validated_questions.add(3)
#                         question_start_time = time.time()

#                 # Q4: index finger (idx 2) - LEFT HAND ONLY
#                 elif question_step == 4:
#                     prompt_text = "Q4: Please show your LEFT hand pointer/index finger"
#                     if gesture_idx_left == 2:
#                         q4_counter += 1
#                     else:
#                         q4_counter = 0
#                     counter_text = f"{q4_counter}/{STABLE_FRAMES}"
#                     if q4_counter >= STABLE_FRAMES:
#                         validation_text = "Left hand gesture detected"
#                         question_step = 5
#                         validated_questions.add(4)
#                         question_start_time = time.time()
#                         q4_counter = 0

#                 # Q5: head right
#                 elif question_step == 5:
#                     prompt_text = "Q5: Please move your head to the right"
#                     if head_dir == "RIGHT":
#                         q5_counter += 1
#                     else:
#                         q5_counter = 0
#                     counter_text = f"{q5_counter}/{STABLE_FRAMES}"
#                     if q5_counter >= STABLE_FRAMES:
#                         validation_text = "Validated"
#                         question_step = 6
#                         validated_questions.add(5)
#                         question_start_time = time.time()
#                         q5_counter = 0

#                 # Q6: Open palm (idx 0) - LEFT HAND ONLY
#                 elif question_step == 6:
#                     prompt_text = "Q6: Please show your open palm with LEFT hand"
#                     if gesture_idx_left == 0:
#                         q6_counter += 1
#                     else:
#                         q6_counter = 0
#                     counter_text = f"{q6_counter}/{STABLE_FRAMES}"
#                     if q6_counter >= STABLE_FRAMES:
#                         validation_text = "Left hand gesture detected"
#                         question_step = 7
#                         validated_questions.add(6)
#                         question_start_time = time.time()
#                         q6_counter = 0

#                 # Q7: Close palm (idx 1) - LEFT HAND ONLY
#                 elif question_step == 7:
#                     prompt_text = "Q7: Please show your closed fist with LEFT hand"
#                     if gesture_idx_left == 1:
#                         q7_counter += 1
#                     else:
#                         q7_counter = 0
#                     counter_text = f"{q7_counter}/{STABLE_FRAMES}"
#                     if q7_counter >= STABLE_FRAMES:
#                         validation_text = "Left hand gesture detected"
#                         validated_questions.add(7)
#                         question_start_time = time.time()
#                         exit_after_validation = True
#                         q7_counter = 0

#             if prompt_text:
#                 cv2.putText(
#                     frame,
#                     prompt_text,
#                     (10, 180),
#                     cv2.FONT_HERSHEY_SIMPLEX,
#                     0.8,
#                     (0, 0, 255),
#                     2,
#                 )
#             if validation_text:
#                 cv2.putText(
#                     frame,
#                     validation_text,
#                     (10, 210),
#                     cv2.FONT_HERSHEY_SIMPLEX,
#                     0.8,
#                     (0, 255, 0),
#                     2,
#                 )
#             if counter_text:
#                 cv2.putText(
#                     frame,
#                     f"Hold: {counter_text}",
#                     (10, 240),
#                     cv2.FONT_HERSHEY_SIMPLEX,
#                     0.7,
#                     (255, 255, 255),
#                     2,
#                 )

#             if remaining_time is not None:
#                 cv2.putText(
#                     frame,
#                     f"Time left: {remaining_time}s",
#                     (10, 270),
#                     cv2.FONT_HERSHEY_SIMPLEX,
#                     0.6,
#                     (0, 255, 255) if remaining_time > 10 else (0, 0, 255),
#                     2,
#                 )

#             fps = frame_counter / elapsed if elapsed > 0 else 0.0
#             cv2.putText(frame, f"FPS: {fps:.1f}", (10, frame_h - 20),
#                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

#             if psutil:
#                 p = psutil.Process(os.getpid())
#                 mem_mb = p.memory_info().rss / (1024 * 1024)
#                 cpu = p.cpu_percent()
#                 cv2.putText(frame, f"CPU%:{cpu:.1f} MEM:{mem_mb:.0f}MB", (200, frame_h - 20),
#                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

#             if gesture_label:
#                 cv2.putText(frame, f"Gesture: {gesture_label}", (10, frame_h - 50),
#                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 0), 2)
                
#             cv2.imshow("Pipeline", frame)
            
#             # Increment timestamp (milliseconds) for VIDEO running mode
#             frame_timestamp_ms += 33  # ~30 FPS
            
#             key = cv2.waitKey(1) & 0xFF
#             if key == ord('h'):
#                 SHOW_HAND_LANDMARKS = not SHOW_HAND_LANDMARKS
#             if key == ord('f'):
#                 SHOW_FACE_MESH = not SHOW_FACE_MESH
#             if key == ord('q'):
#                 break
#             if exit_after_validation:
#                 # Show final result on screen before closing
#                 result_passed = len(validated_questions) >= MIN_REQUIRED_VALIDATIONS
#                 result_text = "IDENTITY APPROVED" if result_passed else "IDENTITY REJECTED"
#                 result_color = (0, 255, 0) if result_passed else (0, 0, 255)
                
#                 # Display result for 2 seconds
#                 for _ in range(60):  # ~2 seconds at 30fps
#                     ret, frame = cap.read()
#                     if ret and frame is not None:
#                         frame = safe_resize(frame, fx=FRAME_RESIZE, fy=FRAME_RESIZE)
#                         frame_h, frame_w = frame.shape[:2]
                        
#                         # Dark overlay
#                         overlay = frame.copy()
#                         cv2.rectangle(overlay, (0, 0), (frame_w, frame_h), (0, 0, 0), -1)
#                         frame = cv2.addWeighted(overlay, 0.5, frame, 0.5, 0)
                        
#                         # Result text
#                         text_size = cv2.getTextSize(result_text, cv2.FONT_HERSHEY_SIMPLEX, 1.2, 3)[0]
#                         text_x = (frame_w - text_size[0]) // 2
#                         text_y = (frame_h + text_size[1]) // 2
#                         cv2.putText(frame, result_text, (text_x, text_y),
#                                    cv2.FONT_HERSHEY_SIMPLEX, 1.2, result_color, 3)
                        
#                         # Score text
#                         score_text = f"Score: {len(validated_questions)}/{TOTAL_QUESTIONS}"
#                         score_size = cv2.getTextSize(score_text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)[0]
#                         score_x = (frame_w - score_size[0]) // 2
#                         cv2.putText(frame, score_text, (score_x, text_y + 40),
#                                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                        
#                         cv2.imshow("Pipeline", frame)
#                         cv2.waitKey(33)
#                 break

#     cap.release()
#     cv2.destroyAllWindows()
#     print(f"Validated questions: {len(validated_questions)}/{TOTAL_QUESTIONS}", file=sys.stderr)

#     if len(validated_questions) >= MIN_REQUIRED_VALIDATIONS:
#         result = "IDENTITY APPROVED" 
#         print(result, file=sys.stderr)
#         return result
#     else:
#         result = "IDENTITY REJECTED"
#         print(result, file=sys.stderr)
#         return result


# # if __name__ == "__main__":
# #     # Test signature matching: python tools.py <ref_signature_path> <query_signature_path> [threshold]
        
# #     ref_path = input("Enter the reference signature path: ")
# #     query_path = input("Enter the query signature path: ")
# #     # threshold = float(input("Enter the threshold: "))
# #     model_manager.initialize()
        
# #     result = sign_verify(ref_path, query_path)
# #     print("Signature verification:", result)
#     # else:
#     #     print(anti_spoof())

# # import io
# # import uuid
# # import importlib
# # import cv2
# # import mediapipe as mp
# # import numpy as np
# # import time
# # import sys
# # import os
# # import math

# # import tensorflow as tf
# # from deepface import DeepFace
# # from contextlib import redirect_stdout, redirect_stderr

# # # Import the model manager - models will be loaded once on import
# # from model_manager import model_manager

# # os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
# # os.environ['ULTRALYTICS_DOWNLOAD'] = 'python' 
# # os.environ['GLOG_minloglevel'] = '2'
# # os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
# # os.environ['YOLO_VERBOSE'] = 'False'

# # # Optional CPU/RAM monitor
# # try:
# #     import psutil
# # except Exception:
# #     psutil = None


# # # ======================================================
# # # Morph/Bill Fraud Detection
# # # ======================================================
# # def preprocess_image(image_path: str):
# #     """Preprocess image for morph detection model"""
# #     img = cv2.imread(image_path)
# #     if img is None:
# #         raise ValueError("Invalid image file")
    
# #     img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
# #     img_size = model_manager.get_morph_img_size()
# #     img = cv2.resize(img, img_size) 
# #     img = img.astype("float32")
# #     img = np.expand_dims(img, axis=0)  # (1, 500, 1024, 3)
# #     return img


# # def detect_morph_fraud(image_path: str):
# #     """
# #     Detect if an ID image is morphed/fraudulent using preloaded model.
    
# #     Args:
# #         image_path: Path to the ID image
        
# #     Returns:
# #         dict: Contains score, label, and confidence
# #     """
# #     try:
# #         # Get preloaded model (no loading time!)
# #         morph_model = model_manager.get_morph_model()
        
# #         if morph_model is None:
# #             return {"error": "Morph detection model not available"}
        
# #         # Preprocess and predict
# #         img = preprocess_image(image_path)
# #         score = float(morph_model.predict(img, verbose=0)[0][0])
        
# #         return {
# #             "score": score,
# #             "label": "FAKE" if score > 0.5 else "REAL",
# #             "confidence": round(score if score > 0.5 else 1 - score, 4)
# #         }
# #     except Exception as e:
# #         return {"error": f"Morph detection failed: {str(e)}"}


# # def yolo_face_detection(image_path):
# #     """
# #     Detect and extract face from an ID image using preloaded YOLO model.
    
# #     Returns:
# #         dict: Dictionary containing:
# #             - 'save_path': Path where the cropped face is saved
# #             - 'bbox': Bounding box coordinates
# #             - 'error': Error message if something went wrong
# #     """
    
# #     # Get preloaded YOLO model (no loading time!)
# #     model = model_manager.get_yolo_face_model()
    
# #     if model is None:
# #         return {"error": "YOLO face detection model not available"}
    
# #     with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
# #         try:
# #             # Perform prediction using preloaded model
# #             results = model.predict(
# #                 image_path, 
# #                 save=False,
# #                 stream=False,
# #                 verbose=False
# #             )
# #         except Exception as e:
# #             print(f"Error during YOLO prediction: {e}", file=sys.stderr)
# #             return {"error": f"prediction_failed: {str(e)}"}
    
# #     # Read the image
# #     img = cv2.imread(image_path)
# #     if img is None:
# #         print(f"Error: Could not read image at {image_path}", file=sys.stderr)
# #         return {"error": "invalid_image_path"}
    
# #     # Extract detected faces
# #     faces = results[0].boxes.xyxy

# #     # Check if any faces were detected
# #     if len(faces) == 0:
# #         print("No faces detected in the image.", file=sys.stderr)
# #         return {"error": "no_face_detected"}
    
# #     # Crop the first detected face
# #     x1, y1, x2, y2 = map(int, faces[0])
# #     cropped_face = img[y1:y2, x1:x2]
    
# #     # Generate unique filename and save
# #     save_path = f"ID_cropped_face{uuid.uuid4()}.jpg"
# #     cv2.imwrite(save_path, cropped_face)

# #     print(f"Cropped Face saved to: {save_path}", file=sys.stderr)

# #     return {
# #         "save_path": save_path,
# #         "bbox": {
# #             "x1": int(x1),
# #             "y1": int(y1),
# #             "x2": int(x2),
# #             "y2": int(y2)
# #         }
# #     }


# # def deepface_recon(id_image_path, selfie_image_path):
# #     """
# #     Verify if the face from the ID image matches the selfie image using DeepFace.
# #     Uses preloaded Facenet512 model for faster inference.
    
# #     Args:
# #         id_image_path (str): Path to the ID image.
# #         selfie_image_path (str): Path to the selfie image.
    
# #     Returns:
# #         dict: Dictionary containing verification result with keys:
# #             - verified (bool): Whether the faces match
# #             - similarity_score (float): Confidence score (0-100)
# #             - distance (float): Euclidean distance between embeddings
# #             - message (str): Human readable result message
# #     """
    
# #     selfie_image_path = cv2.imread(selfie_image_path)
# #     id_image_path = cv2.imread(id_image_path)
    
# #     try:
# #         # DeepFace model is preloaded via model_manager
# #         # This significantly reduces first-call latency
# #         result = DeepFace.verify(
# #             img1_path=id_image_path,
# #             img2_path=selfie_image_path,
# #             model_name="Facenet512",
# #             enforce_detection=False
# #         )
# #         return result
        
# #     except Exception as e:
# #         return {
# #             "message": f"❌ ERROR: Could not verify faces - {str(e)}",
# #             "verified": False,
# #             "error": f"Verification failed: {str(e)}",
# #         }


# # # ======================================================
# # # Anti-Spoof and Liveness Detection
# # # ======================================================

# # def safe_resize(frame, fx=1.0, fy=1.0):
# #     """Safely resize frame, handling None and invalid inputs"""
# #     if frame is None:
# #         return None
# #     try:
# #         return cv2.resize(frame, None, fx=fx, fy=fy, interpolation=cv2.INTER_AREA)
# #     except Exception:
# #         return frame


# # def calculate_head_direction(face_landmarks):
# #     """Calculate head direction using face landmarks"""
# #     if not face_landmarks or not face_landmarks.landmark:
# #         return "UNKNOWN"
    
# #     nose_tip = face_landmarks.landmark[4]
# #     left_eye = face_landmarks.landmark[33]
# #     right_eye = face_landmarks.landmark[263]
    
# #     horizontal_offset = nose_tip.x - ((left_eye.x + right_eye.x) / 2)
    
# #     if horizontal_offset > 0.05:
# #         return "RIGHT"
# #     elif horizontal_offset < -0.05:
# #         return "LEFT"
# #     else:
# #         return "CENTER"


# # def classify_hand_gesture(hand_landmarks, hand_label):
# #     """
# #     Classify hand gesture using preloaded gesture recognition model.
# #     Gestures: 0=Palm, 1=Fist, 2=Index, 3=Ok, 4=Thumb
# #     """
# #     if not hand_landmarks or not hand_landmarks.landmark:
# #         return None, None
    
# #     # Get preloaded gesture model
# #     gesture_model = model_manager.get_gesture_model()
    
# #     if gesture_model is None:
# #         return None, None
    
# #     # Extract 21 landmarks × 3 = 63 features
# #     features = []
# #     for lm in hand_landmarks.landmark:
# #         features.extend([lm.x, lm.y, lm.z])
    
# #     features = np.array([features], dtype=np.float32)
    
# #     # Predict using preloaded model (no loading time!)
# #     prediction = gesture_model.predict(features, verbose=0)
# #     predicted_idx = int(np.argmax(prediction[0]))
# #     confidence = float(prediction[0][predicted_idx])
    
# #     gesture_labels = ["Palm", "Fist", "Index", "Ok", "Thumb"]
# #     return predicted_idx, gesture_labels[predicted_idx]


# # def anti_spoof():
# #     """
# #     Perform liveness detection using preloaded MediaPipe models.
# #     Tests head movement, hand gestures, and facial recognition.
# #     """
    
# #     # Get preloaded MediaPipe components (no loading time!)
# #     face_mesh = model_manager.get_face_mesh()
# #     hands = model_manager.get_hands()
# #     mp_drawing = model_manager.get_mp_drawing()
# #     mp_drawing_styles = model_manager.get_mp_drawing_styles()
# #     mp_face_mesh_module = model_manager.get_mp_face_mesh()
# #     mp_hands_module = model_manager.get_mp_hands()
    
# #     if not all([face_mesh, hands, mp_drawing, mp_drawing_styles, 
# #                 mp_face_mesh_module, mp_hands_module]):
# #         return {"error": "MediaPipe models not available"}
    
# #     # Configuration
# #     STABLE_FRAMES = 15
# #     FRAME_RESIZE = 0.5
# #     SHOW_HAND_LANDMARKS = False
# #     SHOW_FACE_MESH = False
# #     TOTAL_QUESTIONS = 7
# #     MIN_REQUIRED_VALIDATIONS = 5
# #     TIME_LIMIT_SECONDS = 60
    
# #     # Initialize counters
# #     question_step = 1
# #     validated_questions = set()
# #     q1_counter = q2_counter = q3_counter = 0
# #     q4_counter = q5_counter = q6_counter = q7_counter = 0
# #     exit_after_validation = False
    
# #     cap = cv2.VideoCapture(0)
# #     if not cap.isOpened():
# #         return "ERROR: Camera not accessible"
    
# #     start_time = time.time()
# #     question_start_time = start_time
# #     frame_counter = 0
# #     frame_timestamp_ms = 0
    
# #     try:
# #         while cap.isOpened():
# #             ret, frame = cap.read()
# #             if not ret or frame is None:
# #                 print("Failed to grab frame", file=sys.stderr)
# #                 break
            
# #             frame_counter += 1
# #             frame = safe_resize(frame, fx=FRAME_RESIZE, fy=FRAME_RESIZE)
# #             frame_h, frame_w = frame.shape[:2]
            
# #             elapsed = time.time() - start_time
# #             remaining_time = int(TIME_LIMIT_SECONDS - elapsed)
            
# #             if remaining_time <= 0:
# #                 print("Time limit exceeded", file=sys.stderr)
# #                 break
            
# #             if elapsed - question_start_time > 30:
# #                 print(f"Question {question_step} timeout", file=sys.stderr)
# #                 question_step += 1
# #                 question_start_time = time.time()
            
# #             rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
# #             # Process with preloaded face mesh
# #             face_results = face_mesh.process(rgb_frame)
            
# #             # Process with preloaded hands detector
# #             hand_results = hands.process(rgb_frame)
            
# #             head_dir = "UNKNOWN"
# #             if face_results.multi_face_landmarks:
# #                 for face_lm in face_results.multi_face_landmarks:
# #                     head_dir = calculate_head_direction(face_lm)
                    
# #                     if SHOW_FACE_MESH:
# #                         mp_drawing.draw_landmarks(
# #                             image=frame,
# #                             landmark_list=face_lm,
# #                             connections=mp_face_mesh_module.FACEMESH_TESSELATION,
# #                             landmark_drawing_spec=None,
# #                             connection_drawing_spec=mp_drawing_styles.get_default_face_mesh_tesselation_style()
# #                         )
            
# #             gesture_idx_left, gesture_label = None, None
# #             if hand_results.multi_hand_landmarks and hand_results.multi_handedness:
# #                 for hand_lm, hand_info in zip(
# #                     hand_results.multi_hand_landmarks,
# #                     hand_results.multi_handedness
# #                 ):
# #                     hand_label = hand_info.classification[0].label
                    
# #                     if hand_label == "Left":
# #                         gesture_idx_left, gesture_label = classify_hand_gesture(hand_lm, hand_label)
                    
# #                     if SHOW_HAND_LANDMARKS:
# #                         mp_drawing.draw_landmarks(
# #                             frame,
# #                             hand_lm,
# #                             mp_hands_module.HAND_CONNECTIONS,
# #                             mp_drawing_styles.get_default_hand_landmarks_style(),
# #                             mp_drawing_styles.get_default_hand_connections_style()
# #                         )
            
# #             # Question validation logic
# #             prompt_text = ""
# #             validation_text = ""
# #             counter_text = ""
            
# #             if question_step <= TOTAL_QUESTIONS:
# #                 # Q1: head left
# #                 if question_step == 1:
# #                     prompt_text = "Q1: Please move your head to the left"
# #                     if head_dir == "LEFT":
# #                         q1_counter += 1
# #                     else:
# #                         q1_counter = 0
# #                     counter_text = f"{q1_counter}/{STABLE_FRAMES}"
# #                     if q1_counter >= STABLE_FRAMES:
# #                         validation_text = "Validated"
# #                         question_step = 2
# #                         validated_questions.add(1)
# #                         question_start_time = time.time()
# #                         q1_counter = 0

# #                 # Q2: Thumb up (idx 4) - LEFT HAND ONLY
# #                 elif question_step == 2:
# #                     prompt_text = 'Q2: Please give a "Thumbs Up" with your LEFT hand'
# #                     if gesture_idx_left == 4:
# #                         q2_counter += 1
# #                     else:
# #                         q2_counter = 0
# #                     counter_text = f"{q2_counter}/{STABLE_FRAMES}"
# #                     if q2_counter >= STABLE_FRAMES:
# #                         validation_text = "Detected"
# #                         question_step = 3
# #                         q2_counter = 0
# #                         validated_questions.add(2)
# #                         question_start_time = time.time()

# #                 # Q3: OK gesture (idx 3) - LEFT HAND ONLY
# #                 elif question_step == 3:
# #                     prompt_text = 'Q3: Please make an "Ok" with your LEFT hand'
# #                     if gesture_idx_left == 3:
# #                         q3_counter += 1
# #                     else:
# #                         q3_counter = 0
# #                     counter_text = f"{q3_counter}/{STABLE_FRAMES}"
# #                     if q3_counter >= STABLE_FRAMES:
# #                         validation_text = "Left hand gesture detected"
# #                         question_step = 4
# #                         q3_counter = 0
# #                         validated_questions.add(3)
# #                         question_start_time = time.time()

# #                 # Q4: index finger (idx 2) - LEFT HAND ONLY
# #                 elif question_step == 4:
# #                     prompt_text = "Q4: Please show your LEFT hand pointer/index finger"
# #                     if gesture_idx_left == 2:
# #                         q4_counter += 1
# #                     else:
# #                         q4_counter = 0
# #                     counter_text = f"{q4_counter}/{STABLE_FRAMES}"
# #                     if q4_counter >= STABLE_FRAMES:
# #                         validation_text = "Left hand gesture detected"
# #                         question_step = 5
# #                         validated_questions.add(4)
# #                         question_start_time = time.time()
# #                         q4_counter = 0

# #                 # Q5: head right
# #                 elif question_step == 5:
# #                     prompt_text = "Q5: Please move your head to the right"
# #                     if head_dir == "RIGHT":
# #                         q5_counter += 1
# #                     else:
# #                         q5_counter = 0
# #                     counter_text = f"{q5_counter}/{STABLE_FRAMES}"
# #                     if q5_counter >= STABLE_FRAMES:
# #                         validation_text = "Validated"
# #                         question_step = 6
# #                         validated_questions.add(5)
# #                         question_start_time = time.time()
# #                         q5_counter = 0

# #                 # Q6: Open palm (idx 0) - LEFT HAND ONLY
# #                 elif question_step == 6:
# #                     prompt_text = "Q6: Please show your open palm with LEFT hand"
# #                     if gesture_idx_left == 0:
# #                         q6_counter += 1
# #                     else:
# #                         q6_counter = 0
# #                     counter_text = f"{q6_counter}/{STABLE_FRAMES}"
# #                     if q6_counter >= STABLE_FRAMES:
# #                         validation_text = "Left hand gesture detected"
# #                         question_step = 7
# #                         validated_questions.add(6)
# #                         question_start_time = time.time()
# #                         q6_counter = 0

# #                 # Q7: Close palm (idx 1) - LEFT HAND ONLY
# #                 elif question_step == 7:
# #                     prompt_text = "Q7: Please show your closed fist with LEFT hand"
# #                     if gesture_idx_left == 1:
# #                         q7_counter += 1
# #                     else:
# #                         q7_counter = 0
# #                     counter_text = f"{q7_counter}/{STABLE_FRAMES}"
# #                     if q7_counter >= STABLE_FRAMES:
# #                         validation_text = "Left hand gesture detected"
# #                         validated_questions.add(7)
# #                         question_start_time = time.time()
# #                         exit_after_validation = True
# #                         q7_counter = 0

# #             # Display UI elements
# #             if prompt_text:
# #                 cv2.putText(frame, prompt_text, (10, 180),
# #                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
# #             if validation_text:
# #                 cv2.putText(frame, validation_text, (10, 210),
# #                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
# #             if counter_text:
# #                 cv2.putText(frame, f"Hold: {counter_text}", (10, 240),
# #                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

# #             if remaining_time is not None:
# #                 cv2.putText(frame, f"Time left: {remaining_time}s", (10, 270),
# #                            cv2.FONT_HERSHEY_SIMPLEX, 0.6,
# #                            (0, 255, 255) if remaining_time > 10 else (0, 0, 255), 2)

# #             fps = frame_counter / elapsed if elapsed > 0 else 0.0
# #             cv2.putText(frame, f"FPS: {fps:.1f}", (10, frame_h - 20),
# #                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

# #             if psutil:
# #                 p = psutil.Process(os.getpid())
# #                 mem_mb = p.memory_info().rss / (1024 * 1024)
# #                 cpu = p.cpu_percent()
# #                 cv2.putText(frame, f"CPU%:{cpu:.1f} MEM:{mem_mb:.0f}MB", (200, frame_h - 20),
# #                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

# #             if gesture_label:
# #                 cv2.putText(frame, f"Gesture: {gesture_label}", (10, frame_h - 50),
# #                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 200, 0), 2)
                
# #             cv2.imshow("Pipeline", frame)
            
# #             frame_timestamp_ms += 33  # ~30 FPS
            
# #             key = cv2.waitKey(1) & 0xFF
# #             if key == ord('h'):
# #                 SHOW_HAND_LANDMARKS = not SHOW_HAND_LANDMARKS
# #             if key == ord('f'):
# #                 SHOW_FACE_MESH = not SHOW_FACE_MESH
# #             if key == ord('q'):
# #                 break
# #             if exit_after_validation:
# #                 # Show final result
# #                 result_passed = len(validated_questions) >= MIN_REQUIRED_VALIDATIONS
# #                 result_text = "IDENTITY APPROVED" if result_passed else "IDENTITY REJECTED"
# #                 result_color = (0, 255, 0) if result_passed else (0, 0, 255)
                
# #                 # Display result for 2 seconds
# #                 for _ in range(60):
# #                     ret, frame = cap.read()
# #                     if ret and frame is not None:
# #                         frame = safe_resize(frame, fx=FRAME_RESIZE, fy=FRAME_RESIZE)
# #                         frame_h, frame_w = frame.shape[:2]
                        
# #                         overlay = frame.copy()
# #                         cv2.rectangle(overlay, (0, 0), (frame_w, frame_h), (0, 0, 0), -1)
# #                         frame = cv2.addWeighted(overlay, 0.5, frame, 0.5, 0)
                        
# #                         text_size = cv2.getTextSize(result_text, cv2.FONT_HERSHEY_SIMPLEX, 1.2, 3)[0]
# #                         text_x = (frame_w - text_size[0]) // 2
# #                         text_y = (frame_h + text_size[1]) // 2
# #                         cv2.putText(frame, result_text, (text_x, text_y),
# #                                    cv2.FONT_HERSHEY_SIMPLEX, 1.2, result_color, 3)
                        
# #                         score_text = f"Score: {len(validated_questions)}/{TOTAL_QUESTIONS}"
# #                         score_size = cv2.getTextSize(score_text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)[0]
# #                         score_x = (frame_w - score_size[0]) // 2
# #                         cv2.putText(frame, score_text, (score_x, text_y + 40),
# #                                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                        
# #                         cv2.imshow("Pipeline", frame)
# #                         cv2.waitKey(33)
# #                 break

# #     finally:
# #         cap.release()
# #         cv2.destroyAllWindows()
    
# #     print(f"Validated questions: {len(validated_questions)}/{TOTAL_QUESTIONS}", file=sys.stderr)

# #     if len(validated_questions) >= MIN_REQUIRED_VALIDATIONS:
# #         result = "IDENTITY APPROVED" 
# #         print(result, file=sys.stderr)
# #         return result
# #     else:
# #         result = "IDENTITY REJECTED"
# #         print(result, file=sys.stderr)
# #         return result


# # if __name__ == "__main__":
# #     print(anti_spoof())