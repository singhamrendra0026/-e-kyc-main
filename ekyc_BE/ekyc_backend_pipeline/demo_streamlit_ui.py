# """
# Streamlit UI for eKYC Verification Assistant
# Imports and uses the create_ekyc_agent function from main2.py
# """

# import streamlit as st
# import asyncio
# import os
# import time
# from datetime import datetime
# from autogen_agentchat.messages import TextMessage

# # Fix for asyncio event loop issues in Streamlit
# import nest_asyncio
# nest_asyncio.apply()

# # Import the agent creation function from main2.py
# from main2 import create_ekyc_agent

# # ============================================================================
# # PAGE CONFIGURATION
# # ============================================================================
# st.set_page_config(
#     page_title="eKYC Verification Assistant",
#     page_icon="🔐",
#     layout="wide",
#     initial_sidebar_state="expanded"
# )

# # ============================================================================
# # CUSTOM CSS
# # ============================================================================
# st.markdown("""
# <style>
#     /* Hide Streamlit header toolbar (Deploy, settings buttons) */
#     header[data-testid="stHeader"] {
#         display: none !important;
#     }
#     #MainMenu {
#         display: none !important;
#     }
#     .stDeployButton {
#         display: none !important;
#     }
    
#     /* Dark theme base */
#     .stApp {
#         background-color: #000000;
#         color: #ffffff;
#     }
    
#     .main-header {
#         font-size: 2.5rem;
#         font-weight: bold;
#         color: #ffffff;
#         text-align: center;
#         margin-bottom: 0.5rem;
#     }
#     .sub-header {
#         font-size: 1.2rem;
#         color: #cccccc;
#         text-align: center;
#         margin-bottom: 2rem;
#     }
#     .chat-message {
#         padding: 1rem;
#         border-radius: 0.5rem;
#         margin-bottom: 1rem;
#         display: flex;
#         flex-direction: column;
#         color: #ffffff;
#     }
#     .user-message {
#         background-color: #1a3a5c;
#         margin-left: 20%;
#         color: #ffffff;
#     }
#     .assistant-message {
#         background-color: #2d2d2d;
#         margin-right: 20%;
#         color: #ffffff;
#     }
#     .stButton>button {
#         width: 100%;
#     }
#     .verification-card {
#         padding: 1.5rem;
#         border-radius: 0.5rem;
#         background-color: #1a1a1a;
#         border-left: 4px solid #4a9eff;
#         margin-bottom: 1rem;
#         color: #ffffff;
#     }
#     .info-box {
#         padding: 1rem;
#         background-color: #1a2a3a;
#         border-radius: 0.5rem;
#         border-left: 4px solid #4a9eff;
#         margin-bottom: 1rem;
#         color: #ffffff;
#     }
    
#     /* Sidebar styling */
#     [data-testid="stSidebar"] {
#         background-color: #111111;
#         color: #ffffff;
#     }
    
#     [data-testid="stSidebar"] * {
#         color: #ffffff !important;
#     }
    
#     /* Text elements */
#     p, span, label, h1, h2, h3, h4, h5, h6, li {
#         color: #ffffff !important;
#     }
    
#     /* Input fields */
#     .stTextInput input, .stSelectbox select {
#         background-color: #2d2d2d;
#         color: #ffffff;
#     }
# </style>
# """, unsafe_allow_html=True)

# # ============================================================================
# # SESSION STATE INITIALIZATION
# # ============================================================================
# if 'conversation_history' not in st.session_state:
#     st.session_state.conversation_history = []

# if 'messages_display' not in st.session_state:
#     st.session_state.messages_display = []

# if 'agent_initialized' not in st.session_state:
#     st.session_state.agent_initialized = False

# if 'ekyc_agent' not in st.session_state:
#     st.session_state.ekyc_agent = None

# if 'model_client' not in st.session_state:
#     st.session_state.model_client = None

# # ============================================================================
# # HELPER FUNCTIONS
# # ============================================================================
# def save_uploaded_file(uploaded_file, prefix="temp"):
#     """Save uploaded file and return the path"""
#     if uploaded_file is not None:
#         file_path = f"{prefix}_{int(time.time() * 1000)}_{uploaded_file.name}"
#         with open(file_path, "wb") as f:
#             f.write(uploaded_file.getbuffer())
#         return file_path
#     return None

# def cleanup_temp_files():
#     """Clean up temporary files"""
#     import glob
#     temp_files = glob.glob("temp_*")
#     for f in temp_files:
#         try:
#             os.remove(f)
#         except:
#             pass

# # ============================================================================
# # AGENT INITIALIZATION
# # ============================================================================
# def get_or_create_event_loop():
#     """Get existing event loop or create a new one"""
#     try:
#         loop = asyncio.get_event_loop()
#         if loop.is_closed():
#             loop = asyncio.new_event_loop()
#             asyncio.set_event_loop(loop)
#         return loop
#     except RuntimeError:
#         loop = asyncio.new_event_loop()
#         asyncio.set_event_loop(loop)
#         return loop

# def run_async(coro):
#     """Helper function to run async coroutines safely in Streamlit"""
#     loop = get_or_create_event_loop()
#     return loop.run_until_complete(coro)

# async def initialize_agent():
#     """Initialize the eKYC agent using main2.py's create_ekyc_agent function"""
#     try:
#         agent, model_client = await create_ekyc_agent()
#         return agent, model_client
#     except Exception as e:
#         st.error(f"Error initializing agent: {e}")
#         return None, None

# # ============================================================================
# # HEADER
# # ============================================================================
# st.markdown('<div class="main-header">🔐 eKYC Verification Assistant</div>', unsafe_allow_html=True)
# st.markdown('<div class="sub-header">Secure Identity Verification Powered by AI</div>', unsafe_allow_html=True)

# # ============================================================================
# # SIDEBAR
# # ============================================================================
# with st.sidebar:
#     st.header("🛠️ Quick Actions")
    
#     verification_type = st.selectbox(
#         "Select Verification Type",
#         ["Chat Mode", "Face Matching", "Signature Verification", 
#          "Document Fraud Detection", "Anti-Spoof Check"]
#     )
    
