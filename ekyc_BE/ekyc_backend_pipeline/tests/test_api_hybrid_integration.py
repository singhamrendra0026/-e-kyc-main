import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path


def _load_server_module_with_stubs(*, hybrid_config, analyzer=None, analyzer_raises=False):
    class _MorphModel:
        def predict(self, img, verbose=0):
            _ = img, verbose
            return [[0.9]]

    class _ModelManagerObj:
        def get_hybrid_config(self):
            return hybrid_config

        def get_hybrid_analyzer(self):
            if analyzer_raises:
                raise RuntimeError("forced hybrid failure")
            return analyzer

        def get_morph_model(self):
            return _MorphModel()

    # Stub model_manager module
    model_manager_mod = types.ModuleType("model_manager")
    model_manager_mod.model_manager = _ModelManagerObj()
    model_manager_mod.initialize = lambda: None
    sys.modules["model_manager"] = model_manager_mod

    # Stub FastMCP
    fastmcp_mod = types.ModuleType("mcp.server.fastmcp")

    class _FastMCP:
        def __init__(self, name):
            self.name = name

    fastmcp_mod.FastMCP = _FastMCP
    sys.modules["mcp.server.fastmcp"] = fastmcp_mod

    # Stub mcp.server and stdio
    mcp_server_mod = types.ModuleType("mcp.server")

    class _Server:
        def __init__(self, name):
            self.name = name

        def list_tools(self):
            def deco(fn):
                return fn

            return deco

        def call_tool(self):
            def deco(fn):
                return fn

            return deco

        def create_initialization_options(self):
            return {}

        async def run(self, read_stream, write_stream, options):
            _ = read_stream, write_stream, options

    mcp_server_mod.Server = _Server
    sys.modules["mcp.server"] = mcp_server_mod

    stdio_mod = types.ModuleType("mcp.server.stdio")
    sys.modules["mcp.server.stdio"] = stdio_mod

    mcp_pkg = types.ModuleType("mcp")
    mcp_pkg.server = types.SimpleNamespace(stdio=stdio_mod)
    sys.modules["mcp"] = mcp_pkg

    # Stub mcp.types
    types_mod = types.ModuleType("mcp.types")

    class _Tool:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class _TextContent:
        def __init__(self, type, text):
            self.type = type
            self.text = text

    types_mod.Tool = _Tool
    types_mod.TextContent = _TextContent
    sys.modules["mcp.types"] = types_mod

    # Stub tools module used by server.py
    tools_mod = types.ModuleType("tools")
    tools_mod.yolo_face_detection = lambda p: {"path": p}
    tools_mod.deepface_recon = lambda a, b: {"same": True, "a": a, "b": b}
    tools_mod.detect_sign = lambda p: {"path": p}
    tools_mod.sign_verify = lambda a, b: {"ok": True}
    tools_mod.preprocess_image = lambda p: [[0]]
    tools_mod.anti_spoof = lambda: {"ok": True}
    sys.modules["tools"] = tools_mod

    server_path = (
        Path(__file__).resolve().parents[1]
        / "functions"
        / "internal_functions"
        / "tools"
        / "server.py"
    )

    mod_name = "_test_server_module"
    if mod_name in sys.modules:
        del sys.modules[mod_name]

    spec = importlib.util.spec_from_file_location(mod_name, str(server_path))
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_detect_document_fraud_hybrid_disabled_returns_cnn_payload():
    module = _load_server_module_with_stubs(hybrid_config={"hybrid_enabled": False})

    result_list = asyncio.run(
        module.call_tool("detect_document_fraud", {"image_path": "dummy.png"})
    )
    payload = json.loads(result_list[0].text)

    assert payload["label"] == "FAKE"
    assert payload["hybrid_enabled"] is False
    assert "score" in payload


def test_detect_document_fraud_hybrid_enabled_uses_analyzer_payload():
    class _Analyzer:
        def is_ready(self):
            return True

        def analyze(self, image_path):
            _ = image_path
            return {
                "score": 0.81,
                "label": "FRAUDULENT",
                "confidence": 0.88,
                "decision_margin": 0.16,
                "threshold": 0.65,
                "domain_scores": {"Visual": 0.8, "Structural": 0.9, "Textual": 0.7, "Biometric": 0.5},
                "feature_flags": ["VERY_HIGH_ELA"],
                "decision_reason": "Structural high-risk override",
                "total_execution_time_ms": 12.4,
                "successful_domains": ["Visual", "Structural", "Textual", "Biometric"],
                "failed_domains": [],
            }

    module = _load_server_module_with_stubs(
        hybrid_config={"hybrid_enabled": True},
        analyzer=_Analyzer(),
    )

    result_list = asyncio.run(
        module.call_tool("detect_document_fraud", {"image_path": "dummy.png"})
    )
    payload = json.loads(result_list[0].text)

    assert payload["hybrid_enabled"] is True
    assert payload["label"] == "FRAUDULENT"
    assert "domain_scores" in payload
    assert payload["decision_reason"] == "Structural high-risk override"


def test_detect_document_fraud_hybrid_failure_falls_back_to_cnn():
    module = _load_server_module_with_stubs(
        hybrid_config={"hybrid_enabled": True},
        analyzer=None,
        analyzer_raises=True,
    )

    result_list = asyncio.run(
        module.call_tool("detect_document_fraud", {"image_path": "dummy.png"})
    )
    payload = json.loads(result_list[0].text)

    assert payload["label"] == "FAKE"
    assert payload["hybrid_enabled"] is False
