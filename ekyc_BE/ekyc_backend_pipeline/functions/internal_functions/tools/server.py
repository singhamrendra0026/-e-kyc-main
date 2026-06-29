import sys
import warnings
import os

# Suppress MediaPipe verbose graph output (MUST be before any mediapipe import)
os.environ['GLOG_minloglevel'] = '2'
os.environ['GLOG_logtostderr'] = '0'

# Suppress TensorFlow warnings
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'
os.environ['YOLO_VERBOSE'] = 'False'

# Suppress other warnings
warnings.filterwarnings("ignore")

import logging
logging.getLogger("tensorflow").setLevel(logging.ERROR)
logging.getLogger("yolov8").setLevel(logging.ERROR)
logging.getLogger("mediapipe").setLevel(logging.ERROR)

# =========================================================================
# Initialize model_manager FIRST - loads all models into memory once
# =========================================================================
from model_manager import model_manager, initialize as initialize_models

print("🚀 MCP Server starting - initializing models...", file=sys.stderr)
initialize_models()  # Preload all models for this server process
print("✅ MCP Server - all models loaded", file=sys.stderr)

# =========================================================================
# NOW import everything else
# =========================================================================
from mcp.server.fastmcp import FastMCP
import json


def _env_float(name: str, default: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
    raw = os.getenv(name, "").strip()
    try:
        value = float(raw) if raw else default
    except Exception:
        value = default
    return max(min_value, min(max_value, value))


def _cnn_doc_fraud_result(image_path: str) -> dict:
    """Legacy CNN-only document fraud scoring path (backward-compatible)."""
    morph_model = model_manager.get_morph_model()
    if morph_model is None:
        return {"error": "Morph model not loaded"}

    img = preprocess_image(image_path)
    score = float(morph_model.predict(img, verbose=0)[0][0])
    fraud_threshold = _env_float("DOC_FRAUD_THRESHOLD", 0.5)
    is_fake = score >= fraud_threshold
    confidence = score if is_fake else (1.0 - score)

    return {
        "score": score,
        "label": "FAKE" if is_fake else "REAL",
        "confidence": round(confidence, 4),
        "decision_margin": round(abs(score - fraud_threshold), 4),
        "threshold": round(fraud_threshold, 4),
    }

mcp = FastMCP('mcp_server')

# Force Immediate Flush after each write:
original_write = sys.stdout.write
def flushed_write(data):
    result = original_write(data)
    sys.stdout.flush()
    return result
sys.stdout.write = flushed_write

try:
    from mcp.server import Server
    from mcp.types import Tool, TextContent
    import mcp.server.stdio
except ImportError:
    print("Error: MCP SDK not installed. Install with: pip install mcp")
    sys.exit(1)

# Import tools AFTER all suppressions are set and models are loaded
from tools import yolo_face_detection, deepface_recon, detect_sign, sign_verify, preprocess_image
try:
    from tools import anti_spoof
except ImportError:
    anti_spoof = None  # Optional: used only for run_pipeline (CLI/local camera)

server = Server("ekyc-server")


# -------------------------------------------------
# Tool Registration
# -------------------------------------------------
@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="detect_sign",
            description="Detect and extract signature from a document using YOLO",
            inputSchema={
                "type": "object",
                "properties": {
                    "image_path": {
                        "type": "string",
                        "description": "Path to the document image"
                    }
                },
                "required": ["image_path"]
            }
        ),
        Tool(
            name="sign_verify",
            description="Verify two signatures using Siamese neural network",
            inputSchema={
                "type": "object",
                "properties": {
                    "reference_signature_path": {
                        "type": "string",
                        "description": "Path to reference (genuine) signature"
                    },
                    "query_signature_path": {
                        "type": "string",
                        "description": "Path to signature to be verified"
                    }
                },
                "required": [
                    "reference_signature_path",
                    "query_signature_path"
                ]
            }
        ),
        Tool(
            name="detect_the_face",
            description="Detect and extract face from ID image using YOLO",
            inputSchema={
                "type": "object",
                "properties": {
                    "image_path": {
                        "type": "string",
                        "description": "Path to the ID image"
                    }
                },
                "required": ["image_path"]
            }
        ),
        Tool(
            name="match_faces",
            description="Compare two faces to verify if they belong to the same person",
            inputSchema={
                "type": "object",
                "properties": {
                    "id_image_path": {
                        "type": "string",
                        "description": "Path to the ID face image"
                    },
                    "selfie_image_path": {
                        "type": "string",
                        "description": "Path to the selfie image"
                    }
                },
                "required": ["id_image_path", "selfie_image_path"]
            }
        ),
        Tool(
            name="run_pipeline",
            description="Execute the face and hand tracking pipeline with live camera input",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="request_anti_spoof_ui",
            description="Request the frontend to open the anti-spoof/liveness verification UI (browser camera). Use this when the user wants liveness verification in a web context.",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="detect_document_fraud",
            description="Detect whether a document is genuine or fraudulent/tampered (supports ID cards, utility bills, bank statements, certificates, and other identity documents)",
            inputSchema={
                "type": "object",
                "properties": {
                    "image_path": {"type": "string"}
                },
                "required": ["image_path"]
            }
        )
    ]