#     # File uploaders based on verification type
#     if verification_type == "Face Matching":
#         st.subheader("Upload Images")
#         st.markdown('<div class="info-box">📸 Upload an ID document image and a selfie image to verify identity.</div>', unsafe_allow_html=True)
        
#         id_image = st.file_uploader("ID Document Image", type=['jpg', 'jpeg', 'png'], key="id_img")
#         selfie_image = st.file_uploader("Selfie Image", type=['jpg', 'jpeg', 'png'], key="selfie_img")
        
#         if st.button("🔍 Verify Identity", type="primary"):
#             if id_image and selfie_image:
#                 id_path = save_uploaded_file(id_image, "temp_id")
#                 selfie_path = save_uploaded_file(selfie_image, "temp_selfie")
                
#                 prompt = f"Please verify identity by comparing the faces in these images:\n\nID Image: {id_path}\nSelfie Image: {selfie_path}\n\nProvide a clear verification result with confidence score."
#                 st.session_state.auto_prompt = prompt
#                 st.rerun()
#             else:
#                 st.warning("⚠️ Please upload both images")
    
#     elif verification_type == "Signature Verification":
#         st.subheader("Upload Signatures")
#         st.markdown('<div class="info-box">✍️ Upload two signature images to verify if they match.</div>', unsafe_allow_html=True)
        
#         sig1 = st.file_uploader("First Signature", type=['jpg', 'jpeg', 'png'], key="sig1")
#         sig2 = st.file_uploader("Second Signature", type=['jpg', 'jpeg', 'png'], key="sig2")
        
#         if st.button("🔍 Verify Signatures", type="primary"):
#             if sig1 and sig2:
#                 sig1_path = save_uploaded_file(sig1, "temp_sig1")
#                 sig2_path = save_uploaded_file(sig2, "temp_sig2")
                
#                 prompt = f"Please verify if these signatures match:\n\nFirst Signature: {sig1_path}\nSecond Signature: {sig2_path}\n\nProvide a detailed comparison and verification result."
#                 st.session_state.auto_prompt = prompt
#                 st.rerun()
#             else:
#                 st.warning("⚠️ Please upload both signatures")
    
#     elif verification_type == "Document Fraud Detection":
#         st.subheader("Upload Document")
#         st.markdown('<div class="info-box">📄 Upload a document (utility bill, etc.) to check for fraud or tampering.</div>', unsafe_allow_html=True)
        
#         doc_image = st.file_uploader("Document to Verify", type=['jpg', 'jpeg', 'png'], key="doc")
        
#         if st.button("🔍 Check for Fraud", type="primary"):
#             if doc_image:
#                 doc_path = save_uploaded_file(doc_image, "temp_doc")
                
#                 prompt = f"Please analyze this document for fraud or tampering:\n\nDocument Path: {doc_path}\n\nProvide a detailed fraud detection analysis."
#                 st.session_state.auto_prompt = prompt
#                 st.rerun()
#             else:
#                 st.warning("⚠️ Please upload a document")
    
#     elif verification_type == "Anti-Spoof Check":
#         st.subheader("Liveness Detection")
#         st.markdown('<div class="info-box">🎭 Run anti-spoofing and liveness detection using the backend camera/image capture.</div>', unsafe_allow_html=True)
        
#         if st.button("🔍 Run Liveness Check", type="primary"):
#             prompt = "Please run anti-spoof and liveness detection. Capture an image and provide a comprehensive liveness analysis with the results."
#             st.session_state.auto_prompt = prompt
#             st.rerun()
    
#     st.divider()
    
#     col1, col2 = st.columns(2)
    
#     with col1:
#         if st.button("🗑️ Clear Chat"):
#             st.session_state.conversation_history = []
#             st.session_state.messages_display = []
#             st.rerun()
    
#     with col2:
#         if st.button("🧹 Clean Files"):
#             cleanup_temp_files()
#             st.success("✅ Temp files cleaned!")
    
#     st.markdown("---")
#     st.caption(f"🕐 Session: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

# # ============================================================================
# # MAIN CHAT INTERFACE
# # ============================================================================

# # Initialize agent on first run
# if not st.session_state.agent_initialized:
#     with st.spinner("🔄 Initializing eKYC Assistant..."):
#         try:
#             agent, model_client = run_async(initialize_agent())
#             if agent:
#                 st.session_state.ekyc_agent = agent
#                 st.session_state.model_client = model_client
#                 st.session_state.agent_initialized = True
#                 st.success("✅ Agent initialized successfully!")
#                 time.sleep(1)
#                 st.rerun()
#             else:
#                 st.error("❌ Failed to initialize agent. Please check your configuration and .env file.")
#                 st.stop()
#         except Exception as e:
#             st.error(f"❌ Initialization error: {e}")
#             import traceback
#             with st.expander("📋 See error details"):
#                 st.code(traceback.format_exc())
#             st.stop()

# # Display chat messages
# if len(st.session_state.messages_display) == 0:
#     st.markdown("""
#     <div class="info-box">
#         <h3>👋 Welcome to eKYC Assistant!</h3>
#         <p>I'm ready to help you with identity verification tasks. You can:</p>
#         <ul>
#             <li>Ask questions about eKYC procedures</li>
#             <li>Use the sidebar to perform specific verification tasks</li>
#             <li>Chat with me about document requirements</li>
#             <li>Upload images for verification directly</li>
#         </ul>
#         <p><strong>Try asking:</strong> "How does face matching work?" or use Quick Actions in the sidebar!</p>
#     </div>
#     """, unsafe_allow_html=True)

# chat_container = st.container()
# with chat_container:
#     for msg in st.session_state.messages_display:
#         if msg["role"] == "user":
#             st.markdown(f"""
#             <div class="chat-message user-message">
#                 <strong>👤 You:</strong><br>
#                 {msg["content"]}
#             </div>
#             """, unsafe_allow_html=True)
#         else:
#             # Fix: Replace newlines outside f-string
#             content_html = msg["content"].replace('\n', '<br>')
#             st.markdown(f"""
#             <div class="chat-message assistant-message">
#                 <strong>🤖 eKYC Assistant:</strong><br>
#                 {content_html}
#             </div>
#             """, unsafe_allow_html=True)

