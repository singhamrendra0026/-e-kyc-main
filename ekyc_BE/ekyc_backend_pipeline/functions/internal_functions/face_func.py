"""
Face Matching Tool - Uses PERSISTENT MCP server to avoid reloading models.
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
from functions.internal_functions.face_policy import face_decision, normalize_percent

def _extract_similarity_percent(result_data: dict) -> float:
    confidence = result_data.get("confidence")
    if isinstance(confidence, (int, float)):
        return normalize_percent(float(confidence))

    distance = result_data.get("distance")
    threshold = result_data.get("threshold")
    if isinstance(distance, (int, float)) and isinstance(threshold, (int, float)) and float(threshold) > 0:
        derived = (1.0 - (float(distance) / float(threshold))) * 100.0
        return max(0.0, min(100.0, derived))

    verified = bool(result_data.get("verified", False))
    return 100.0 if verified else 0.0


class FaceMatchingEKYCAgent:
    """
    Singleton wrapper class to manage MCP session.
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
        if FaceMatchingEKYCAgent._initialized and self.session is not None:
            print("✅ MCP Session already initialized (reusing existing server)")
            return
        
        print("🚀 Starting MCP server for the first time (loading models)...")
        
        # Create new exit stack for this initialization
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
        FaceMatchingEKYCAgent._initialized = True
        print("✅ MCP Session initialized (models loaded - will be reused)")

    async def detect_face(self, image_path: str) -> dict:
        """Extract face from image using YOLO"""
        try:
            print(f"🔍 Detecting face in: {image_path}")
            result = await self.session.call_tool(
                "detect_the_face",
                arguments={"image_path": image_path}
            )
            if result.content and len(result.content) > 0:
                print(f"✅ Face detected successfully")
                return json.loads(result.content[0].text)
            return {"error": "No face detected"}
        except Exception as e:
            print(f"❌ Face detection error: {e}")
            return {"error": f"Face detection failed: {str(e)}"}
    
    async def match_faces(self, id_image_path: str, selfie_image_path: str) -> dict:
        """Compare two faces to verify identity"""
        try:
            print(f"🔍 Matching faces...")
            print(f"   ID: {id_image_path}")
            print(f"   Selfie: {selfie_image_path}")
            
            result = await self.session.call_tool(
                "match_faces",
                arguments={
                    "id_image_path": id_image_path,
                    "selfie_image_path": selfie_image_path
                }
            )
            if result.content and len(result.content) > 0:
                response = json.loads(result.content[0].text)
                print(f"✅ Face matching completed")
                return response
            return {"error": "No result"}
        except Exception as e:
            print(f"❌ Face matching error: {e}")
            return {"error": f"Face matching failed: {str(e)}"}

    async def cleanup(self):
        """
        Cleanup resources - DON'T call this between tool calls!
        Only call when shutting down the application.
        """
        if self.exit_stack:
            try:
                await self.exit_stack.aclose()
            except RuntimeError as e:
                # Ignore "cancel scope in different task" errors (common with Streamlit)
                if "cancel scope" in str(e).lower() or "different task" in str(e).lower():
                    pass  # Expected in Streamlit - ignore
                else:
                    print(f"⚠️ Cleanup warning: {e}")
            except Exception as e:
                # Ignore cleanup errors - the operation already completed successfully
                pass
            finally:
                self.session = None
                self.exit_stack = None
                FaceMatchingEKYCAgent._initialized = False


# Global singleton instance - reused across all calls
_agent_instance: Optional[FaceMatchingEKYCAgent] = None


async def get_agent() -> FaceMatchingEKYCAgent:
    """Get or create the singleton agent instance"""
    global _agent_instance
    if _agent_instance is None:
        _agent_instance = FaceMatchingEKYCAgent()
    if not FaceMatchingEKYCAgent._initialized:
        await _agent_instance.initialize()
    return _agent_instance


async def face_matching_tool(face_image: str, id_image: str):
    """
    Match faces between a selfie and ID image.
    
    Uses a PERSISTENT MCP server - models are loaded once on first call,
    then reused for all subsequent calls (no reloading delay).
    
    Args:
        face_image: Path to selfie image
        id_image: Path to ID card image
        
    Returns:
        Formatted string with match result and confidence score
    """
    from main2 import _current_ekyc_session
    session = _current_ekyc_session.get()
    if session is not None:
        session.set_current_service("face_matching")

    start = time.time()
    
    try:
        # Get persistent agent (initializes only on first call)
        agent = await get_agent()
        
        # Step 1: Detect face in selfie
        print("\n📸 Step 1: Detecting face in selfie...")
        face_result = await agent.detect_face(face_image)
        print(f"Result: {face_result}")
        
        # Step 2: Detect face in ID
        print("\n🪪 Step 2: Detecting face in ID card...")
        id_result = await agent.detect_face(id_image)
        print(f"Result: {id_result}")
        
        # Step 3: Match the faces
        print("\n🔄 Step 3: Matching faces...")
        match_result = await agent.match_faces(id_image, face_image)
        print(f"Result: {match_result}")

        if "error" in match_result:
            return json.dumps(
                {
                    "status": "error",
                    "reason_code": "FACE_MATCHING_FAILED",
                    "summary": f"Face matching failed: {match_result['error']}",
                }
            )

        result_data = match_result.get('result', {})
        if not result_data:
            return json.dumps(
                {
                    "status": "error",
                    "reason_code": "FACE_MATCHING_EMPTY_RESULT",
                    "summary": f"Face matching failed: Unexpected response from matching service: {match_result}",
                }
            )

        similarity_percent = _extract_similarity_percent(result_data)
        decision, reason_code, decision_note, threshold, review_margin = face_decision(similarity_percent)
        verified_flag = bool(result_data.get("verified", False))
        
        print(f"FINAL RESULT:")
        stop = time.time()
        diff = stop - start

        summary = (
            f"Decision: {decision}\n"
            f"- Similarity Score: {similarity_percent:.2f}%\n"
            f"- Policy Threshold: {threshold:.2f}%\n"
            f"- Review Margin: ±{review_margin:.2f}%\n"
            f"- Model Verified Flag: {verified_flag}\n"
            f"- Reason Code: {reason_code}\n"
            f"- Note: {decision_note}\n"
        )
        return json.dumps(
            {
                "status": "ok",
                "decision": decision,
                "reason_code": reason_code,
                "similarity_score": round(similarity_percent, 4),
                "threshold": round(threshold, 4),
                "review_margin": round(review_margin, 4),
                "model_verified": verified_flag,
                "note": decision_note,
                "summary": summary,
            }
        )
        
    except Exception as e:
        return json.dumps(
            {
                "status": "error",
                "reason_code": "FACE_MATCHING_EXCEPTION",
                "summary": f"Face matching error: {str(e)}",
            }
        )
    
    # NOTE: No cleanup() call here! Server stays alive for next call.


async def cleanup_face_matching():
    """Call this only when shutting down the application"""
    global _agent_instance
    if _agent_instance:
        await _agent_instance.cleanup()
        _agent_instance = None


# if __name__ == "__main__":
#     # Replace with your actual image paths
#     start = time.time()
#     result = asyncio.run(face_matching_tool())
#     print(result)
#     stop = time.time()
#     diff = stop - start
#     print(f"\n⏱️ Total execution time: {diff:.2f} seconds")
