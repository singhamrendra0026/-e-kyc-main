import model_manager as mm_module


def _new_manager():
    manager = mm_module.ModelManager()
    manager.models = {}
    manager._hybrid_config = None
    manager._hybrid_analyzer = None
    return manager


def test_hybrid_getters_return_none_gracefully_when_missing():
    manager = _new_manager()
    assert manager.get_structural_svm() is None
    assert manager.get_textual_rf() is None
    assert manager.get_biometric_rf() is None


def test_get_hybrid_analyzer_none_when_hybrid_disabled():
    manager = _new_manager()
    manager._hybrid_config = {"hybrid_enabled": False}
    assert manager.get_hybrid_analyzer() is None


def test_get_hybrid_analyzer_returns_cached_singleton(monkeypatch):
    manager = _new_manager()
    manager._hybrid_config = {
        "hybrid_enabled": True,
        "weights": {"visual": 0.5, "structural": 0.3, "textual": 0.15, "biometric": 0.05},
        "inconclusive_lower": 0.45,
        "inconclusive_upper": 0.65,
        "structural_high_risk_threshold": 0.9,
        "textual_high_risk_threshold": 0.85,
        "model_paths": {"svm_structural": None, "rf_textual": None, "rf_biometric": None},
    }

    created = {"count": 0}

    class DummyAnalyzer:
        def __init__(self, model_manager):
            _ = model_manager
            created["count"] += 1

    import functions.internal_functions.tools.doc_fraud_hybrid as hybrid_module

    monkeypatch.setattr(hybrid_module, "HybridDocumentFraudAnalyzer", DummyAnalyzer)

    a1 = manager.get_hybrid_analyzer()
    a2 = manager.get_hybrid_analyzer()
    assert a1 is a2
    assert created["count"] == 1


def test_load_all_models_skips_domain_classifiers_when_disabled(monkeypatch):
    manager = _new_manager()
    manager._hybrid_config = {"hybrid_enabled": False}

    monkeypatch.setattr(manager, "_load_morph_model", lambda: None)
    monkeypatch.setattr(manager, "_load_yolo_face_model", lambda: None)
    monkeypatch.setattr(manager, "_load_yolo_signature_model", lambda: None)
    monkeypatch.setattr(manager, "_load_deepface_model", lambda: None)
    monkeypatch.setattr(manager, "_load_mediapipe_models", lambda: None)
    monkeypatch.setattr(manager, "_load_signature_model", lambda: None)

    called = {"count": 0}

    def _domain_loader():
        called["count"] += 1

    monkeypatch.setattr(manager, "_load_domain_classifiers", _domain_loader)

    manager._load_all_models()
    assert called["count"] == 0


def test_load_all_models_calls_domain_classifiers_when_enabled(monkeypatch):
    manager = _new_manager()
    manager._hybrid_config = {"hybrid_enabled": True}

    monkeypatch.setattr(manager, "_load_morph_model", lambda: None)
    monkeypatch.setattr(manager, "_load_yolo_face_model", lambda: None)
    monkeypatch.setattr(manager, "_load_yolo_signature_model", lambda: None)
    monkeypatch.setattr(manager, "_load_deepface_model", lambda: None)
    monkeypatch.setattr(manager, "_load_mediapipe_models", lambda: None)
    monkeypatch.setattr(manager, "_load_signature_model", lambda: None)

    called = {"count": 0}

    def _domain_loader():
        called["count"] += 1

    monkeypatch.setattr(manager, "_load_domain_classifiers", _domain_loader)

    manager._load_all_models()
    assert called["count"] == 1
