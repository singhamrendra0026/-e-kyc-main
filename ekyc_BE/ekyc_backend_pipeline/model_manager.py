"""
Model Manager - Singleton pattern for preloading and caching all ML models
This prevents redundant model loading and significantly reduces latency.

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
import pickle
from threading import Lock
from contextlib import redirect_stdout, redirect_stderr

# Suppress verbose outputs BEFORE importing the ML libraries
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
os.environ['ULTRALYTICS_DOWNLOAD'] = 'python'
os.environ['GLOG_minloglevel'] = '2'
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'
os.environ['YOLO_VERBOSE'] = 'False'
os.environ['KERAS_BACKEND'] = 'torch'

import keras
from keras import layers
import tensorflow as tf
import mediapipe as mp
from ultralytics import YOLO
from huggingface_hub import hf_hub_download
from deepface import DeepFace


_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def _build_model_dirs(script_dir: str) -> list[str]:
    """Return ordered candidate directories for local model assets."""
    candidates = [
        os.path.join(script_dir, "models"),
        os.path.join(script_dir, "models", "models"),
    ]

    unique = []
    for d in candidates:
        if d not in unique:
            unique.append(d)
    return unique


def _resolve_model_path(filename: str, script_dir: str) -> str:
    """Resolve model file path with fallback support (including models/models)."""
    candidates = [os.path.join(d, filename) for d in _build_model_dirs(script_dir)]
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
        self._hybrid_config = None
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
            
            # Validate and cache hybrid fraud detection configuration
            from pathlib import Path
            from functions.internal_functions.tools.config_validator import validate_hybrid_config
            self._hybrid_config = validate_hybrid_config(Path(_SCRIPT_DIR))

            self._load_all_models()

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

        # 7. Load optional hybrid domain classifiers (only when enabled)
        if (self._hybrid_config or {}).get("hybrid_enabled", False):
            self._load_domain_classifiers()
        else:
            self.models['svm_structural'] = None
            self.models['rf_textual'] = None
            self.models['rf_biometric'] = None
        
        print("=" * 60, file=sys.stderr)
        print("MODEL MANAGER: All models loaded successfully!", file=sys.stderr)
        print("=" * 60, file=sys.stderr)

    def _load_domain_classifiers(self):
        """Load optional hybrid domain classifiers (SVM/RF) from local model files."""
        print("Loading Hybrid Domain Classifiers...", file=sys.stderr)

        model_filenames = (self._hybrid_config or {}).get("model_filenames", {})
        targets = {
            'svm_structural': model_filenames.get('svm_structural', 'svm_structural.pkl'),
            'rf_textual': model_filenames.get('rf_textual', 'rf_textual.pkl'),
            'rf_biometric': model_filenames.get('rf_biometric', 'rf_biometric.pkl'),
        }

        for key, filename in targets.items():
            try:
                model_path = _resolve_model_path(filename, _SCRIPT_DIR)
                if not os.path.exists(model_path):
                    print(f"- Hybrid classifier missing [{key}]: {model_path}", file=sys.stderr)
                    self.models[key] = None
                    continue
                with open(model_path, 'rb') as f:
                    self.models[key] = pickle.load(f)
                print(f"✓ Hybrid classifier loaded [{key}]", file=sys.stderr)
            except Exception as e:
                print(f"✗ Error loading hybrid classifier [{key}]: {e}", file=sys.stderr)
                self.models[key] = None
    
    def _load_morph_model(self):
        """Load the Morph/Bill Fraud Detection Keras model"""
        try:
            print("Loading Morph Fraud Detection Model...", file=sys.stderr)
            model_path = _resolve_model_path("model.keras", _SCRIPT_DIR)
            
            self.models['morph'] = keras.models.load_model(model_path, compile=False)
            self.models['morph_img_size'] = (1024, 500)
            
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
            model_path = _resolve_model_path("yolov8s.pt", _SCRIPT_DIR)
            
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
        """Load Siamese Signature Verification Model (Keras)"""
        try:
            print("Loading Siamese Signature Verification Model...", file=sys.stderr)
            signature_model_path = _resolve_model_path("siamese_signature_clean.keras", _SCRIPT_DIR)
            
            self.models['siamese_signature'] = keras.models.load_model(
                signature_model_path,
                custom_objects={
                    "L1Distance": L1Distance,
                    "L2Normalization": L2Normalization,
                },
                compile=False
            )
            
            print("✓ Siamese Signature Verification Model loaded", file=sys.stderr)
        except Exception as e:
            print(f"✗ Error loading Signature model: {e}", file=sys.stderr)
            self.models['siamese_signature'] = None
    
    # Getter methods for easy access
    def get_morph_model(self):
        """Get the preloaded Morph Fraud Detection model"""
        return self.models.get('morph')
    
    def get_morph_img_size(self):
        """Get the image size for Morph model"""
        return self.models.get('morph_img_size', (1024, 500))
    
    def get_yolo_face_model(self):
        """Get the preloaded YOLO Face Detection model"""
        return self.models.get('yolo_face')
    
    def get_deepface_model(self):
        """Get the preloaded DeepFace model (may be None if lazy loading)"""
        return self.models.get('deepface_facenet512')
    
    def get_face_mesh(self):
        """Get the preloaded MediaPipe Face Mesh"""
        return self.models.get('face_mesh')
    
    def get_hands(self):
        """Get the preloaded MediaPipe Hands detector"""
        return self.models.get('hands')
    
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
        return self.models.get('siamese_signature')
    
    def get_siamese_signature_model(self):
        """Get the preloaded Siamese Signature Verification model"""
        return self.models.get('siamese_signature')
    
    def get_yolo_signature_model(self):
        """Get the preloaded YOLO Signature Detection model"""
        return self.models.get('yolo_signature')

    def get_structural_svm(self):
        """Get the optional Structural SVM classifier for hybrid document fraud analysis."""
        return self.models.get('svm_structural')

    def get_textual_rf(self):
        """Get the optional Textual RandomForest classifier for hybrid document fraud analysis."""
        return self.models.get('rf_textual')

    def get_biometric_rf(self):
        """Get the optional Biometric RandomForest classifier for hybrid document fraud analysis."""
        return self.models.get('rf_biometric')

    def get_hybrid_config(self) -> dict:
        """Get the validated hybrid document fraud detection configuration."""
        return self._hybrid_config

    def get_hybrid_analyzer(self):
        """Get a cached HybridDocumentFraudAnalyzer instance, creating it on first use."""
        if not self._hybrid_config:
            return None
        if not self._hybrid_config.get("hybrid_enabled", False):
            return None
        if self._hybrid_analyzer is None:
            from functions.internal_functions.tools.doc_fraud_hybrid import HybridDocumentFraudAnalyzer

            self._hybrid_analyzer = HybridDocumentFraudAnalyzer(self)
        return self._hybrid_analyzer

    def cleanup(self):
        """Clean up models and free memory"""
        print("Cleaning up models...", file=sys.stderr)
        
        # Close MediaPipe resources
        if self.models.get('face_mesh'):
            self.models['face_mesh'].close()
        if self.models.get('hands'):
            self.models['hands'].close()
        
        # Clear model cache
        self.models.clear()
        self._hybrid_analyzer = None
        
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
    ModelManager._models_loaded = False
    model_manager.initialize()