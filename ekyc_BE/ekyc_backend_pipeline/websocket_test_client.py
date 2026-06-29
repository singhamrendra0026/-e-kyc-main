# ============================================================================
# WebSocket Client for bluetick-kyc server
# ============================================================================
# Interactive chat client with image support.
#
# Usage:
#   python websocket_test_client.py                    # interactive chat
#   python websocket_test_client.py --test             # run automated tests
#   python websocket_test_client.py --port 9000        # custom port
#
# Inside interactive mode:
#   Type a message and press Enter to send.
#   Attach images by typing:  /image path/to/file.jpg
#   You can mix text and images in one turn — type your message, then
#   add /image lines, then send with an empty Enter.
#   Type 'exit' or 'quit' to disconnect.
#
# Examples:
#   > I want to verify my face
#   > /image C:\photos\id_card.jpg
#   > /image C:\photos\selfie.jpg
#   >                                      <-- press Enter on empty line to send
#
#   > Check this document for fraud
#   > /image C:\docs\bill.jpg
#   >
# ============================================================================
import argparse
import asyncio
import base64
import json
import sys
from pathlib import Path

try:
    import websockets
except ImportError:
    print("Install websockets: pip install websockets")
    sys.exit(1)

AGENT_TIMEOUT = 180


def image_to_base64(path: str) -> str:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    return base64.b64encode(p.read_bytes()).decode("ascii")


def _print_server_message(data: dict):
    msg_type = data.get("type", "unknown")
    content = data.get("content", "")
    if data.get("error"):
        print(f"\n[server error] {content}")
    elif msg_type == "connected":
        print(f"[connected] {content}")
    else:
        print(f"\nAssistant: {content}")


# ============================================================================
# Interactive chat mode
# ============================================================================
async def interactive_chat(uri: str):
    print(f"Connecting to {uri} ...")
    try:
        async with websockets.connect(
            uri, ping_interval=30, ping_timeout=10,
            max_size=10 * 1024 * 1024,
        ) as ws:
            first = await asyncio.wait_for(ws.recv(), timeout=10)
            _print_server_message(json.loads(first))

            print("\nType your message and press Enter.")
            print("Attach images:  /image path/to/file.jpg")
            print("Send empty line to submit (when images are queued).")
            print("Type 'exit' or 'quit' to disconnect.\n")

            while True:
                text_lines = []
                images = []

                try:
                    while True:
                        line = await asyncio.get_event_loop().run_in_executor(
                            None, lambda: input("You: " if not text_lines and not images else "  > ")
                        )

                        if line.strip().lower() in ("exit", "quit"):
                            print("Disconnecting.")
                            return

                        if line.strip().lower().startswith("/image "):
                            img_path = line.strip()[7:].strip().strip('"').strip("'")
                            try:
                                b64 = image_to_base64(img_path)
                                name = Path(img_path).name
                                images.append({"name": name, "data": b64})
                                print(f"       + attached {name} ({len(b64) // 1024} KB)")
                            except FileNotFoundError as e:
                                print(f"       ! {e}")
                            continue

                        if line.strip() == "" and (text_lines or images):
                            break

                        if line.strip() == "" and not text_lines and not images:
                            continue

                        text_lines.append(line)

                        if not images:
                            break

                except KeyboardInterrupt:
                    print("\nDisconnecting.")
                    return

                message_text = "\n".join(text_lines).strip()
                if not message_text and not images:
                    continue

                payload = {}
                if message_text:
                    payload["message"] = message_text
                if images:
                    payload["images"] = images

                await ws.send(json.dumps(payload))
                print("  ... waiting for response")

                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=AGENT_TIMEOUT)
                    data = json.loads(raw)
                    _print_server_message(data)
                    print()
                except asyncio.TimeoutError:
                    print("\n[timeout] Server took too long to respond.\n")

    except ConnectionRefusedError:
        print("Connection refused. Start the server: python websocket_server.py")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        raise


