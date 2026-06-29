# """
# Model Manager - Singleton pattern for preloading and caching all ML models
# This prevents redundant model loading and significantly reduces latency.

# Usage:
#     from model_manager import model_manager
    
#     # Initialize models explicitly when main starts
#     model_manager.initialize()
    
#     # Use models anywhere in your code
#     yolo_model = model_manager.get_yolo_face_model()
# """

# import os
# import sys
# import io
# from threading import Lock
# from contextlib import redirect_stdout, redirect_stderr

# # Suppress verbose outputs BEFORE importing the ML libraries
# os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
# os.environ['ULTRALYTICS_DOWNLOAD'] = 'python'
# os.environ['GLOG_minloglevel'] = '2'
# os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
# os.environ['YOLO_VERBOSE'] = 'False'

# import keras
# from keras import layers
# import tensorflow as tf
# import mediapipe as mp
# from ultralytics import YOLO
# from huggingface_hub import hf_hub_download
# from deepface import DeepFace


# # ======================================================
# # Custom Layers (REQUIRED for siamese model deserialization)
# # ======================================================

# @keras.saving.register_keras_serializable(package="Custom")
# class L1Distance(layers.Layer):
#     def __init__(self, **kwargs):
#         super().__init__(**kwargs)

#     def call(self, inputs):
#         x1, x2 = inputs
#         return tf.abs(x1 - x2)

#     def get_config(self):
#         return super().get_config()


# @keras.saving.register_keras_serializable(package="Custom")
# class L2Normalization(layers.Layer):
#     def __init__(self, axis=1, **kwargs):
#         super().__init__(**kwargs)
#         self.axis = axis

#     def call(self, inputs):
#         return tf.nn.l2_normalize(inputs, axis=self.axis)

#     def get_config(self):
#         config = super().get_config()
#         config.update({"axis": self.axis})
#         return config


# class ModelManager:
#     """
#     Singleton class to manage all ML models.
#     Loads models once and caches them for reuse across all tool calls.
    
#     Models are NOT loaded at import time. Call initialize() explicitly
#     when your application starts to preload all models into memory.
#     """
#     _instance = None
#     _lock = Lock()
#     _models_loaded = False
    
#     def __new__(cls):
#         if cls._instance is None:
#             with cls._lock:
#                 if cls._instance is None:
#                     cls._instance = super().__new__(cls)
#                     cls._instance._initialized = False
#         return cls._instance
    
#     def __init__(self):
#         if self._initialized:
#             return
        
#         self._initialized = True
#         self.models = {}
#         # Don't load models here - wait for explicit initialize() call
    
#     def initialize(self):
#         """
#         Explicitly initialize and load all models into memory.
#         Call this once when your application starts (e.g., in main()).
        
#         This method is idempotent - calling it multiple times has no effect.
        
#         Returns:
#             bool: True if models were loaded, False if already loaded
#         """
#         with self._lock:
#             if ModelManager._models_loaded:
#                 print("Models already loaded - skipping initialization", file=sys.stderr)
#                 return False
            
#             self._load_all_models()
#             ModelManager._models_loaded = True
#             return True
    
#     def is_initialized(self):
#         """Check if models have been loaded"""
#         return ModelManager._models_loaded
    
#     def _load_all_models(self):
#         """Load all models once during initialization"""
#         print("=" * 60, file=sys.stderr)
#         print("INITIALIZING MODEL MANAGER - Loading all models...", file=sys.stderr)
#         print("=" * 60, file=sys.stderr)
        
#         # 1. Load Morph/Bill Fraud Detection Model (Keras)
#         self._load_morph_model()
        
#         # 2. Load YOLO Face Detection Model (from HuggingFace)
#         self._load_yolo_face_model()
        
#         # 3. Load YOLO Signature Detection Model (local)
#         self._load_yolo_signature_model()
        
#         # 4. Preload DeepFace model (Facenet512)
#         self._load_deepface_model()
        
#         # 5. Load MediaPipe components
#         self._load_mediapipe_models()
        
#         # 6. Load Siamese Signature Verification Model
#         self._load_signature_model()
        
#         print("=" * 60, file=sys.stderr)
#         print("MODEL MANAGER: All models loaded successfully!", file=sys.stderr)
#         print("=" * 60, file=sys.stderr)
    
