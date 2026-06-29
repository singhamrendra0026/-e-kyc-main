"""
Document Fraud Detection Tool - Uses PERSISTENT MCP server to avoid reloading models.
The MCP server is initialized ONCE and reused for all subsequent calls.
"""
import os
import json
import time
import asyncio
import sys
import logging
from typing import Optional
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from audit_sink import log_audit_event


logger = logging.getLogger(__name__)


def _env_float(name: str, default: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
    raw = os.getenv(name, "").strip()
    try:
        value = float(raw) if raw else default
    except Exception:
        value = default
    return max(min_value, min(max_value, value))


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "y", "on")


def _should_structural_override(feature_flags: list[str]) -> bool:
    """Escalate to INCONCLUSIVE when strong structural tampering markers are present."""
    if not feature_flags:
        return False
    forced_flags = {"VERY_HIGH_ELA", "HIGH_STRUCTURAL_RISK"}
    return any(flag in forced_flags for flag in feature_flags)


def _format_hybrid_breakdown(
    domain_scores: dict,
    feature_flags: list[str],
    decision_reason: str,
) -> str:
    """Build a readable domain-level hybrid analysis section."""

    def _score_text(score):
        try:
            return f"{float(score) * 100:.0f}% fraud likelihood"
        except Exception:
            return "N/A"

    visual_score = domain_scores.get("Visual")
    structural_score = domain_scores.get("Structural")
    textual_score = domain_scores.get("Textual")
    biometric_score = domain_scores.get("Biometric")

    structural_flags = [
        flag for flag in feature_flags
        if any(key in flag for key in ("STRUCT", "ELA", "NOISE", "SHARPNESS"))
    ]
    textual_flags = [
        flag for flag in feature_flags
        if "TEXT" in flag or "ALIGN" in flag or "SPACING" in flag
    ]

    structural_warn = " ⚠️ HIGH" if isinstance(structural_score, (int, float)) and structural_score >= 0.9 else ""

    lines = [
        "Analysis Breakdown:",
        f"├─ Visual Analysis: {_score_text(visual_score)}",
        f"├─ Structural Analysis: {_score_text(structural_score)}{structural_warn}",
    ]
    if structural_flags:
        lines.append(f"│  └─ Detected: {', '.join(structural_flags)}")

    lines.append(f"├─ Text Layout Analysis: {_score_text(textual_score)}")
    if textual_flags:
        lines.append(f"│  └─ Detected: {', '.join(textual_flags)}")

    lines.append(f"└─ Biometric Analysis: {_score_text(biometric_score)}")
    lines.append("")
    lines.append(f"Decision Reason: {decision_reason or 'Hybrid ensemble output'}")
    return "\n".join(lines)


