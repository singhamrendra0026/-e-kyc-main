# ============================================================================
# IMPORTS & CONFIGURATION
# ============================================================================
import os
import sys
import time
import contextvars
from dotenv import load_dotenv
from pathlib import Path

_ENV_PATH = Path(__file__).resolve().with_name(".env")
load_dotenv(dotenv_path=_ENV_PATH)
import asyncio
from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.messages import TextMessage
from autogen_ext.models.openai import AzureOpenAIChatCompletionClient, OpenAIChatCompletionClient
import json
from typing import Optional, List, Dict, Any
from contextlib import AsyncExitStack

# Context var so tools can access the current EKYCSession (set by websocket_server)
_current_ekyc_session: contextvars.ContextVar[Optional["EKYCSession"]] = contextvars.ContextVar(
    "current_ekyc_session", default=None
)

# Import model_manager but don't initialize yet - we'll do that in main()
from model_manager import model_manager, initialize as initialize_models

from functions.internal_functions.face_func import face_matching_tool
from functions.internal_functions.sign_func import signature_verification_tool
from functions.internal_functions.morph_func import document_fraud_detection_tool
from functions.internal_functions.anti_spoof_func import anti_spoof_tool, AntiSpoofPipeline
from functions.config.config import full_system_message as system_message


# ========================================================================
# LLM CLIENT FACTORY  —  switch provider via LLM_PROVIDER in .env
# ========================================================================
def create_model_client():
    """Return an autogen model client for the provider set in LLM_PROVIDER env var."""
    provider = os.getenv("LLM_PROVIDER", "azure").lower().strip()
    print(f"   🔄 LLM provider: {provider}")
    if provider == "azure" and _ENV_PATH.exists():
        print(f"   ℹ️ Loaded .env from: {_ENV_PATH}")

    if provider == "azure":
        return AzureOpenAIChatCompletionClient(
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            model="gpt-4o-2024-11-20",
            api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
        )

    elif provider == "ollama":
        # Requires Ollama running locally: https://ollama.com
        # Pull model first: ollama pull llama3.1
        return OpenAIChatCompletionClient(
            model=os.getenv("OLLAMA_MODEL", "llama3.1"),
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key="ollama",  # Ollama ignores this but the client requires a value
        )

    elif provider == "groq":
        # Free tier: https://console.groq.com
        return OpenAIChatCompletionClient(
            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
            base_url="https://api.groq.com/openai/v1",
            api_key=os.getenv("GROQ_API_KEY"),
        )

    elif provider == "github":
        # Free with any GitHub account: https://github.com/settings/tokens
        return OpenAIChatCompletionClient(
            model=os.getenv("GITHUB_MODEL", "gpt-4o-mini"),
            base_url="https://models.inference.ai.azure.com",
            api_key=os.getenv("GITHUB_TOKEN"),
        )

    elif provider == "gemini":
        # Free tier: https://aistudio.google.com/apikey
        # Uses Gemini's OpenAI-compatible endpoint — no extra package needed
        return OpenAIChatCompletionClient(
            model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key=os.getenv("GOOGLE_API_KEY"),
        )

    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER: '{provider}'. "
            "Valid options: azure | ollama | groq | github | gemini"
        )


# ========================================================================
# INITIALIZATION - Setup MCP Session and Agent
# ========================================================================
async def create_ekyc_agent() -> AssistantAgent:
    """Create and return the bluetick-kyc assistant agent with face matching capabilities"""
    try:
        model_client = create_model_client()
        print("   ✅ Model client created")

        

        # --------- Step: Create AssistantAgent with Tool Access ---------
        agent = AssistantAgent(
            name="ekyc_assistant",
            model_client=model_client,
            tools=[face_matching_tool, signature_verification_tool, document_fraud_detection_tool, anti_spoof_tool],
            system_message="""You are an expert eKYC (electronic Know Your Customer) verification assistant. 
You help users verify identity documents, faces, signatures, and detect fraud.

Your capabilities:
1. **Face Verification**: Detect faces from ID documents and match them with selfies
2. **Signature Verification**: Extract and verify signatures from documents
3. **Liveness Detection**: Run anti-spoofing checks to ensure the person is real
4. **Document Fraud Detection**: Analyze utility bills and documents for authenticity

When a user requests verification:
1. Understand what type of verification they need
2. Ask for required image paths if not provided
3. Use the appropriate tools to perform verification
4. Present results in a clear, structured, human-friendly format

**CRITICAL — Image requirements per task (NEVER deviate from these)**:
- **Face Matching** requires EXACTLY 2 images: an ID/reference image AND a selfie. If the user asks for face matching but provides only 1 image, you MUST ask them to upload the second image. NEVER run a different tool (e.g. document fraud detection) as a substitute.
- **Signature Verification** requires EXACTLY 2 images: a reference signature AND a query/test signature. If only 1 is provided, ask for the second.
- **Document Fraud / Morph Detection** requires EXACTLY 1 image.
- **Anti-Spoof / Liveness** requires real time webcam feed of the user's face.
- NEVER automatically switch to a different task when the user hasn't provided enough images. Always ask for the missing image(s) first.

**Output Guidelines**:
- Never just dump raw JSON responses
- Always interpret the results and explain them clearly
- Use bullet points or numbered lists for clarity
- Highlight important findings (VERIFIED ✅, NOT VERIFIED ❌, FRAUDULENT ⚠️)
- Provide confidence scores when available
- Suggest next steps if verification fails

**Conversation Style**:
- Be professional but friendly
- Ask clarifying questions when needed
- Explain technical terms in simple language
- Provide context for verification results

Available tools and when to use them:
- `detect_face_from_id`: When user wants to extract face from an ID
- `match_faces`: When comparing ID photo with selfie for identity verification
- `detect_signature`: When extracting signature from a document
- `verify_signatures`: When comparing two signatures for authenticity
- `run_anti_spoof_pipeline`: When checking for liveness/anti-spoofing
- `detect_document_fraud`: When verifying if a bill/document is genuine

If the user just wants to chat or ask questions, respond conversationally without using tools.""",
        )
        
        return agent, model_client
        
    except Exception as e:
        print(f"   ❌ Error during initialization: {e}")
        raise