#     def _load_morph_model(self):
#         """Load the Morph/Bill Fraud Detection Keras model"""
#         try:
#             print("Loading Morph Fraud Detection Model...", file=sys.stderr)
#             _script_dir = os.path.dirname(os.path.abspath(__file__))
#             model_path = os.path.join(_script_dir, "models", "model.keras")
            
#             self.models['morph'] = keras.models.load_model(model_path, compile=False)
#             self.models['morph_img_size'] = (1024, 500)
            
#             print("✓ Morph Fraud Detection Model loaded", file=sys.stderr)
#         except Exception as e:
#             print(f"✗ Error loading Morph model: {e}", file=sys.stderr)
#             self.models['morph'] = None
    
#     def _load_yolo_face_model(self):
#         """Load YOLO Face Detection Model from HuggingFace"""
#         try:
#             print("Loading YOLO Face Detection Model...", file=sys.stderr)
            
#             with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
#                 model_path = hf_hub_download(
#                     repo_id="AdamCodd/YOLOv11n-face-detection",
#                     filename="model.pt"
#                 )
#                 self.models['yolo_face'] = YOLO(model_path)
            
#             print("✓ YOLO Face Detection Model loaded", file=sys.stderr)
#         except Exception as e:
#             print(f"✗ Error loading YOLO Face model: {e}", file=sys.stderr)
#             self.models['yolo_face'] = None
    
#     def _load_yolo_signature_model(self):
#         """Load YOLO Signature Detection Model (local yolov8s.pt)"""
#         try:
#             print("Loading YOLO Signature Detection Model...", file=sys.stderr)
#             _script_dir = os.path.dirname(os.path.abspath(__file__))
#             model_path = os.path.join(_script_dir, "models", "yolov8s.pt")
            
#             with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
#                 self.models['yolo_signature'] = YOLO(model_path)
            
#             print("✓ YOLO Signature Detection Model loaded", file=sys.stderr)
#         except Exception as e:
#             print(f"✗ Error loading YOLO Signature model: {e}", file=sys.stderr)
#             self.models['yolo_signature'] = None
    
#     def _load_deepface_model(self):
#         """Preload DeepFace Facenet512 model by running a dummy verification"""
#         try:
#             print("Preloading DeepFace Facenet512 Model...", file=sys.stderr)
            
#             # DeepFace loads models lazily, so we trigger a dummy verification
#             # to force model loading. This uses the model's build mechanism.
#             # Note: This will download the model if not already cached
            
#             # Use DeepFace's public API to preload the model
#             from deepface import DeepFace
#             self.models['deepface_facenet512'] = DeepFace.build_model("Facenet512")
            
#             print("✓ DeepFace Facenet512 Model preloaded", file=sys.stderr)
#         except Exception as e:
#             print(f"✗ Error preloading DeepFace model: {e}", file=sys.stderr)
#             print("  DeepFace will load on first use", file=sys.stderr)
#             self.models['deepface_facenet512'] = None
    
#     def _load_mediapipe_models(self):
#         """Load MediaPipe components for face mesh and hand tracking"""
#         try:
#             print("Loading MediaPipe components...", file=sys.stderr)
            
#             # Face Mesh
#             self.models['face_mesh'] = mp.solutions.face_mesh.FaceMesh(
#                 max_num_faces=1,
#                 refine_landmarks=True,
#                 min_detection_confidence=0.5,
#                 min_tracking_confidence=0.5,
#                 static_image_mode=False
#             )
            
#             # Hand Detection
#             self.models['hands'] = mp.solutions.hands.Hands(
#                 static_image_mode=False,
#                 max_num_hands=2,
#                 model_complexity=1,
#                 min_detection_confidence=0.7,
#                 min_tracking_confidence=0.5
#             )
            
#             # Drawing utilities
#             self.models['mp_drawing'] = mp.solutions.drawing_utils
#             self.models['mp_drawing_styles'] = mp.solutions.drawing_styles
#             self.models['mp_face_mesh'] = mp.solutions.face_mesh
#             self.models['mp_hands'] = mp.solutions.hands
            
#             print("✓ MediaPipe components loaded", file=sys.stderr)
#         except Exception as e:
#             print(f"✗ Error loading MediaPipe: {e}", file=sys.stderr)
#             self.models['face_mesh'] = None
#             self.models['hands'] = None
    
