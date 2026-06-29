"""
Signature Verification Tool - Uses PERSISTENT MCP server to avoid reloading models.
The MCP server is initialized ONCE and reused for all subsequent calls.
"""
import os
import json
import time
import asyncio
import sys
from typing import Optional
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _env_float(name: str, default: float, min_value: float = 0.0, max_value: float = 1.0) -> float:
    raw = os.getenv(name, "").strip()
    try:
        value = float(raw) if raw else default
    except Exception:
        value = default
    return max(min_value, min(max_value, value))


class SignatureVerificationAgent:
    """
    Singleton wrapper class to manage MCP session for signature verification.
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
        if SignatureVerificationAgent._initialized and self.session is not None:
            print("✅ MCP Session already initialized for Signature Verification (reusing)")
            return
        
        print("🚀 Starting MCP server for Signature Verification (loading models)...")
        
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
        SignatureVerificationAgent._initialized = True
        print("✅ MCP Session initialized for Signature Verification (models loaded)")

    async def detect_signature(self, image_path: str) -> dict:
        """Detect and extract signature from a document image"""
        try:
            print(f"🔍 Detecting signature in: {image_path}")
            result = await self.session.call_tool(
                "detect_sign",
                arguments={"image_path": image_path}
            )
            if result.content and len(result.content) > 0:
                print(f"✅ Signature detected successfully")
                return json.loads(result.content[0].text)
            return {"error": "No signature detected"}
        except Exception as e:
            print(f"❌ Signature detection error: {e}")
            return {"error": f"Signature detection failed: {str(e)}"}
    
    async def verify_signatures(self, reference_signature_path: str, query_signature_path: str) -> dict:
        """Verify two signatures using Siamese model"""
        try:
            print(f"🔍 Verifying signatures...")
            print(f"   Reference: {reference_signature_path}")
            print(f"   Query: {query_signature_path}")
            
            result = await self.session.call_tool(
                "sign_verify",
                arguments={
                    "reference_signature_path": reference_signature_path,
                    "query_signature_path": query_signature_path
                }
            )
            if result.content and len(result.content) > 0:
                response = json.loads(result.content[0].text)
                print(f"✅ Signature verification completed")
                return response
            return {"error": "No result"}
        except Exception as e:
            print(f"❌ Signature verification error: {e}")
            return {"error": f"Signature verification failed: {str(e)}"}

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
                SignatureVerificationAgent._initialized = False


# Global singleton instance
_agent_instance: Optional[SignatureVerificationAgent] = None


async def get_agent() -> SignatureVerificationAgent:
    """Get or create the singleton agent instance"""
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = SignatureVerificationAgent()
    if not SignatureVerificationAgent._initialized:
        await _agent_instance.initialize()
    return _agent_instance


async def signature_verification_tool(reference_signature: str, query_signature: str):
    """
    Verify two signatures and return the result.
    
    Uses a PERSISTENT MCP server - models are loaded once on first call,
    then reused for all subsequent calls (no reloading delay).
    
    Args:
        reference_signature: Path to the reference/original signature image
        query_signature: Path to the query/new signature image to verify
        
    Returns:
        A formatted string with the verification result
    """
    from main2 import _current_ekyc_session
    session = _current_ekyc_session.get()
    if session is not None:
        session.set_current_service("signature_verification")

    start = time.time()
    
    try:
        # Get persistent agent (initializes only on first call)
        agent = await get_agent()
        
        # Step 1: Detect signature in reference image
        print("\n📝 Step 1: Detecting signature in reference image...")
        ref_result = await agent.detect_signature(reference_signature)
        print(f"Result: {ref_result}")
        
        # Step 2: Detect signature in query image
        print("\n📝 Step 2: Detecting signature in query image...")
        query_result = await agent.detect_signature(query_signature)
        print(f"Result: {query_result}")

        ref_found = bool(ref_result.get("found")) and "error" not in ref_result
        query_found = bool(query_result.get("found")) and "error" not in query_result

        if not ref_found or not query_found:
            stop = time.time()
            diff = stop - start

            missing_parts = []
            if not ref_found:
                missing_parts.append("reference signature")
            if not query_found:
                missing_parts.append("query signature")

            missing_text = ", ".join(missing_parts)
            result = (
                "⚠️ Conclusion: INCONCLUSIVE; \n"
                "   - Reason Code: SIGNATURE_NOT_DETECTED\n"
                f"   - Missing ROI: {missing_text}\n"
                "Note: Signature region could not be reliably detected. Please recapture clearer images and retry.\n"
            )

            print("\nFINAL RESULT:")
            print(f"\n⏱️ Total execution time: {diff:.2f} seconds")
            return result
        
        # Step 3: Verify the signatures
        print("\n🔄 Step 3: Verifying signatures...")
        verify_result = await agent.verify_signatures(reference_signature, query_signature)
        print(f"Result: {verify_result}")

        if "error" in verify_result:
            stop = time.time()
            diff = stop - start
            print("\nFINAL RESULT:")
            print(f"\n⏱️ Total execution time: {diff:.2f} seconds")
            return (
                "⚠️ Conclusion: INCONCLUSIVE; \n"
                "   - Reason Code: SIGNATURE_VERIFY_ERROR\n"
                f"Note: Verification engine failed with: {verify_result.get('error')}\n"
            )
        
        # Extract score and apply configurable risk policy (not hardcoded tool threshold)
        similarity_score = float(verify_result.get('similarity_score', 0.0))
        threshold = _env_float("SIGN_MATCH_THRESHOLD", 0.60)
        review_margin = _env_float("SIGN_REVIEW_MARGIN", 0.05)
        high_conf = _env_float("SIGN_CONFIDENCE_HIGH", 0.85)
        med_conf = _env_float("SIGN_CONFIDENCE_MEDIUM", 0.70)

        decision_gap = similarity_score - threshold
        effective_confidence = similarity_score if decision_gap >= 0 else (1.0 - similarity_score)

        if effective_confidence >= high_conf:
            confidence_band = "HIGH"
        elif effective_confidence >= med_conf:
            confidence_band = "MEDIUM"
        else:
            confidence_band = "LOW"
        
        stop = time.time()
        diff = stop - start
        
        print(f"\n")
        print(f"FINAL RESULT:")

        if abs(decision_gap) < review_margin:
            result = (
                     f"⚠️ Conclusion: INCONCLUSIVE; \n"
                     f"   - Similarity Score: {similarity_score:.2%}\n"
                     f"   - Threshold: {threshold:.2%}\n"
                     f"   - Confidence: {effective_confidence:.2%} ({confidence_band})\n"
                     "   - Reason Code: SIGNATURE_UNCERTAIN_MARGIN\n"
                     "Note: The score is too close to the decision threshold. Manual review recommended.\n"
                     )
        elif decision_gap >= 0:
            result = (
                     f"✅ Conclusion: MATCH; \n" 
                     f"   - Similarity Score: {similarity_score:.2%}\n"
                     f"   - Threshold: {threshold:.2%}\n"
                     f"   - Confidence: {effective_confidence:.2%} ({confidence_band})\n"
                     "   - Reason Code: SIGNATURE_MATCH\n"
                     "Note: The signatures are likely from the same person.\n"
                     )
        else:
            result = (
                     f"❌ Conclusion: NO MATCH; \n"
                     f"   - Similarity Score: {similarity_score:.2%}\n"
                     f"   - Threshold: {threshold:.2%}\n"
                     f"   - Confidence: {effective_confidence:.2%} ({confidence_band})\n"
                     "   - Reason Code: SIGNATURE_NO_MATCH\n"
                     "Note: The signatures are likely from different persons.\n"
                     )
        
        print(f"\n⏱️ Total execution time: {diff:.2f} seconds")
        return result
        
    except Exception as e:
        error_msg = f"\n❌ Signature verification failed: {str(e)}\n"
        print(error_msg)
        return error_msg
    
    # NOTE: No cleanup() call here! Server stays alive for next call.


async def cleanup_signature_verification():
    """Call this only when shutting down the application"""
    global _agent_instance
    if _agent_instance:
        await _agent_instance.cleanup()
        _agent_instance = None


# Standalone test function
# if __name__ == "__main__":
#     async def test():
#         reference_sig = r"sign_data\test\049\01_049.png"
#         query_sig = r"sign_data\test\049\06_049.png"
#         result = await signature_verification_tool(reference_sig, query_sig)
#         print(result)
#     asyncio.run(test())