# # Chat input
# prompt = st.chat_input("💬 Ask me anything about eKYC verification...")

# # Handle auto-prompt from sidebar actions
# if 'auto_prompt' in st.session_state:
#     prompt = st.session_state.auto_prompt
#     del st.session_state.auto_prompt

# # Process user input
# if prompt:
#     # Add user message to display
#     st.session_state.messages_display.append({"role": "user", "content": prompt})
    
#     # Add to conversation history
#     user_message = TextMessage(content=prompt, source="user")
#     st.session_state.conversation_history.append(user_message)
    
#     # Display user message immediately
#     with chat_container:
#         st.markdown(f"""
#         <div class="chat-message user-message">
#             <strong>👤 You:</strong><br>
#             {prompt}
#         </div>
#         """, unsafe_allow_html=True)
    
#     # Get agent response
#     with st.spinner("🤔 Processing your request..."):
#         try:
#             # Run async function
#             async def get_response():
#                 response = await st.session_state.ekyc_agent.on_messages(
#                     messages=st.session_state.conversation_history,
#                     cancellation_token=None
#                 )
#                 return response
            
#             # Execute async function using the same event loop
#             response = run_async(get_response())
            
#             # Extract response content
#             if response and response.chat_message:
#                 assistant_response = response.chat_message
#                 if hasattr(assistant_response, 'content'):
#                     content = assistant_response.content
#                     if isinstance(content, str):
#                         response_text = content
#                     elif isinstance(content, list):
#                         response_text = "\n".join([
#                             part.text if hasattr(part, 'text') else str(part) 
#                             for part in content
#                         ])
#                     else:
#                         response_text = str(content)
                    
#                     # Add to display and history
#                     st.session_state.messages_display.append({
#                         "role": "assistant", 
#                         "content": response_text
#                     })
#                     st.session_state.conversation_history.append(assistant_response)
                    
#                     # Rerun to display new message
#                     st.rerun()
                    
#         except Exception as e:
#             st.error(f"❌ Error processing request: {str(e)}")
#             import traceback
#             with st.expander("📋 See error details"):
#                 st.code(traceback.format_exc())

# # ============================================================================
# # FOOTER
# # ============================================================================
# st.markdown("---")
# st.markdown("""
# <div style="text-align: center; color: #cccccc; padding: 1rem;">
#     <small>🔐 Powered by Azure OpenAI & AutoGen | eKYC Verification System v1.0</small><br>
#     <small>Built with Streamlit | Using main2.py agent backend</small>
# </div>
# """, unsafe_allow_html=True)


"""
Streamlit UI for bluetick-kyc
Imports and uses the create_ekyc_agent function from main2.py

IMPORTANT: Uses a single persistent asyncio Task with a request queue
to ensure ALL MCP operations happen in the SAME task context.
This prevents the "cancel scope in different task" issue with MCP/anyio.
"""

import streamlit as st
import asyncio
import os
import sys
import time
import warnings
import threading
import queue
from datetime import datetime
from autogen_agentchat.messages import TextMessage

# ============================================================================
# ASYNC CONTEXT MANAGEMENT FOR STREAMLIT - SINGLE TASK APPROACH
# 
# MCP sessions are bound to the asyncio Task that created them.
# To reuse sessions across Streamlit requests, we need ALL operations
# to happen in the SAME Task. We achieve this by:
# 1. Running a single persistent Task in a background thread
# 2. Using a queue to send work to that Task
# 3. The Task processes requests sequentially, keeping MCP sessions alive
# 4. Using @st.cache_resource to persist the worker across Streamlit reruns
# ============================================================================

# Suppress async-related warnings
warnings.filterwarnings("ignore", message=".*cancel scope.*")
warnings.filterwarnings("ignore", message=".*different task.*")
warnings.filterwarnings("ignore", message=".*Task was destroyed.*")
warnings.filterwarnings("ignore", category=RuntimeWarning)


class AsyncRequest:
    """Represents a request to be processed by the worker task"""
    def __init__(self, coro_func, args=(), kwargs=None):
        self.coro_func = coro_func  # Async function to call
        self.args = args
        self.kwargs = kwargs or {}
        self.result = None
        self.exception = None
        self.done = threading.Event()


class MCPWorker:
    """Persistent worker that runs MCP operations in a single task context"""
    
    def __init__(self):
        self.loop = None
        self.async_queue = None
        self.thread = None
        self.ready = threading.Event()
        self._start_worker()
    
    def _worker_task_sync(self):
        """Synchronous wrapper that runs the async worker task"""
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._worker_task())
    
    async def _worker_task(self):
        """
        Single persistent task that processes all async requests.
        ALL MCP operations happen in this one task, so sessions can be reused.
        """
        print("🔄 MCP Worker task started - all operations will run in this context")
        
        while True:
            try:
                # Wait for a request
                request = await self.async_queue.get()
                
                if request is None:  # Shutdown signal
                    break
                
                try:
                    # Execute the coroutine in THIS task context
                    result = await request.coro_func(*request.args, **request.kwargs)
                    request.result = result
                except Exception as e:
                    request.exception = e
                finally:
                    request.done.set()
                    
            except Exception as e:
                print(f"Worker task error: {e}")
                continue
    
    def _start_worker(self):
        """Start the background worker thread"""
        self.loop = asyncio.new_event_loop()
        self.async_queue = asyncio.Queue()
        
        self.thread = threading.Thread(
            target=self._worker_task_sync,
            daemon=True,
            name="MCPWorkerThread"
        )
        self.thread.start()
        
        # Give the worker task time to start
        time.sleep(0.1)
        self.ready.set()
        print("✅ MCP Worker thread initialized")
    
    def submit(self, coro_func, *args, **kwargs):
        """Submit a coroutine function to be executed in the worker task"""
        if not self.thread.is_alive():
            raise RuntimeError("Worker thread died unexpectedly")
        
        request = AsyncRequest(coro_func, args, kwargs)
        
        # Submit to worker queue
        self.loop.call_soon_threadsafe(self.async_queue.put_nowait, request)
        
        # Wait for result (with generous timeout for ML operations)
        if not request.done.wait(timeout=300):  # 5 minute timeout
            raise TimeoutError("Async operation timed out after 5 minutes")
        
        if request.exception:
            raise request.exception
        
        return request.result