# ============================================================================
# EKYCSession — importable API for external callers (e.g. websocket server)
# ============================================================================
class EKYCSession:
    """
    A self-contained eKYC chat session.

    Usage:
        session = EKYCSession()
        await session.initialize()        # loads models + creates agent (once)
        reply = await session.chat("hi")  # send a message, get a response
    """

    _models_loaded = False

    def __init__(self):
        self._agent = None
        self._model_client = None
        self._history: List[TextMessage] = []
        self._last_service: str = "chat"
        self._max_history_chars = self._compute_history_char_cap()

    async def initialize(self):
        """Load ML models (once globally) and create the agent for this session."""
        if not EKYCSession._models_loaded:
            await asyncio.get_event_loop().run_in_executor(None, initialize_models)
            EKYCSession._models_loaded = True
        if self._agent is None:
            self._agent, self._model_client = await create_ekyc_agent()

    # Rough chars-to-tokens ratio (~4 chars per token).
    # gpt-4o-mini on GitHub endpoint is limited (~8k tokens/request), so we
    # keep a much smaller chat history for that provider/model.
    _DEFAULT_MAX_HISTORY_CHARS = 80_000

    def _compute_history_char_cap(self) -> int:
        """Compute history cap based on active provider/model with optional env override."""
        override = os.getenv("MAX_HISTORY_CHARS", "").strip()
        if override.isdigit():
            return max(2000, int(override))

        provider = os.getenv("LLM_PROVIDER", "azure").lower().strip()
        if provider == "github":
            model = os.getenv("GITHUB_MODEL", "gpt-4o-mini").lower().strip()
            if "gpt-4o-mini" in model:
                # ~3k tokens history budget; leaves room for system prompt + tools.
                return 12_000
            return 24_000
        if provider == "groq":
            return 24_000
        if provider == "gemini":
            return 24_000
        if provider == "ollama":
            return 40_000
        return self._DEFAULT_MAX_HISTORY_CHARS

    def _trim_history(self) -> None:
        """Drop the oldest messages until total char length is under the cap."""
        total = sum(len(getattr(m, "content", "") or "") for m in self._history)
        while total > self._max_history_chars and len(self._history) > 2:
            removed = self._history.pop(0)
            total -= len(getattr(removed, "content", "") or "")

    async def chat(self, message: str) -> str:
        """Send a user message and return the agent's text response."""
        if self._agent is None:
            await self.initialize()

        self._last_service = "chat"  # Reset; tools will overwrite when invoked
        user_msg = TextMessage(content=message.strip(), source="user")
        self._history.append(user_msg)
        self._trim_history()

        response = await self._agent.on_messages(
            messages=self._history,
            cancellation_token=None,
        )

        out_text = ""
        if response and response.chat_message:
            content = getattr(response.chat_message, "content", None)
            if isinstance(content, str):
                out_text = content
                self._history.append(response.chat_message)
                self._trim_history()
            elif isinstance(content, list):
                for part in content:
                    if hasattr(part, "text"):
                        out_text += part.text
                    elif isinstance(part, str):
                        out_text += part
                if out_text:
                    self._history.append(TextMessage(content=out_text, source="assistant"))
                    self._trim_history()

        return out_text or "(No response)"

    def reset(self):
        """Clear conversation history (keeps agent and models alive)."""
        self._history.clear()

    def set_pending_trigger(self, data: Dict[str, Any]) -> None:
        """Set a pending anti-spoof trigger for the websocket server to send to the frontend."""
        self._pending_trigger = data

    def get_pending_trigger(self) -> Optional[Dict[str, Any]]:
        """Get and clear the pending anti-spoof trigger, if any."""
        t = getattr(self, "_pending_trigger", None)
        self._pending_trigger = None
        return t

    def set_current_service(self, service: str) -> None:
        """Set the current service being used (called by tools)."""
        self._last_service = service

    def get_last_service(self) -> str:
        """Get the last service used in this turn (chat, face_matching, signature_verification, document_fraud, anti_spoof)."""
        return getattr(self, "_last_service", "chat")

    # ── Anti-spoof streaming (frame-by-frame) ─────────────────────────

    def start_anti_spoof(self):
        """Create and start a new anti-spoof pipeline for this session."""
        self.stop_anti_spoof()
        self._spoof_pipe = AntiSpoofPipeline()
        self._spoof_pipe.start()

    def process_anti_spoof_frame(self, frame):
        """Process one BGR frame through the pipeline.
        Returns (jpeg_bytes, state_dict) or raises if not started."""
        if not hasattr(self, "_spoof_pipe") or self._spoof_pipe is None:
            raise RuntimeError("Anti-spoof pipeline not started")
        return self._spoof_pipe.process_frame(frame)

    def stop_anti_spoof(self):
        """Close the current anti-spoof pipeline if running."""
        pipe = getattr(self, "_spoof_pipe", None)
        if pipe is not None:
            pipe.close()
            self._spoof_pipe = None