# ============================================================================
# Automated test mode
# ============================================================================
async def run_tests(
    uri: str,
    id_image_path: str | None = None,
    selfie_path: str | None = None,
    ref_sig_path: str | None = None,
    query_sig_path: str | None = None,
    document_path: str | None = None,
):
    print(f"Connecting to {uri} ...")
    passed = 0
    failed = 0

    try:
        async with websockets.connect(
            uri, ping_interval=30, ping_timeout=10,
            max_size=10 * 1024 * 1024,
        ) as ws:

            # ---- Connection ----
            print("\n--- Test: Connection ---")
            first = await asyncio.wait_for(ws.recv(), timeout=10)
            msg = json.loads(first)
            if msg.get("type") == "connected":
                print(f"   PASS - {msg.get('content', '')[:80]}")
                passed += 1
            else:
                print(f"   FAIL - Expected connected, got: {msg.get('type')}")
                failed += 1

            # ---- Invalid JSON ----
            print("\n--- Test: Invalid JSON ---")
            await ws.send("not json")
            err = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            if err.get("error"):
                print("   PASS")
                passed += 1
            else:
                print(f"   FAIL - {err}")
                failed += 1

            # ---- Empty message ----
            print("\n--- Test: Empty message ---")
            await ws.send(json.dumps({"message": ""}))
            err = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            if err.get("error"):
                print("   PASS")
                passed += 1
            else:
                print(f"   FAIL - {err}")
                failed += 1

            # ---- Chat ----
            print("\n--- Test: Chat ---")
            await ws.send(json.dumps({"message": "Hello! What can you do?"}))
            reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=AGENT_TIMEOUT))
            if reply.get("type") == "response" and not reply.get("error"):
                print(f"   PASS - {(reply.get('content') or '')[:120]}")
                passed += 1
            else:
                print(f"   FAIL - {reply}")
                failed += 1

            # ---- Face matching ----
            if id_image_path or selfie_path:
                has_both = bool(id_image_path and selfie_path)
                label = "2 images" if has_both else "1 image"
                print(f"\n--- Test: Face matching ({label}) ---")
                try:
                    images = []
                    if id_image_path:
                        images.append({"name": "id_card.jpg", "data": image_to_base64(id_image_path)})
                    if selfie_path:
                        images.append({"name": "selfie.jpg", "data": image_to_base64(selfie_path)})
                    msg_text = ("Please verify if the face in the selfie matches the ID card."
                                if has_both else "I want to do face matching.")
                    await ws.send(json.dumps({"message": msg_text, "images": images}))
                    reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=AGENT_TIMEOUT))
                    ok = reply.get("type") == "response" and not reply.get("error")
                    print(f"   {'PASS' if ok else 'FAIL'} - {(reply.get('content') or '')[:200]}")
                    passed += 1 if ok else 0
                    failed += 0 if ok else 1
                except FileNotFoundError as e:
                    print(f"   SKIP - {e}")

            # ---- Signature matching ----
            if ref_sig_path or query_sig_path:
                has_both = bool(ref_sig_path and query_sig_path)
                label = "2 images" if has_both else "1 image"
                print(f"\n--- Test: Signature ({label}) ---")
                try:
                    images = []
                    if ref_sig_path:
                        images.append({"name": "reference_signature.png", "data": image_to_base64(ref_sig_path)})
                    if query_sig_path:
                        images.append({"name": "query_signature.png", "data": image_to_base64(query_sig_path)})
                    msg_text = ("Please verify if these two signatures match."
                                if has_both else "I want to verify a signature.")
                    await ws.send(json.dumps({"message": msg_text, "images": images}))
                    reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=AGENT_TIMEOUT))
                    ok = reply.get("type") == "response" and not reply.get("error")
                    print(f"   {'PASS' if ok else 'FAIL'} - {(reply.get('content') or '')[:200]}")
                    passed += 1 if ok else 0
                    failed += 0 if ok else 1
                except FileNotFoundError as e:
                    print(f"   SKIP - {e}")

            # ---- Document fraud ----
            if document_path:
                print("\n--- Test: Document fraud ---")
                try:
                    images = [{"name": "document.jpg", "data": image_to_base64(document_path)}]
                    await ws.send(json.dumps({"message": "Check this document for fraud.", "images": images}))
                    reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=AGENT_TIMEOUT))
                    ok = reply.get("type") == "response" and not reply.get("error")
                    print(f"   {'PASS' if ok else 'FAIL'} - {(reply.get('content') or '')[:200]}")
                    passed += 1 if ok else 0
                    failed += 0 if ok else 1
                except FileNotFoundError as e:
                    print(f"   SKIP - {e}")

            print(f"\n{'='*50}")
            print(f"Results: {passed} passed, {failed} failed")

    except asyncio.TimeoutError:
        print("Timeout. Is the server running?")
        sys.exit(1)
    except ConnectionRefusedError:
        print("Connection refused. Start the server: python websocket_server.py")
        sys.exit(1)


# ============================================================================
# Entry point
# ============================================================================
if __name__ == "__main__":
    _script_dir = Path(__file__).resolve().parent
    _default_id = _script_dir / "data_set" / "face_data" / "faces" / "168917.jpg"
    _default_selfie = _script_dir / "data_set" / "face_data" / "roboflow_images" / "168917.jpg"
    _default_ref_sig = _script_dir / "data_set" / "sign_data" / "test" / "049" / "01_049.png"
    _default_query_sig = _script_dir / "data_set" / "sign_data" / "test" / "049" / "01_049.png"

    p = argparse.ArgumentParser(description="bluetick-kyc WebSocket client")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--test", action="store_true", help="Run automated tests instead of interactive chat")
    p.add_argument("--id-image", type=str, default=None)
    p.add_argument("--selfie", type=str, default=None)
    p.add_argument("--ref-sig", type=str, default=None)
    p.add_argument("--query-sig", type=str, default=None)
    p.add_argument("--document", type=str, default=None)
    p.add_argument("--use-defaults", action="store_true", help="Use default sample images (with --test)")
    args = p.parse_args()

    uri = f"ws://{args.host}:{args.port}"

    if args.test:
        id_path = args.id_image
        selfie = args.selfie
        ref_sig = args.ref_sig
        query_sig = args.query_sig
        if args.use_defaults:
            id_path = id_path or str(_default_id)
            selfie = selfie or str(_default_selfie)
            ref_sig = ref_sig or str(_default_ref_sig)
            query_sig = query_sig or str(_default_query_sig)
        asyncio.run(run_tests(uri, id_path, selfie, ref_sig, query_sig, args.document))
    else:
        asyncio.run(interactive_chat(uri))