@st.cache_resource
def get_mcp_worker():
    """
    Get or create the persistent MCP worker.
    Uses @st.cache_resource to persist across Streamlit reruns.
    """
    return MCPWorker()


def run_async(coro_func, *args, **kwargs):
    """
    Run an async function in the persistent worker task.
    
    IMPORTANT: Pass the async FUNCTION (not a coroutine object).
    The function will be called inside the worker task to ensure
    all operations happen in the same task context.
    
    Usage:
        # Instead of: run_async(some_async_func())
        # Use:        run_async(some_async_func)
        # Or with args: run_async(some_async_func, arg1, arg2, kwarg=value)
    """
    worker = get_mcp_worker()
    return worker.submit(coro_func, *args, **kwargs)


# ============================================================================
# EAGER MODEL PRELOAD - Load models at UI launch instead of on first request
# ============================================================================
async def eager_preload_mcp_servers():
    """
    Initialize all MCP tool agents so their server processes (and ML models)
    are started and loaded once at app startup. This runs inside the MCP worker
    task so the same context is used for subsequent requests.
    """
    from functions.internal_functions.face_func import FaceMatchingEKYCAgent
    from functions.internal_functions.sign_func import SignatureVerificationAgent
    from functions.internal_functions.morph_func import DocumentFraudDetectionAgent
    from functions.internal_functions.anti_spoof_func import AntiSpoofingAgent

    for name, agent_class in [
        ("Face Matching", FaceMatchingEKYCAgent),
        ("Signature Verification", SignatureVerificationAgent),
        ("Document Fraud Detection", DocumentFraudDetectionAgent),
        ("Anti-Spoofing", AntiSpoofingAgent),
    ]:
        try:
            await agent_class().initialize()
            print(f"  ✅ {name} server ready", flush=True)
        except Exception as e:
            print(f"  ⚠️ {name} preload failed: {e}", file=sys.stderr, flush=True)


async def init_single_agent(agent_class):
    """Initialize one MCP agent (used for UI progress display)."""
    await agent_class().initialize()


def _get_preload_agents():
    """Return list of (display_name, agent_class) for eager preload."""
    from functions.internal_functions.face_func import FaceMatchingEKYCAgent
    from functions.internal_functions.sign_func import SignatureVerificationAgent
    from functions.internal_functions.morph_func import DocumentFraudDetectionAgent
    from functions.internal_functions.anti_spoof_func import AntiSpoofingAgent
    return [
        ("Face Matching", FaceMatchingEKYCAgent),
        ("Signature Verification", SignatureVerificationAgent),
        ("Document Fraud Detection", DocumentFraudDetectionAgent),
        ("Anti-Spoofing", AntiSpoofingAgent),
    ]


@st.cache_resource
def ensure_models_preloaded():
    """
    Eagerly start all MCP tool servers so models load at UI launch.
    Called once; subsequent reruns reuse the cached result.
    """
    get_mcp_worker()  # Ensure worker exists
    run_async(eager_preload_mcp_servers)
    return True


# Import the agent creation function from main2.py
from main2 import create_ekyc_agent