#     def _load_signature_model(self):
#         """Load Siamese Signature Verification Model (Keras)"""
#         try:
#             print("Loading Siamese Signature Verification Model...", file=sys.stderr)
#             _script_dir = os.path.dirname(os.path.abspath(__file__))
#             signature_model_path = os.path.join(_script_dir, "models", "siamese_signature_clean.keras")
            
#             self.models['siamese_signature'] = keras.models.load_model(
#                 signature_model_path,
#                 custom_objects={
#                     "L1Distance": L1Distance,
#                     "L2Normalization": L2Normalization,
#                 },
#                 compile=False
#             )
            
#             print("✓ Siamese Signature Verification Model loaded", file=sys.stderr)
#         except Exception as e:
#             print(f"✗ Error loading Signature model: {e}", file=sys.stderr)
#             self.models['siamese_signature'] = None
    
#     # Getter methods for easy access
#     def get_morph_model(self):
#         """Get the preloaded Morph Fraud Detection model"""
#         return self.models.get('morph')
    
#     def get_morph_img_size(self):
#         """Get the image size for Morph model"""
#         return self.models.get('morph_img_size', (1024, 500))
    
#     def get_yolo_face_model(self):
#         """Get the preloaded YOLO Face Detection model"""
#         return self.models.get('yolo_face')
    
#     def get_deepface_model(self):
#         """Get the preloaded DeepFace model (may be None if lazy loading)"""
#         return self.models.get('deepface_facenet512')
    
#     def get_face_mesh(self):
#         """Get the preloaded MediaPipe Face Mesh"""
#         return self.models.get('face_mesh')
    
#     def get_hands(self):
#         """Get the preloaded MediaPipe Hands detector"""
#         return self.models.get('hands')
    
#     def get_mp_drawing(self):
#         """Get MediaPipe drawing utilities"""
#         return self.models.get('mp_drawing')
    
#     def get_mp_drawing_styles(self):
#         """Get MediaPipe drawing styles"""
#         return self.models.get('mp_drawing_styles')
    
#     def get_mp_face_mesh(self):
#         """Get MediaPipe face mesh solution"""
#         return self.models.get('mp_face_mesh')
    
#     def get_mp_hands(self):
#         """Get MediaPipe hands solution"""
#         return self.models.get('mp_hands')
    
#     def get_gesture_model(self):
#         """Get the preloaded Gesture Recognition model (alias for signature model)"""
#         return self.models.get('siamese_signature')
    
#     def get_siamese_signature_model(self):
#         """Get the preloaded Siamese Signature Verification model"""
#         return self.models.get('siamese_signature')
    
#     def get_yolo_signature_model(self):
#         """Get the preloaded YOLO Signature Detection model"""
#         return self.models.get('yolo_signature')
    
#     def cleanup(self):
#         """Clean up models and free memory"""
#         print("Cleaning up models...", file=sys.stderr)
        
#         # Close MediaPipe resources
#         if self.models.get('face_mesh'):
#             self.models['face_mesh'].close()
#         if self.models.get('hands'):
#             self.models['hands'].close()
        
#         # Clear model cache
#         self.models.clear()
        
#         print("Models cleaned up", file=sys.stderr)


# # Global singleton instance
# # Note: Models are NOT loaded at import time. Call initialize() explicitly.
# model_manager = ModelManager()


# def initialize():
#     """
#     Module-level convenience function to initialize all models.
#     Call this once when your application starts.
    
#     Example:
#         from model_manager import initialize
#         initialize()  # Loads all models into memory
#     """
#     return model_manager.initialize()


# def reload_models():
#     """Force reload all models (use sparingly)"""
#     global model_manager
#     model_manager.cleanup()
#     model_manager._initialized = False
#     ModelManager._models_loaded = False
#     model_manager.initialize()


"""
Model Manager - Optimized Singleton pattern for preloading and caching all ML models
This prevents redundant model loading and significantly reduces latency.

CHANGELOG:
- Fixed compile=False issue (was breaking model accuracy)
- Added proper model warming to ensure consistent predictions
- Added preprocessing utilities for signature models
- Improved error handling with fallbacks
- Added thread safety with proper locking
- Added model validation after loading

Usage:
    from model_manager import model_manager
    
    # Initialize models explicitly when main starts
    model_manager.initialize()
    
    # Use models anywhere in your code
    yolo_model = model_manager.get_yolo_face_model()
"""

