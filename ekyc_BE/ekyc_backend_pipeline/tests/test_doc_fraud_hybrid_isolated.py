import numpy as np

from functions.internal_functions.tools.doc_fraud_hybrid import (
    BiometricDomainExtractor,
    DomainResult,
    EnsembleFuser,
    HybridDocumentFraudAnalyzer,
    StructuralDomainExtractor,
    TextualDomainExtractor,
    VisualDomainExtractor,
)


class DummyCNN:
    def __init__(self, score=0.8):
        self.score = score

    def predict(self, arr, verbose=0):
        _ = verbose
        batch = arr.shape[0]
        return np.array([[self.score] for _ in range(batch)], dtype=np.float32)


class DummyProbaModel:
    def __init__(self, score=0.6):
        self.score = score

    def predict_proba(self, arr):
        _ = arr
        return np.array([[1.0 - self.score, self.score]], dtype=np.float32)


class DummyTensor:
    def __init__(self, arr):
        self._arr = np.array(arr)

    def cpu(self):
        return self

    def numpy(self):
        return self._arr


class DummyBoxes:
    def __init__(self):
        self.xyxy = DummyTensor([[10, 10, 70, 80]])
        self.conf = DummyTensor([0.95])


class DummyYoloResult:
    def __init__(self):
        self.boxes = DummyBoxes()


class DummyYolo:
    def __call__(self, image):
        _ = image
        return [DummyYoloResult()]


class DummyModelManager:
    def __init__(self, hybrid_config=None, morph_score=0.8):
        self._morph = DummyCNN(score=morph_score)
        self._yolo = DummyYolo()
        self._config = hybrid_config or {
            "weights": {
                "visual": 0.5,
                "structural": 0.3,
                "textual": 0.15,
                "biometric": 0.05,
            },
            "inconclusive_lower": 0.45,
            "inconclusive_upper": 0.65,
            "structural_high_risk_threshold": 0.90,
            "textual_high_risk_threshold": 0.85,
            "model_paths": {
                "svm_structural": None,
                "rf_textual": None,
                "rf_biometric": None,
            },
        }

    def get_morph_model(self):
        return self._morph

    def get_morph_img_size(self):
        return (1024, 500)

    def get_yolo_face_model(self):
        return self._yolo

    def get_hybrid_config(self):
        return self._config

    def get_structural_svm(self):
        return None

    def get_textual_rf(self):
        return None

    def get_biometric_rf(self):
        return None


def _dummy_image():
    # Text-like black blocks on white background with a face-like colored region.
    img = np.full((160, 240, 3), 255, dtype=np.uint8)
    img[20:40, 20:100] = (0, 0, 0)
    img[50:70, 25:130] = (0, 0, 0)
    img[80:100, 30:110] = (0, 0, 0)
    img[15:95, 12:90] = (180, 160, 140)
    return img


class TestDomainResult:
    def test_to_dict_and_explanation(self):
        result = DomainResult(
            domain_name="Visual",
            score=0.81,
            confidence=0.77,
            feature_flags=["HIGH"],
            success=True,
        )
        out = result.to_dict()
        assert out["domain_name"] == "Visual"
        assert "high risk" in result.get_explanation().lower()
        assert result.is_high_risk(threshold=0.75) is True

    def test_error_explanation(self):
        result = DomainResult(
            domain_name="Structural",
            score=0.5,
            confidence=0.0,
            error="missing_model",
            success=False,
        )
        assert "unavailable" in result.get_explanation().lower()


class TestExtractors:
    def test_visual_extractor_uses_model_prediction(self):
        mm = DummyModelManager()
        ex = VisualDomainExtractor(mm, weight=0.5)
        result = ex.analyze(_dummy_image())
        assert result.success is True
        assert result.score == np.float32(0.8)

    def test_structural_extractor_runs_heuristic(self):
        mm = DummyModelManager()
        ex = StructuralDomainExtractor(mm, mm.get_hybrid_config(), weight=0.3)
        result = ex.analyze(_dummy_image())
        assert result.success is True
        assert 0.0 <= result.score <= 1.0

    def test_textual_extractor_runs_heuristic(self):
        mm = DummyModelManager()
        ex = TextualDomainExtractor(mm, mm.get_hybrid_config(), weight=0.15)
        result = ex.analyze(_dummy_image())
        assert result.success is True
        assert 0.0 <= result.score <= 1.0

    def test_biometric_extractor_detects_face(self):
        mm = DummyModelManager()
        ex = BiometricDomainExtractor(mm, mm.get_hybrid_config(), weight=0.05)
        result = ex.analyze(_dummy_image())
        assert result.success is True
        assert result.features.get("face_detected") == 1.0

    def test_extractors_use_manager_provided_classifiers(self):
        class WithClassifiers(DummyModelManager):
            def get_structural_svm(self):
                return DummyProbaModel(score=0.91)

            def get_textual_rf(self):
                return DummyProbaModel(score=0.82)

            def get_biometric_rf(self):
                return DummyProbaModel(score=0.77)

        mm = WithClassifiers()
        img = _dummy_image()

        s = StructuralDomainExtractor(mm, mm.get_hybrid_config(), weight=0.3).analyze(img)
        t = TextualDomainExtractor(mm, mm.get_hybrid_config(), weight=0.15).analyze(img)
        b = BiometricDomainExtractor(mm, mm.get_hybrid_config(), weight=0.05).analyze(img)

        assert s.score == np.float32(0.91)
        assert t.score == np.float32(0.82)
        assert b.score == np.float32(0.77)


class TestEnsembleFuser:
    def test_weighted_fusion_success(self):
        config = DummyModelManager().get_hybrid_config()
        fuser = EnsembleFuser(config)
        results = [
            DomainResult("Visual", 0.6, 0.9),
            DomainResult("Structural", 0.7, 0.9),
            DomainResult("Textual", 0.4, 0.9),
            DomainResult("Biometric", 0.5, 0.9),
        ]
        fused = fuser.fuse(results)
        assert "score" in fused
        assert fused["threshold"] == 0.65

    def test_two_high_risk_domains_force_fraudulent(self):
        config = DummyModelManager().get_hybrid_config()
        fuser = EnsembleFuser(config)
        results = [
            DomainResult("Visual", 0.9, 0.9),
            DomainResult("Structural", 0.8, 0.9),
            DomainResult("Textual", 0.2, 0.9),
            DomainResult("Biometric", 0.2, 0.9),
        ]
        fused = fuser.fuse(results)
        assert fused["label"] == "FRAUDULENT"


class TestHybridAnalyzer:
    def test_analyze_image_returns_required_keys(self):
        analyzer = HybridDocumentFraudAnalyzer(DummyModelManager())
        result = analyzer.analyze_image(_dummy_image())
        required = {
            "score",
            "label",
            "confidence",
            "decision_margin",
            "threshold",
            "domain_scores",
            "feature_flags",
            "decision_reason",
            "total_execution_time_ms",
            "successful_domains",
            "failed_domains",
        }
        assert required.issubset(result.keys())

    def test_is_ready_true_when_heuristic_domains_available(self):
        class EmptyManager(DummyModelManager):
            def get_morph_model(self):
                return None

            def get_yolo_face_model(self):
                return None

        analyzer = HybridDocumentFraudAnalyzer(EmptyManager())
        # Structural/Textual still use heuristics, so analyzer is still ready.
        assert analyzer.is_ready() is True