class DocumentFraudDetectionAgent:
    """
    Singleton wrapper class to manage MCP session for document fraud detection.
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
        if DocumentFraudDetectionAgent._initialized and self.session is not None:
            print("✅ MCP Session already initialized for Document Fraud Detection (reusing)")
            return
        
        print("🚀 Starting MCP server for Document Fraud Detection (loading models)...")
        
        self.exit_stack = AsyncExitStack()
        
        script_dir = os.path.dirname(os.path.abspath(__file__))
        tools_path = os.path.join(script_dir, "tools")
        server_path = os.path.join(tools_path, "server.py")
        # main2 directory (where model_manager.py lives)
        main2_path = os.path.dirname(os.path.dirname(script_dir))
        python_exe = sys.executable

        env = os.environ.copy()
        # Include BOTH tools path AND main2 path so server.py can import model_manager
        env['PYTHONPATH'] = tools_path + os.pathsep + main2_path + os.pathsep + env.get('PYTHONPATH', '')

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
        DocumentFraudDetectionAgent._initialized = True
        print("✅ MCP Session initialized for Document Fraud Detection (models loaded)")

    async def detect_document_fraud(self, image_path: str) -> dict:
        """Detect fraud in document images using morph detection."""
        try:
            print(f"🔍 Analyzing document: {image_path}")
            result = await self.session.call_tool(
                "detect_document_fraud",
                arguments={"image_path": image_path}
            )
            if result.content and len(result.content) > 0:
                print(f"✅ Document analysis completed")
                return json.loads(result.content[0].text)
            return {"error": "No result from fraud detection"}
        except Exception as e:
            print(f"❌ Document fraud detection error: {e}")
            return {"error": f"Document fraud detection failed: {str(e)}"}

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
                DocumentFraudDetectionAgent._initialized = False


# Global singleton instance
_agent_instance: Optional[DocumentFraudDetectionAgent] = None


async def get_agent() -> DocumentFraudDetectionAgent:
    """Get or create the singleton agent instance"""
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = DocumentFraudDetectionAgent()
    if not DocumentFraudDetectionAgent._initialized:
        await _agent_instance.initialize()
    return _agent_instance


async def document_fraud_detection_tool(document_image: str):
    """
    Detect fraud in a document image using morph detection.
    
    Uses a PERSISTENT MCP server - models are loaded once on first call,
    then reused for all subsequent calls (no reloading delay).
    
    Args:
        document_image: Path to the document image to analyze
        
    Returns:
        A formatted string with the fraud detection result
    """
    from main2 import _current_ekyc_session
    session = _current_ekyc_session.get()
    if session is not None:
        session.set_current_service("document_fraud")

    start = time.time()
    
    try:
        # Get persistent agent (initializes only on first call)
        agent = await get_agent()
        
        # Analyze the document for fraud
        print("\n📄 Analyzing document for fraud/morphing...")
        result = await agent.detect_document_fraud(document_image)
        print(f"Result: {result}")
        
        # Extract detection results
        if "error" in result:
            error_msg = f"\n❌ Document analysis failed: {result['error']}\n"
            return error_msg
        
        # Extract values based on response structure
        score = float(result.get('score', result.get('confidence', 0)))
        label = str(result.get('label', result.get('prediction', 'UNKNOWN'))).upper()
        confidence = float(result.get('confidence', score))
        threshold = float(result.get('threshold', _env_float('DOC_FRAUD_THRESHOLD', 0.5)))
        decision_margin = float(result.get('decision_margin', abs(score - threshold)))

        domain_scores = result.get('domain_scores') if isinstance(result.get('domain_scores'), dict) else None
        feature_flags = result.get('feature_flags') if isinstance(result.get('feature_flags'), list) else []
        decision_reason = str(result.get('decision_reason', ''))

        high_conf = _env_float('DOC_CONFIDENCE_HIGH', 0.85)
        medium_conf = _env_float('DOC_CONFIDENCE_MEDIUM', 0.70)
        review_margin = _env_float('DOC_REVIEW_MARGIN', 0.10)

        if confidence >= high_conf:
            confidence_level = "High"
        elif confidence >= medium_conf:
            confidence_level = "Medium"
        else:
            confidence_level = "Low"
        
        stop = time.time()
        diff = stop - start
        
        print(f"\n")
        print(f"FINAL RESULT:")
        
        # Legacy behavior remains unchanged unless hybrid metadata is present.
        if domain_scores is None:
            # Treat scores close to threshold as uncertain and require manual review.
            if decision_margin < review_margin:
                result_str = (
                             f"⚠️ Conclusion: INCONCLUSIVE; \n"
                             "Note: The model output is close to the decision threshold.\n"
                             f"   - Label: {label}\n"
                             f"   - Reason Code: DOC_FRAUD_UNCERTAIN_MARGIN\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Confidence Level: {confidence_level}\n"
                             "   - Recommendation: ESCALATE for manual document review.\n"
                             )
            elif score >= threshold:
                # FRAUDULENT document
                risk_level = confidence_level
                result_str = (
                             f"❌ Conclusion: FRAUDULENT; \n"
                             "Note: The document appears to be morphed/tampered.\n"
                             f"   - Label: FAKE\n"
                             f"   - Reason Code: DOC_FRAUD_HIGH_RISK\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Risk Level: {risk_level}\n"
                             f"   - Recommendation: REJECT this document for verification purposes.\n"
                             )
            else:
                # AUTHENTIC document
                result_str = (
                             f"✅ Conclusion: AUTHENTIC; \n"
                             "Note: The document appears to be genuine.\n"
                             f"   - Label: REAL\n"
                             f"   - Reason Code: DOC_FRAUD_LOW_RISK\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Confidence Level: {confidence_level}\n"
                             f"   - Recommendation: ACCEPT this document for verification purposes.\n"
                             )
        else:
            # Hybrid path with enhanced explanation and structural override.
            if _should_structural_override(feature_flags):
                result_str = (
                             f"⚠️ Conclusion: INCONCLUSIVE; \n"
                             "Note: Structural tampering signals are strong and require manual review.\n"
                             f"   - Label: {label}\n"
                             f"   - Reason Code: DOC_FRAUD_STRUCTURAL_OVERRIDE\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Confidence Level: {confidence_level}\n"
                             "   - Recommendation: ESCALATE for manual document review.\n"
                             )
            elif decision_margin < review_margin or label == "INCONCLUSIVE":
                result_str = (
                             f"⚠️ Conclusion: INCONCLUSIVE; \n"
                             "Note: Hybrid analysis indicates uncertainty.\n"
                             f"   - Label: {label}\n"
                             f"   - Reason Code: DOC_FRAUD_HYBRID_INCONCLUSIVE\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Confidence Level: {confidence_level}\n"
                             "   - Recommendation: ESCALATE for manual document review.\n"
                             )
            elif score >= threshold or label == "FRAUDULENT":
                result_str = (
                             f"❌ Conclusion: FRAUDULENT; \n"
                             "Note: The document appears tampered based on multi-domain evidence.\n"
                             f"   - Label: {label}\n"
                             f"   - Reason Code: DOC_FRAUD_HYBRID_HIGH_RISK\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Risk Level: {confidence_level}\n"
                             f"   - Recommendation: REJECT this document for verification purposes.\n"
                             )
            else:
                result_str = (
                             f"✅ Conclusion: AUTHENTIC; \n"
                             "Note: The document appears genuine based on multi-domain checks.\n"
                             f"   - Label: {label}\n"
                             f"   - Reason Code: DOC_FRAUD_HYBRID_LOW_RISK\n"
                             f"   - Score: {score:.4f}\n"
                             f"   - Threshold: {threshold:.4f}\n"
                             f"   - Confidence Level: {confidence_level}\n"
                             f"   - Recommendation: ACCEPT this document for verification purposes.\n"
                             )

            result_str += "\n" + _format_hybrid_breakdown(
                domain_scores=domain_scores,
                feature_flags=feature_flags,
                decision_reason=decision_reason,
            ) + "\n"
        
        print(f"\n⏱️ Total execution time: {diff:.2f} seconds")

        log_domain_scores = _env_bool("DOC_HYBRID_LOG_DOMAIN_SCORES", True)
        decision_payload = {
            "score": round(score, 4),
            "label": label,
            "confidence": round(confidence, 4),
            "decision_margin": round(decision_margin, 4),
            "threshold": round(threshold, 4),
            "execution_time_ms": round(diff * 1000.0, 2),
            "hybrid_enabled": domain_scores is not None,
        }
        if log_domain_scores and domain_scores is not None:
            decision_payload.update(
                {
                    "domain_scores": domain_scores,
                    "feature_flags": feature_flags,
                    "decision_reason": decision_reason,
                    "successful_domains": result.get("successful_domains", []),
                    "failed_domains": result.get("failed_domains", []),
                    "total_execution_time_ms": result.get("total_execution_time_ms"),
                }
            )

        log_audit_event("morph_detect_completed", {"status": "ok", "decision": decision_payload})

        if log_domain_scores and domain_scores is not None:
            logger.info(
                "document_fraud_completed score=%s label=%s domain_scores=%s execution_time_ms=%s successful_domains=%s",
                round(score, 4),
                label,
                domain_scores,
                round(diff * 1000.0, 2),
                len(result.get("successful_domains", [])),
            )
        else:
            logger.info(
                "document_fraud_completed score=%s label=%s execution_time_ms=%s",
                round(score, 4),
                label,
                round(diff * 1000.0, 2),
            )

        return result_str
        
    except Exception as e:
        error_msg = f"\n❌ Document fraud detection failed: {str(e)}\n"
        log_audit_event("morph_detect_completed", {"status": "error", "error": str(e)})
        print(error_msg)
        return error_msg
    
    # NOTE: No cleanup() call here! Server stays alive for next call.


async def cleanup_document_fraud_detection():
    """Call this only when shutting down the application"""
    global _agent_instance
    if _agent_instance:
        await _agent_instance.cleanup()
        _agent_instance = None


# Standalone test function
# if __name__ == "__main__":
#     async def test():
#         document_path = r"morph_data\preprocessed\test\fraud\44.png"
#         result = await document_fraud_detection_tool(document_path)
#         print(result)
#     asyncio.run(test())