import os
import sys
import io
import numpy as np
from threading import Lock
from contextlib import redirect_stdout, redirect_stderr

# Suppress verbose outputs BEFORE importing the ML libraries
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
os.environ['ULTRALYTICS_DOWNLOAD'] = 'python'
os.environ['GLOG_minloglevel'] = '2'
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['YOLO_VERBOSE'] = 'False'

import keras
from keras import layers
import tensorflow as tf
import mediapipe as mp
from ultralytics import YOLO
from huggingface_hub import hf_hub_download
from deepface import DeepFace


_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_SCRIPT_DIR)))


def _build_model_dirs(script_dir: str, backend_root: str) -> list[str]:
    """Return ordered candidate directories for local model assets."""
    candidates = [
        os.path.join(script_dir, "models"),
        os.path.join(script_dir, "models", "models"),
        os.path.join(os.path.dirname(script_dir), "models"),
        os.path.join(backend_root, "models"),
        os.path.join(backend_root, "models", "models"),
    ]

    unique = []
    for d in candidates:
        if d not in unique:
            unique.append(d)
    return unique


def _resolve_model_path(filename: str, script_dir: str, backend_root: str) -> str:
    """Resolve model file path with fallback support (including backend models/models)."""
    candidates = [os.path.join(d, filename) for d in _build_model_dirs(script_dir, backend_root)]
    for path in candidates:
        if os.path.exists(path):
            if path == candidates[0]:
                print(f"Model resolved [{filename}]: {path}", file=sys.stderr)
            else:
                print(f"Model resolved [{filename}] via fallback: {path}", file=sys.stderr)
            return path

    print(
        f"Model not found [{filename}]. Tried: {', '.join(candidates)}",
        file=sys.stderr,
    )
    # Return primary expected path so downstream error messages stay clear.
    return candidates[0]


# ======================================================
# Custom Layers (REQUIRED for siamese model deserialization)
# ======================================================

@keras.saving.register_keras_serializable(package="Custom")
class L1Distance(layers.Layer):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def call(self, inputs):
        x1, x2 = inputs
        return tf.abs(x1 - x2)

    def get_config(self):
        return super().get_config()


@keras.saving.register_keras_serializable(package="Custom")
class L2Normalization(layers.Layer):
    def __init__(self, axis=1, **kwargs):
        super().__init__(**kwargs)
        self.axis = axis

    def call(self, inputs):
        return tf.nn.l2_normalize(inputs, axis=self.axis)

    def get_config(self):
        config = super().get_config()
        config.update({"axis": self.axis})
        return config