@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "detect_the_face":
        result = yolo_face_detection(arguments["image_path"])
        return [
            TextContent(
                type="text",
                text=json.dumps(result)
            )
        ]
    elif name == "match_faces":
        result = deepface_recon(
            arguments["id_image_path"],
            arguments["selfie_image_path"]
        )
        return [
            TextContent(
                type="text",
                text=json.dumps({"result": result})
            )
        ]
    elif name == "detect_sign":
        result = detect_sign(arguments["image_path"])
        return [
            TextContent(
                type="text",
                text=json.dumps(result)
            )
        ]

    elif name == "sign_verify":
        result = sign_verify(
            arguments["reference_signature_path"],
            arguments["query_signature_path"]
        )
        return [
            TextContent(
                type="text",
                text=json.dumps(result)
            )
        ]
    elif name == "run_pipeline":
        if anti_spoof is None:
            return [TextContent(
                type="text",
                text=json.dumps({"error": "Anti-spoof (local camera) is not available. Use the web UI for liveness verification."})
            )]
        try:
            result = anti_spoof()
            if result is None:
                return [TextContent(
                    type="text",
                    text=json.dumps({"error": "Anti-spoofing returned no result (camera may not be accessible)"})
                )]
            return [TextContent(
                type="text",
                text=json.dumps({"result": result})
            )]
        except Exception as e:
            return [TextContent(
                type="text",
                text=json.dumps({"error": f"Anti-spoofing failed: {str(e)}"})
            )]
    elif name == "request_anti_spoof_ui":
        return [TextContent(
            type="text",
            text=json.dumps({
                "trigger": "anti_spoof",
                "message": "Opening liveness verification. Please follow the on-screen instructions."
            })
        )]
    elif name == "detect_document_fraud":
        try:
            image_path = arguments["image_path"]
            config = model_manager.get_hybrid_config() or {}

            # Default behavior remains unchanged unless hybrid is explicitly enabled.
            if not config.get("hybrid_enabled", False):
                result = _cnn_doc_fraud_result(image_path)
                if "error" not in result:
                    result["hybrid_enabled"] = False
                return [TextContent(type="text", text=json.dumps(result))]

            try:
                analyzer = model_manager.get_hybrid_analyzer()
                if analyzer is not None and analyzer.is_ready():
                    hybrid_result = analyzer.analyze(image_path)

                    # Keep the standard top-level keys and add hybrid metadata.
                    result = {
                        "score": hybrid_result.get("score", 0.5),
                        "label": hybrid_result.get("label", "INCONCLUSIVE"),
                        "confidence": hybrid_result.get("confidence", 0.0),
                        "decision_margin": hybrid_result.get("decision_margin", 0.0),
                        "threshold": hybrid_result.get("threshold", _env_float("DOC_FRAUD_THRESHOLD", 0.5)),
                        "domain_scores": hybrid_result.get("domain_scores", {}),
                        "feature_flags": hybrid_result.get("feature_flags", []),
                        "decision_reason": hybrid_result.get("decision_reason", "Hybrid ensemble"),
                        "total_execution_time_ms": hybrid_result.get("total_execution_time_ms", 0.0),
                        "successful_domains": hybrid_result.get("successful_domains", []),
                        "failed_domains": hybrid_result.get("failed_domains", []),
                        "hybrid_enabled": True,
                    }
                else:
                    result = _cnn_doc_fraud_result(image_path)
                    if "error" not in result:
                        result["hybrid_enabled"] = False
            except Exception as hybrid_error:
                logging.exception("Hybrid document fraud path failed; falling back to CNN-only", exc_info=hybrid_error)
                result = _cnn_doc_fraud_result(image_path)
                if "error" not in result:
                    result["hybrid_enabled"] = False

            return [TextContent(type="text", text=json.dumps(result))]

        except Exception as e:
            return [TextContent(type="text", text=json.dumps({"error": str(e)}))]
    
    return [
        TextContent(
            type="text",
            text=json.dumps({"error": f"Unknown tool: {name}"})
        )
    ]

# -------------------------------------------------
# MCP stdio Entry Point
# -------------------------------------------------

async def main():
    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options()
        )

if __name__ == "__main__":
    import asyncio, traceback
    try:
        asyncio.run(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