# ============================================================================
# MAIN FUNCTION - Interactive Chat (CLI mode)
# ============================================================================
async def main():
    """Interactive chat function to converse with the bluetick-kyc assistant"""
    start = time.time()
    try:
        print("\n" + "="*80)
        print("Starting bluetick-kyc Assistant - Interactive Mode")
        print("="*80)

        session = EKYCSession()
        print("\nLoading ML models into memory...")
        model_load_start = time.time()
        await session.initialize()
        model_load_time = time.time() - model_load_start
        print(f"All models loaded in {model_load_time:.2f} seconds\n")

        print("Welcome! I'm your bluetick-kyc assistant.")
        print("   I can help you with:")
        print("   - Understanding identity verification procedures")
        print("   - Face matching and identity verification")
        print("   - Signature verification")
        print("   - Document fraud/morph detection")
        print("   - Answering questions about document requirements")
        print("\n   Type 'exit' or 'quit' to end the conversation.")
        print("="*80 + "\n")

        while True:
            try:
                user_input = input("You: ").strip()
                if user_input.lower() in ['exit', 'quit', 'bye', 'goodbye', '']:
                    print("\nThank you for using bluetick-kyc. Goodbye!")
                    break

                print("\nbluetick-kyc: ", end="", flush=True)
                reply = await session.chat(user_input)
                print(reply)
                print()

            except KeyboardInterrupt:
                print("\n\nConversation interrupted. Goodbye!")
                break
            except Exception as e:
                print(f"\nError: {e}")
                import traceback
                traceback.print_exc()
                continue

        stop = time.time()
        print(f"\nTotal session time: {stop - start:.2f} seconds")

    except Exception as e:
        print(f"\nInitialization failed with error: {e}")
        import traceback
        traceback.print_exc()


# ============================================================================
# SINGLE TASK TEST FUNCTION
# ============================================================================
async def test_single_task():
    """Test function to run a single face matching task"""
    start = time.time()
    try:
        print("\n" + "="*80)
        print("🚀 Starting Face Matching bluetick-kyc Test")
        print("="*80 + "\n")
        
        # Initialize all ML models upfront
        print("📦 Loading ML models into memory...")
        model_load_start = time.time()
        initialize_models()
        model_load_time = time.time() - model_load_start
        print(f"✅ All models loaded in {model_load_time:.2f} seconds\n")
        
        # Example test with sample images
        test_id_image = r"id_data_set\faces\168917.jpg"
        test_selfie = r"id_data_set\roboflow_images\168917.jpg"
        
        ekyc_agent, model_client = await create_ekyc_agent()

        print("\n📋 Test Configuration:")
        print(f"   ID Image: {test_id_image}")
        print(f"   Selfie Image: {test_selfie}")
        print("\n" + "="*80 + "\n")
        
        # Run the agent
        result = ekyc_agent.run_stream(
            task=f"""Please verify the identity by comparing the two faces:
            
ID Image: {test_id_image}
Selfie Image: {test_selfie}

Use the face_matching_tool to compare these images and tell me:
1. Do the faces MATCH? (Yes/No)
2. What is the similarity score?
3. Is the identity VERIFIED?

Please be very clear in your answer about whether the faces match or not."""
        )
        
        print("\n" + "="*80)
        print("✅ Test Results:")
        print("="*80+"\n")

        final_response = ""
        async for message in result:
            if hasattr(message, 'content'):
                if isinstance(message.content, str):
                    print(message.content)
                    final_response = message.content
                    
        print("\n" + "="*80)
        print("📊 Final Summary:")
        print("="*80)
        print(final_response)
        print("="*80 + "\n")

        stop = time.time()
        diff = stop - start
        print(f"⏱️ Total test time: {diff:.2f} seconds")
        
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()


# ============================================================================
# ENTRY POINT
# ============================================================================
if __name__ == "__main__":
    # Run interactive mode by default
    asyncio.run(main())
    
    # Uncomment below to run single task test instead:
    # asyncio.run(test_single_task())