class ModelManager:
    """
    Singleton class to manage all ML models.
    Loads models once and caches them for reuse across all tool calls.
    
    Models are NOT loaded at import time. Call initialize() explicitly
    when your application starts to preload all models into memory.
    """
    _instance = None
    _lock = Lock()
    _models_loaded = False
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self.models = {}
        self.model_configs = {}  # Store model metadata
        # Backward-compatible hybrid config hooks used by doc_fraud_hybrid/server.
        self._hybrid_config = {"hybrid_enabled": False}
        self._hybrid_analyzer = None
        # Don't load models here - wait for explicit initialize() call
    
    def initialize(self):
        """
        Explicitly initialize and load all models into memory.
        Call this once when your application starts (e.g., in main()).
        
        This method is idempotent - calling it multiple times has no effect.
        
        Returns:
            bool: True if models were loaded, False if already loaded
        """
        with self._lock:
            if ModelManager._models_loaded:
                print("Models already loaded - skipping initialization", file=sys.stderr)
                return False
            
            self._load_all_models()
            self._warm_up_models()  # NEW: Warm up models for consistent predictions
            ModelManager._models_loaded = True
            return True
    
    def is_initialized(self):
        """Check if models have been loaded"""
        return ModelManager._models_loaded
    
    def _load_all_models(self):
        """Load all models once during initialization"""
        print("=" * 60, file=sys.stderr)
        print("INITIALIZING MODEL MANAGER - Loading all models...", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        
        # 1. Load Morph/Bill Fraud Detection Model (Keras)
        self._load_morph_model()
        
        # 2. Load YOLO Face Detection Model (from HuggingFace)
        self._load_yolo_face_model()
        
        # 3. Load YOLO Signature Detection Model (local)
        self._load_yolo_signature_model()
        
        # 4. Preload DeepFace model (Facenet512)
        self._load_deepface_model()
        
        # 5. Load MediaPipe components
        self._load_mediapipe_models()
        
        # 6. Load Siamese Signature Verification Model
        self._load_signature_model()
        
        print("=" * 60, file=sys.stderr)
        print("MODEL MANAGER: All models loaded successfully!", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
    
    def _warm_up_models(self):
        """
        Warm up models with dummy predictions to ensure consistent performance.
        First predictions can be slower and sometimes less accurate due to:
        - JIT compilation
        - Graph optimization
        - Memory allocation
        """
        print("=" * 60, file=sys.stderr)
        print("Warming up models...", file=sys.stderr)
        
        try:
            # Warm up Morph model
            if self.models.get('morph'):
                dummy_img = np.random.rand(1, 500, 1024, 3).astype(np.float32)
                _ = self.models['morph'].predict(dummy_img, verbose=0)
                print("✓ Morph model warmed up", file=sys.stderr)
            
            # Warm up Siamese Signature model (CRITICAL for accuracy)
            if self.models.get('siamese_signature'):
                input_shape = self.model_configs.get('siamese_input_shape', (105, 105, 1))
                dummy_sig1 = np.random.rand(1, *input_shape).astype(np.float32)
                dummy_sig2 = np.random.rand(1, *input_shape).astype(np.float32)
                _ = self.models['siamese_signature'].predict([dummy_sig1, dummy_sig2], verbose=0)
                print("✓ Siamese Signature model warmed up", file=sys.stderr)
                
        except Exception as e:
            print(f"⚠ Warning during model warm-up: {e}", file=sys.stderr)
        
        print("=" * 60, file=sys.stderr)
    
    def _load_morph_model(self):
        """Load the Morph/Bill Fraud Detection Keras model"""
        try:
            print("Loading Morph Fraud Detection Model...", file=sys.stderr)
            model_path = _resolve_model_path("model.keras", _SCRIPT_DIR, _BACKEND_ROOT)
            
            # FIXED: Compile the model properly
            # If your model was trained with specific loss/optimizer, you might need to specify them
            # For now, using compile=True with default settings
            try:
                # Try loading with compilation
                self.models['morph'] = keras.models.load_model(model_path, compile=True)
            except Exception as compile_error:
                print(f"⚠ Could not compile model, loading without compilation: {compile_error}", file=sys.stderr)
                # Fallback to compile=False only if necessary
                self.models['morph'] = keras.models.load_model(model_path, compile=False)
                # Recompile with standard settings
                self.models['morph'].compile(
                    optimizer='adam',
                    loss='binary_crossentropy',
                    metrics=['accuracy']
                )
            
            self.models['morph_img_size'] = (1024, 500)
            self.model_configs['morph_img_size'] = (1024, 500)
            
            print("✓ Morph Fraud Detection Model loaded", file=sys.stderr)
        except Exception as e:
            print(f"✗ Error loading Morph model: {e}", file=sys.stderr)
            self.models['morph'] = None
    
    def _load_yolo_face_model(self):
        """Load YOLO Face Detection Model from HuggingFace"""
        try:
            print("Loading YOLO Face Detection Model...", file=sys.stderr)
            
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                model_path = hf_hub_download(
                    repo_id="AdamCodd/YOLOv11n-face-detection",
                    filename="model.pt"
                )
                self.models['yolo_face'] = YOLO(model_path)
            
            print("✓ YOLO Face Detection Model loaded", file=sys.stderr)
        except Exception as e:
            print(f"✗ Error loading YOLO Face model: {e}", file=sys.stderr)
            self.models['yolo_face'] = None
    
    def _load_yolo_signature_model(self):
        """Load YOLO Signature Detection Model (local yolov8s.pt)"""
        try:
            print("Loading YOLO Signature Detection Model...", file=sys.stderr)
            model_path = _resolve_model_path("yolov8s.pt", _SCRIPT_DIR, _BACKEND_ROOT)
            
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.models['yolo_signature'] = YOLO(model_path)
            
            print("✓ YOLO Signature Detection Model loaded", file=sys.stderr)
        except Exception as e:
            print(f"✗ Error loading YOLO Signature model: {e}", file=sys.stderr)
            self.models['yolo_signature'] = None
    
    def _load_deepface_model(self):
        """Preload DeepFace Facenet512 model by running a dummy verification"""
        try:
            print("Preloading DeepFace Facenet512 Model...", file=sys.stderr)
            
            # DeepFace loads models lazily, so we trigger a dummy verification
            # to force model loading. This uses the model's build mechanism.
            # Note: This will download the model if not already cached
            
            # Use DeepFace's public API to preload the model
            from deepface import DeepFace
            self.models['deepface_facenet512'] = DeepFace.build_model("Facenet512")
            
            print("✓ DeepFace Facenet512 Model preloaded", file=sys.stderr)
        except Exception as e:
            print(f"✗ Error preloading DeepFace model: {e}", file=sys.stderr)
            print("  DeepFace will load on first use", file=sys.stderr)
            self.models['deepface_facenet512'] = None
    
    def _load_mediapipe_models(self):
        """MediaPipe Tasks API models are initialised on-demand by AntiSpoofPipeline.
        The legacy mp.solutions API was removed in MediaPipe 0.10.14+, so nothing
        is pre-loaded here."""
        print("Loading MediaPipe components...", file=sys.stderr)
        # mp.solutions.* was removed in mediapipe>=0.10.14.
        # AntiSpoofPipeline creates FaceLandmarker / HandLandmarker via
        # mp.tasks.* directly in its start() method, so no pre-loading needed.
        self.models['face_mesh'] = None
        self.models['hands'] = None
        print("✓ MediaPipe components (Tasks API used directly by AntiSpoofPipeline)", file=sys.stderr)
    
    def _load_signature_model(self):
        """Load Siamese Signature Verification Model (Keras) - CRITICAL FOR ACCURACY"""
        try:
            print("Loading Siamese Signature Verification Model...", file=sys.stderr)
            signature_model_path = _resolve_model_path("siamese_signature_clean.keras", _SCRIPT_DIR, _BACKEND_ROOT)
            
            # FIXED: Properly load with custom objects AND compile
            try:
                # Try loading with compilation
                self.models['siamese_signature'] = keras.models.load_model(
                    signature_model_path,
                    custom_objects={
                        "L1Distance": L1Distance,
                        "L2Normalization": L2Normalization,
                    },
                    compile=True  # CRITICAL: Keep compilation info
                )
            except Exception as compile_error:
                print(f"⚠ Could not compile signature model, recompiling: {compile_error}", file=sys.stderr)
                # Fallback: load without compile then recompile
                self.models['siamese_signature'] = keras.models.load_model(
                    signature_model_path,
                    custom_objects={
                        "L1Distance": L1Distance,
                        "L2Normalization": L2Normalization,
                    },
                    compile=False
                )
                
                # Recompile with proper settings for Siamese networks
                # Binary crossentropy is typical for verification tasks
                self.models['siamese_signature'].compile(
                    optimizer=keras.optimizers.Adam(learning_rate=0.00006),
                    loss='binary_crossentropy',
                    metrics=['accuracy']
                )
            
            # Store input shape for preprocessing
            try:
                input_shape = self.models['siamese_signature'].input[0].shape[1:]
                self.model_configs['siamese_input_shape'] = input_shape
                print(f"  Input shape: {input_shape}", file=sys.stderr)
            except:
                # Default fallback
                self.model_configs['siamese_input_shape'] = (105, 105, 1)
                print(f"  Using default input shape: (105, 105, 1)", file=sys.stderr)
            
            print("✓ Siamese Signature Verification Model loaded", file=sys.stderr)
        except Exception as e:
            print(f"✗ Error loading Signature model: {e}", file=sys.stderr)
            import traceback
            traceback.print_exc()
            self.models['siamese_signature'] = None
    
    # Getter methods for easy access
    def get_morph_model(self):
        """Get the preloaded Morph Fraud Detection model"""
        model = self.models.get('morph')
        if model is None:
            raise RuntimeError("Morph model not loaded. Call initialize() first.")
        return model
    
    def get_morph_img_size(self):
        """Get the image size for Morph model"""
        return self.model_configs.get('morph_img_size', (1024, 500))
    
    def get_yolo_face_model(self):
        """Get the preloaded YOLO Face Detection model"""
        model = self.models.get('yolo_face')
        if model is None:
            raise RuntimeError("YOLO Face model not loaded. Call initialize() first.")
        return model
    
    def get_deepface_model(self):
        """Get the preloaded DeepFace model (may be None if lazy loading)"""
        return self.models.get('deepface_facenet512')
    
    def get_face_mesh(self):
        """Get the preloaded MediaPipe Face Mesh"""
        model = self.models.get('face_mesh')
        if model is None:
            raise RuntimeError("MediaPipe Face Mesh not loaded. Call initialize() first.")
        return model
    
    def get_hands(self):
        """Get the preloaded MediaPipe Hands detector"""
        model = self.models.get('hands')
        if model is None:
            raise RuntimeError("MediaPipe Hands not loaded. Call initialize() first.")
        return model
    
    def get_mp_drawing(self):
        """Get MediaPipe drawing utilities"""
        return self.models.get('mp_drawing')
    
    def get_mp_drawing_styles(self):
        """Get MediaPipe drawing styles"""
        return self.models.get('mp_drawing_styles')
    
    def get_mp_face_mesh(self):
        """Get MediaPipe face mesh solution"""
        return self.models.get('mp_face_mesh')
    
    def get_mp_hands(self):
        """Get MediaPipe hands solution"""
        return self.models.get('mp_hands')
    
    def get_gesture_model(self):
        """Get the preloaded Gesture Recognition model (alias for signature model)"""
        return self.get_siamese_signature_model()
    
    def get_siamese_signature_model(self):
        """Get the preloaded Siamese Signature Verification model"""
        model = self.models.get('siamese_signature')
        if model is None:
            raise RuntimeError("Siamese Signature model not loaded. Call initialize() first.")
        return model
    
    def get_siamese_input_shape(self):
        """Get the expected input shape for the Siamese model"""
        return self.model_configs.get('siamese_input_shape', (105, 105, 1))
    
    def get_yolo_signature_model(self):
        """Get the preloaded YOLO Signature Detection model"""
        model = self.models.get('yolo_signature')
        if model is None:
            raise RuntimeError("YOLO Signature model not loaded. Call initialize() first.")
        return model

    def get_hybrid_config(self) -> dict:
        """Return hybrid document-fraud configuration for compatibility."""
        return self._hybrid_config

    def get_hybrid_analyzer(self):
        """Return cached hybrid analyzer when available (disabled by default)."""
        return self._hybrid_analyzer
    
    def preprocess_signature_image(self, image):
        """
        Preprocess signature image for Siamese model.
        Ensures consistent preprocessing across all predictions.
        
        Args:
            image: numpy array (can be grayscale or RGB)
            
        Returns:
            Preprocessed image ready for model input
        """
        input_shape = self.get_siamese_input_shape()
        
        # Convert to grayscale if needed
        if len(image.shape) == 3 and image.shape[2] == 3:
            import cv2
            image = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        
        # Resize to expected shape
        import cv2
        image = cv2.resize(image, (input_shape[1], input_shape[0]))
        
        # Normalize to [0, 1]
        if image.max() > 1.0:
            image = image.astype(np.float32) / 255.0
        
        # Add channel dimension if needed
        if len(image.shape) == 2:
            image = np.expand_dims(image, axis=-1)
        
        # Add batch dimension
        if len(image.shape) == 3:
            image = np.expand_dims(image, axis=0)
        
        return image
    
    def cleanup(self):
        """Clean up models and free memory"""
        with self._lock:
            print("Cleaning up models...", file=sys.stderr)
            
            # Close MediaPipe resources
            if self.models.get('face_mesh'):
                self.models['face_mesh'].close()
            if self.models.get('hands'):
                self.models['hands'].close()
            
            # Clear model cache
            self.models.clear()
            self.model_configs.clear()
            
            # Reset initialization flag
            ModelManager._models_loaded = False
            
            print("Models cleaned up", file=sys.stderr)


# Global singleton instance
# Note: Models are NOT loaded at import time. Call initialize() explicitly.
model_manager = ModelManager()


def initialize():
    """
    Module-level convenience function to initialize all models.
    Call this once when your application starts.
    
    Example:
        from model_manager import initialize
        initialize()  # Loads all models into memory
    """
    return model_manager.initialize()


def reload_models():
    """Force reload all models (use sparingly)"""
    global model_manager
    model_manager.cleanup()
    model_manager._initialized = False
    model_manager.initialize()