# ============================================================================
# PAGE CONFIGURATION
# ============================================================================
st.set_page_config(
    page_title="bluetick-kyc",
    page_icon="🔐",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ============================================================================
# CUSTOM CSS
# ============================================================================
st.markdown("""
<style>
    /* Hide Streamlit header toolbar (Deploy, settings buttons) */
    header[data-testid="stHeader"] {
        display: none !important;
    }
    #MainMenu {
        display: none !important;
    }
    .stDeployButton {
        display: none !important;
    }
    
    /* Dark theme base */
    .stApp {
        background-color: #000000;
        color: #ffffff;
    }
    
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #ffffff;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.2rem;
        color: #cccccc;
        text-align: center;
        margin-bottom: 2rem;
    }
    .chat-message {
        padding: 1rem;
        border-radius: 0.5rem;
        margin-bottom: 1rem;
        display: flex;
        flex-direction: column;
        color: #ffffff;
    }
    .user-message {
        background-color: #1a3a5c;
        margin-left: 20%;
        color: #ffffff;
    }
    .assistant-message {
        background-color: #2d2d2d;
        margin-right: 20%;
        color: #ffffff;
    }
    .stButton>button {
        width: 100%;
    }
    .verification-card {
        padding: 1.5rem;
        border-radius: 0.5rem;
        background-color: #1a1a1a;
        border-left: 4px solid #4a9eff;
        margin-bottom: 1rem;
        color: #ffffff;
    }
    .info-box {
        padding: 1rem;
        background-color: #1a2a3a;
        border-radius: 0.5rem;
        border-left: 4px solid #4a9eff;
        margin-bottom: 1rem;
        color: #ffffff;
    }
    
    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background-color: #111111;
        color: #ffffff;
    }
    
    [data-testid="stSidebar"] * {
        color: #ffffff !important;
    }
    
    /* Text elements */
    p, span, label, h1, h2, h3, h4, h5, h6, li {
        color: #ffffff !important;
    }
    
    /* Input fields */
    .stTextInput input, .stSelectbox select {
        background-color: #2d2d2d;
        color: #ffffff;
    }
    
    /* Chat input area styling */
    .chat-input-container {
        position: fixed;
        bottom: 0;
        left: 0;
        right: 0;
        background-color: #000000;
        padding: 1rem;
        border-top: 1px solid #333333;
        z-index: 1000;
    }
    
    /* Uploaded images preview */
    .uploaded-images-preview {
        background-color: #1a1a1a;
        padding: 0.5rem;
        border-radius: 0.5rem;
        margin-bottom: 0.5rem;
        border: 1px solid #333333;
    }
    
    .image-thumbnail {
        display: inline-block;
        position: relative;
        margin: 0.3rem;
    }
    
    .image-badge {
        background-color: #4a9eff;
        color: white;
        padding: 0.2rem 0.5rem;
        border-radius: 0.3rem;
        font-size: 0.8rem;
        margin: 0.2rem;
        display: inline-block;
    }
    
    /* Verification status styling */
    .verification-status {
        background: linear-gradient(90deg, #1a3a5c, #2d4a6f, #1a3a5c);
        background-size: 200% 100%;
        animation: shimmer 2s infinite;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #4a9eff;
        margin: 1rem 0;
        color: #ffffff;
    }
    
    @keyframes shimmer {
        0% { background-position: 200% 0; }
        100% { background-position: -200% 0; }
    }
    
    .status-icon {
        display: inline-block;
        animation: rotate 1s linear infinite;
    }
    
    @keyframes rotate {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
    }
    
    .progress-bar {
        width: 100%;
        height: 4px;
        background-color: #2d2d2d;
        border-radius: 2px;
        overflow: hidden;
        margin-top: 0.5rem;
    }
    
    .progress-fill {
        height: 100%;
        background: linear-gradient(90deg, #4a9eff, #6bb6ff, #4a9eff);
        background-size: 200% 100%;
        animation: progress 1.5s ease-in-out infinite;
    }
    
    @keyframes progress {
        0% { width: 0%; background-position: 200% 0; }
        50% { width: 70%; background-position: 0% 0; }
        100% { width: 100%; background-position: -200% 0; }
    }
    
    /* Modal styling */
    .upload-modal-header {
        font-size: 1.5rem;
        font-weight: bold;
        color: #4a9eff;
        margin-bottom: 1rem;
        padding-bottom: 0.5rem;
        border-bottom: 2px solid #333333;
    }
    
    .upload-instructions {
        background-color: #1a2a3a;
        padding: 0.75rem;
        border-radius: 0.5rem;
        border-left: 3px solid #4a9eff;
        margin-bottom: 1rem;
        font-size: 0.9rem;
    }
</style>
""", unsafe_allow_html=True)

# ============================================================================
# SESSION STATE INITIALIZATION
# ============================================================================
if 'conversation_history' not in st.session_state:
    st.session_state.conversation_history = []

if 'messages_display' not in st.session_state:
    st.session_state.messages_display = []

if 'agent_initialized' not in st.session_state:
    st.session_state.agent_initialized = False

if 'ekyc_agent' not in st.session_state:
    st.session_state.ekyc_agent = None

if 'model_client' not in st.session_state:
    st.session_state.model_client = None

if 'uploaded_images' not in st.session_state:
    st.session_state.uploaded_images = []

if 'show_uploader' not in st.session_state:
    st.session_state.show_uploader = False

if 'verification_in_progress' not in st.session_state:
    st.session_state.verification_in_progress = False

if 'verification_stage' not in st.session_state:
    st.session_state.verification_stage = ""

if 'assistant_greeting_shown' not in st.session_state:
    st.session_state.assistant_greeting_shown = False

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def save_uploaded_file(uploaded_file, prefix="temp"):
    """Save uploaded file and return the path"""
    if uploaded_file is not None:
        file_path = f"{prefix}_{int(time.time() * 1000)}_{uploaded_file.name}"
        with open(file_path, "wb") as f:
            f.write(uploaded_file.getbuffer())
        return file_path
    return None

def cleanup_temp_files():
    """Clean up temporary files"""
    import glob
    temp_files = glob.glob("temp_*")
    for f in temp_files:
        try:
            os.remove(f)
        except:
            pass

def toggle_uploader():
    """Toggle the file uploader visibility"""
    st.session_state.show_uploader = not st.session_state.show_uploader

def start_verification():
    """Start the verification process"""
    st.session_state.verification_in_progress = True
    st.session_state.show_uploader = False
    st.session_state.verification_stage = "Preparing images for analysis..."

# ============================================================================
# AGENT INITIALIZATION
# ============================================================================
async def initialize_agent():
    """Initialize the bluetick-kyc assistant using main2.py's create_ekyc_agent function"""
    try:
        agent, model_client = await create_ekyc_agent()
        return agent, model_client
    except Exception as e:
        # Don't use st.error here - it runs in background thread
        # Just return the error, handle it in main thread
        print(f"Error initializing agent: {e}")
        raise e

# ============================================================================
# HEADER
# ============================================================================
st.markdown('<div class="main-header">🔐 bluetick-kyc</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Secure Identity Verification Powered by AI</div>', unsafe_allow_html=True)

# ============================================================================
# SIDEBAR
# ============================================================================
with st.sidebar:
    st.header("🛠️ Quick Actions")
    
    verification_type = st.selectbox(
        "Select Verification Type",
        ["Chat Mode", "Face Matching", "Signature Verification", 
         "Document Fraud Detection", "Anti-Spoof Check"]
    )
    
    # File uploaders based on verification type
    if verification_type == "Face Matching":
        st.subheader("Upload Images")
        st.markdown('<div class="info-box">📸 Upload an ID document image and a selfie image to verify identity.</div>', unsafe_allow_html=True)
        
        id_image = st.file_uploader("ID Document Image", type=['jpg', 'jpeg', 'png'], key="id_img")
        selfie_image = st.file_uploader("Selfie Image", type=['jpg', 'jpeg', 'png'], key="selfie_img")
        
        if st.button("🔍 Verify Identity", type="primary"):
            if id_image and selfie_image:
                id_path = save_uploaded_file(id_image, "temp_id")
                selfie_path = save_uploaded_file(selfie_image, "temp_selfie")
                
                prompt = f"Please verify identity by comparing the faces in these images:\n\nID Image: {id_path}\nSelfie Image: {selfie_path}\n\nProvide a clear verification result with confidence score."
                st.session_state.auto_prompt = prompt
                st.rerun()
            else:
                st.warning("⚠️ Please upload both images")
    
    elif verification_type == "Signature Verification":
        st.subheader("Upload Signatures")
        st.markdown('<div class="info-box">✍️ Upload two signature images to verify if they match.</div>', unsafe_allow_html=True)
        
        sig1 = st.file_uploader("First Signature", type=['jpg', 'jpeg', 'png'], key="sig1")
        sig2 = st.file_uploader("Second Signature", type=['jpg', 'jpeg', 'png'], key="sig2")
        
        if st.button("🔍 Verify Signatures", type="primary"):
            if sig1 and sig2:
                sig1_path = save_uploaded_file(sig1, "temp_sig1")
                sig2_path = save_uploaded_file(sig2, "temp_sig2")
                
                prompt = f"Please verify if these signatures match:\n\nFirst Signature: {sig1_path}\nSecond Signature: {sig2_path}\n\nProvide a detailed comparison and verification result."
                st.session_state.auto_prompt = prompt
                st.rerun()
            else:
                st.warning("⚠️ Please upload both signatures")
    
    elif verification_type == "Document Fraud Detection":
        st.subheader("Upload Document")
        st.markdown('<div class="info-box">📄 Upload a document (utility bill, etc.) to check for fraud or tampering.</div>', unsafe_allow_html=True)
        
        doc_image = st.file_uploader("Document to Verify", type=['jpg', 'jpeg', 'png'], key="doc")
        
        if st.button("🔍 Check for Fraud", type="primary"):
            if doc_image:
                doc_path = save_uploaded_file(doc_image, "temp_doc")
                
                prompt = f"Please analyze this document for fraud or tampering:\n\nDocument Path: {doc_path}\n\nProvide a detailed fraud detection analysis."
                st.session_state.auto_prompt = prompt
                st.rerun()
            else:
                st.warning("⚠️ Please upload a document")
    
    elif verification_type == "Anti-Spoof Check":
        st.subheader("Liveness Detection")
        st.markdown('<div class="info-box">🎭 Run anti-spoofing and liveness detection using the backend camera/image capture.</div>', unsafe_allow_html=True)
        
        if st.button("🔍 Run Liveness Check", type="primary"):
            prompt = "Please run anti-spoof and liveness detection. Capture an image and provide a comprehensive liveness analysis with the results."
            st.session_state.auto_prompt = prompt
            st.rerun()
    
    st.divider()
    
    if st.button("🗑️ Clear Chat"):
        st.session_state.conversation_history = []
        st.session_state.messages_display = []
        st.session_state.uploaded_images = []
        st.session_state.verification_in_progress = False
        st.rerun()
    
    st.markdown("---")
    st.caption(f"🕐 Session: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

# ============================================================================
# MAIN CHAT INTERFACE
# ============================================================================

# Preload all ML models at UI launch (so first request is fast)
if st.session_state.get("models_preload_done", False):
    # Already loaded (e.g. after rerun); ensure worker exists without showing status
    get_mcp_worker()
else:
    with st.status("🔄 Loading verification models...", expanded=True) as status:
        get_mcp_worker()
        agents = _get_preload_agents()
        for name, agent_class in agents:
            st.markdown(f"🚀 Starting MCP server for **{name}** (loading models)...")
            try:
                run_async(init_single_agent, agent_class)
                st.markdown(f"✅ MCP Session initialized for **{name}** (models loaded)")
                st.markdown(f"  ✅ **{name}** server ready")
            except Exception as e:
                st.markdown(f"  ⚠️ **{name}** preload failed: {e}")
        status.update(label="All verification models loaded", state="complete")
        st.session_state.models_preload_done = True

# Initialize agent on first run
if not st.session_state.agent_initialized:
    with st.spinner("🔄 Initializing bluetick-kyc..."):
        try:
            # Pass the function (not coroutine) to run in persistent worker task
            agent, model_client = run_async(initialize_agent)
            if agent:
                st.session_state.ekyc_agent = agent
                st.session_state.model_client = model_client
                st.session_state.agent_initialized = True
                st.success("✅ Agent initialized successfully!")
                time.sleep(1)
                st.rerun()
            else:
                st.error("❌ Failed to initialize agent. Please check your configuration and .env file.")
                st.stop()
        except Exception as e:
            st.error(f"❌ Initialization error: {e}")
            import traceback
            with st.expander("📋 See error details"):
                st.code(traceback.format_exc())
            st.stop()

# ============================================================================
# INITIAL GREETING FROM ASSISTANT (triggered once after agent is ready)
# ============================================================================
if st.session_state.agent_initialized and not st.session_state.assistant_greeting_shown:
    with st.spinner("🤖 Loading greeting from assistant..."):
        try:
            agent = st.session_state.ekyc_agent
            if agent is not None:
                hello_prompt = "Hello! Please introduce yourself briefly and tell the user how you can help with identity verification (face matching, signature verification, document fraud detection, anti-spoof). Keep it friendly and concise."
                user_message = TextMessage(content=hello_prompt, source="user")
                messages = [user_message]

                async def get_greeting_response(agent, messages):
                    return await agent.on_messages(
                        messages=messages,
                        cancellation_token=None
                    )

                response = run_async(get_greeting_response, agent, messages)

                if response and response.chat_message:
                    assistant_response = response.chat_message
                    if hasattr(assistant_response, 'content'):
                        content = assistant_response.content
                        if isinstance(content, str):
                            response_text = content
                        elif isinstance(content, list):
                            response_text = "\n".join([
                                part.text if hasattr(part, 'text') else str(part)
                                for part in content
                            ])
                        else:
                            response_text = str(content)

                        st.session_state.messages_display.append({"role": "assistant", "content": response_text})
                        st.session_state.conversation_history.append(user_message)
                        st.session_state.conversation_history.append(assistant_response)
                    else:
                        st.session_state.messages_display.append({"role": "assistant", "content": "Hello! I'm your bluetick-kyc assistant. How can I help you today?"})
                        st.session_state.conversation_history.append(user_message)
                else:
                    st.session_state.messages_display.append({"role": "assistant", "content": "Hello! I'm your bluetick-kyc assistant. I can help with face matching, signature verification, document fraud detection, and anti-spoof checks. How can I help you today?"})
                    st.session_state.conversation_history.append(user_message)

                st.session_state.assistant_greeting_shown = True
                st.rerun()
            else:
                st.session_state.assistant_greeting_shown = True
        except Exception as e:
            print(f"Greeting request failed: {e}", flush=True)
            st.session_state.messages_display.append({"role": "assistant", "content": "Hello! I'm your bluetick-kyc assistant. I can help with face matching, signature verification, document fraud detection, and anti-spoof checks. How can I help you today?"})
            st.session_state.assistant_greeting_shown = True
            st.rerun()

# Display chat messages
if len(st.session_state.messages_display) == 0:
    st.markdown("""
    <div class="info-box">
        <h3>👋 Welcome to bluetick-kyc!</h3>
        <p>I'm ready to help you with identity verification tasks. You can:</p>
        <ul>
            <li>Ask questions about identity verification procedures</li>
            <li>Use the sidebar to perform specific verification tasks</li>
            <li>Chat with me about document requirements</li>
            <li>Upload images for verification directly using the 📎 button</li>
        </ul>
        <p><strong>Try asking:</strong> "How does face matching work?" or use Quick Actions in the sidebar!</p>
    </div>
    """, unsafe_allow_html=True)

chat_container = st.container()
with chat_container:
    for msg in st.session_state.messages_display:
        if msg["role"] == "user":
            st.markdown(f"""
            <div class="chat-message user-message">
                <strong>👤 You:</strong><br>
                {msg["content"]}
            </div>
            """, unsafe_allow_html=True)
        else:
            content_html = msg["content"].replace('\n', '<br>')
            st.markdown(f"""
            <div class="chat-message assistant-message">
                <strong>🤖 bluetick-kyc:</strong><br>
                {content_html}
            </div>
            """, unsafe_allow_html=True)

# ============================================================================
# VERIFICATION STATUS INDICATOR
# ============================================================================
if st.session_state.verification_in_progress:
    st.markdown(f"""
    <div class="verification-status">
        <div style="display: flex; align-items: center; gap: 10px;">
            <span class="status-icon">⚙️</span>
            <div style="flex: 1;">
                <strong>Verification in Progress</strong><br>
                <small>{st.session_state.verification_stage}</small>
            </div>
        </div>
        <div class="progress-bar">
            <div class="progress-fill"></div>
        </div>
    </div>
    """, unsafe_allow_html=True)

# ============================================================================
# CHAT INPUT AREA WITH INTEGRATED UPLOAD
# ============================================================================

# Create columns for upload button and chat input
col_upload, col_chat = st.columns([1, 15])

with col_upload:
    upload_button = st.button("📎", help="Upload images", on_click=toggle_uploader)

# ============================================================================
# MODAL POPUP FOR FILE UPLOAD
# ============================================================================
@st.dialog("📎 Upload Images for Verification")
def upload_modal():
    """Modal dialog for uploading images"""
    
    st.markdown('<div class="upload-instructions">📸 Select up to 5 images (JPG, PNG) for verification tasks like face matching, signature verification, or document fraud detection.</div>', unsafe_allow_html=True)
    
    uploaded_files = st.file_uploader(
        "Choose your images",
        type=['jpg', 'jpeg', 'png'],
        accept_multiple_files=True,
        key="modal_uploader",
        label_visibility="collapsed"
    )
    
    if uploaded_files:
        if len(uploaded_files) > 5:
            st.warning("⚠️ Maximum 5 images allowed. Only the first 5 will be used.")
            uploaded_files = uploaded_files[:5]
        
        st.markdown("---")
        st.markdown("**📋 Preview:**")
        
        # Display preview in grid
        cols = st.columns(min(len(uploaded_files), 3))
        
        for idx, uploaded_file in enumerate(uploaded_files):
            with cols[idx % 3]:
                st.image(uploaded_file, use_container_width=True)
                st.caption(f"✅ {uploaded_file.name}")
        
        st.markdown("---")
        
        col1, col2, col3 = st.columns([1, 1, 1])
        
        with col1:
            if st.button("🗑️ Clear All", use_container_width=True):
                st.session_state.uploaded_images = []
                st.rerun()
        
        with col2:
            if st.button("❌ Cancel", use_container_width=True):
                st.session_state.uploaded_images = []
                st.rerun()
        
        with col3:
            if st.button("✅ Upload & Verify", type="primary", use_container_width=True):
                # Save uploaded files
                saved_paths = []
                for idx, uploaded_file in enumerate(uploaded_files):
                    file_path = save_uploaded_file(uploaded_file, f"temp_modal_{idx}")
                    saved_paths.append(file_path)
                
                st.session_state.uploaded_images = saved_paths
                start_verification()
                st.rerun()
    else:
        st.info("👆 Click 'Browse files' to select images")
        
        col1, col2 = st.columns(2)
        with col2:
            if st.button("❌ Cancel", use_container_width=True):
                st.rerun()

# Show modal when upload button is clicked
if st.session_state.show_uploader:
    upload_modal()

# Display currently attached images (compact view)
if st.session_state.uploaded_images and not st.session_state.show_uploader and not st.session_state.verification_in_progress:
    with st.container():
        st.markdown(
            f'<div class="image-badge">📎 {len(st.session_state.uploaded_images)} image(s) attached - Ready to verify</div>',
            unsafe_allow_html=True
        )

# Chat input
with col_chat:
    prompt = st.chat_input("💬 Ask me anything about identity verification...")

# Handle auto-prompt from sidebar actions
if 'auto_prompt' in st.session_state:
    prompt = st.session_state.auto_prompt
    del st.session_state.auto_prompt

# Process user input OR handle verification with images
if prompt or (st.session_state.verification_in_progress and st.session_state.uploaded_images):
    # If verification just started, auto-generate a prompt based on sidebar mode
    if st.session_state.verification_in_progress and not prompt:
        image_paths = st.session_state.uploaded_images
        num_images = len(image_paths)
        path_list = "\n".join(f"- Image {i+1}: {p}" for i, p in enumerate(image_paths))

        if verification_type == "Face Matching":
            if num_images >= 2:
                prompt = f"""Perform FACE MATCHING verification on these two images:
- ID Image: {image_paths[0]}
- Selfie Image: {image_paths[1]}

Use face_matching_tool with face_image="{image_paths[1]}" and id_image="{image_paths[0]}"
Provide the verification result with confidence score."""
            else:
                prompt = f"""The user wants to perform FACE MATCHING but has only uploaded one image ({image_paths[0]}).
Face matching requires exactly TWO images: an ID/reference image and a selfie image.
Please ask the user to upload the second image so you can proceed with face verification.
Do NOT run any other tool (such as document fraud detection) on this single image."""

        elif verification_type == "Signature Verification":
            if num_images >= 2:
                prompt = f"""Perform SIGNATURE VERIFICATION on these two images:
- Reference Signature: {image_paths[0]}
- Query Signature: {image_paths[1]}

Use signature_verification_tool with reference_signature="{image_paths[0]}" and query_signature="{image_paths[1]}"
Provide the verification result with similarity score."""
            else:
                prompt = f"""The user wants to perform SIGNATURE VERIFICATION but has only uploaded one image ({image_paths[0]}).
Signature verification requires exactly TWO images: a reference signature and a query/test signature.
Please ask the user to upload the second image so you can proceed with signature verification.
Do NOT run any other tool (such as document fraud detection) on this single image."""

        elif verification_type == "Document Fraud Detection":
            prompt = f"""Please analyze the document at path "{image_paths[0]}" for fraud detection.

Use the document_fraud_detection_tool with the document_image parameter set to "{image_paths[0]}".

After running the tool, provide:
1. The fraud detection result (AUTHENTIC or FRAUDULENT)
2. The confidence/risk level
3. A clear recommendation (ACCEPT or REJECT)

DO NOT ask for additional information. The image path is: {image_paths[0]}
Proceed immediately with the fraud detection analysis using this path."""

        elif verification_type == "Anti-Spoof Check":
            prompt = f"""Please run anti-spoof and liveness detection on the image at path "{image_paths[0]}".
Provide a comprehensive liveness analysis with the results."""

        else:
            # Chat Mode — don't prescribe any tool; let the agent converse
            prompt = f"""The user has uploaded {num_images} image(s):
{path_list}

Ask the user what they would like to do with these images. Do NOT assume a task or run any tool until the user tells you what verification they need."""
    
    # Build message with image context if images are uploaded
    full_prompt = prompt
    if st.session_state.uploaded_images:
        full_prompt += "\n\n**Image Paths (use these directly with the tools):**\n"
        for idx, img_path in enumerate(st.session_state.uploaded_images, 1):
            full_prompt += f"- Image {idx} path: {img_path}\n"
        full_prompt += "\n**CRITICAL INSTRUCTION**: Use the image paths provided above directly as parameters to the verification tools. DO NOT ask for file paths - they are already provided. Execute the appropriate tool NOW with these paths."
    
    # Add user message to display
    display_content = prompt if not st.session_state.verification_in_progress else "Verify these images"
    if st.session_state.uploaded_images:
        display_content += f"\n📎 [{len(st.session_state.uploaded_images)} image(s) attached]"
    
    st.session_state.messages_display.append({"role": "user", "content": display_content})
    
    # Add to conversation history
    user_message = TextMessage(content=full_prompt, source="user")
    st.session_state.conversation_history.append(user_message)
    
    # Display user message immediately
    with chat_container:
        st.markdown(f"""
        <div class="chat-message user-message">
            <strong>👤 You:</strong><br>
            {display_content}
        </div>
        """, unsafe_allow_html=True)
    
    # Update verification stage
    if st.session_state.verification_in_progress:
        st.session_state.verification_stage = "Processing images with AI agent..."
    
    # Get agent response
    with st.spinner("🤔 Processing your request..."):
        try:
            # Simulate verification stages
            if st.session_state.verification_in_progress:
                st.session_state.verification_stage = "Extracting features from images..."
                time.sleep(0.5)
                
                st.session_state.verification_stage = "Running verification algorithms..."
                time.sleep(0.5)
                
                st.session_state.verification_stage = "Analyzing results..."
            
            # IMPORTANT: Capture agent and messages BEFORE running async
            # (st.session_state can't be accessed from background thread)
            agent = st.session_state.ekyc_agent
            messages = list(st.session_state.conversation_history)  # Copy the list
            
            if agent is None:
                st.error("❌ Agent not initialized. Please refresh the page.")
                st.stop()
            
            # Define async function to get response
            async def get_agent_response(agent, messages):
                response = await agent.on_messages(
                    messages=messages,
                    cancellation_token=None
                )
                return response
            
            # Execute async function in persistent worker task
            # Pass function and args separately (not a coroutine object)
            response = run_async(get_agent_response, agent, messages)
            
            # Extract response content
            if response and response.chat_message:
                assistant_response = response.chat_message
                if hasattr(assistant_response, 'content'):
                    content = assistant_response.content
                    if isinstance(content, str):
                        response_text = content
                    elif isinstance(content, list):
                        response_text = "\n".join([ 
                            part.text if hasattr(part, 'text') else str(part) 
                            for part in content
                        ])
                    else:
                        response_text = str(content)
                    
                    # Add to display and history
                    st.session_state.messages_display.append({
                        "role": "assistant", 
                        "content": response_text
                    })
                    st.session_state.conversation_history.append(assistant_response)
                    
                    # Clear uploaded images and verification status after processing
                    st.session_state.uploaded_images = []
                    st.session_state.show_uploader = False
                    st.session_state.verification_in_progress = False
                    st.session_state.verification_stage = ""
                    
                    # Rerun to display new message
                    st.rerun()
                    
        except Exception as e:
            st.error(f"❌ Error processing request: {str(e)}")
            st.session_state.verification_in_progress = False
            st.session_state.verification_stage = ""
            import traceback
            with st.expander("📋 See error details"):
                st.code(traceback.format_exc())

# ============================================================================
# FOOTER
# ============================================================================
st.markdown("---")
st.markdown("""
<div style="text-align: center; color: #cccccc; padding: 1rem;">
    <small>🔐 bluetick-kyc | Identity Verification System</small><br>
    <small>Built with Streamlit | Using main2_copy.py agent backend</small>
</div>
""", unsafe_allow_html=True)