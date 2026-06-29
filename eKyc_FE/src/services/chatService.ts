import config from "../config";
import logger from "../utils/logger";

export type OutgoingMessageType = "chat" | "face_match" | "signature_match" | "morph_detect" | "anti_spoof";

export interface OutgoingChatMessage {
    type: "chat";
    message: string;
}

export interface OutgoingFaceMatchMessage {
    type: "face_match";
    id_image_b64: string;
    selfie_image_b64: string;
}

export interface OutgoingSignatureMatchMessage {
    type: "signature_match";
    reference_b64: string;
    query_b64: string;
}

export interface OutgoingMorphDetectMessage {
    type: "morph_detect";
    document_image_b64: string;
}

export interface OutgoingAntiSpoofMessage {
    type: "anti_spoof";
}

export type OutgoingMessage =
    | OutgoingChatMessage
    | OutgoingFaceMatchMessage
    | OutgoingSignatureMatchMessage
    | OutgoingMorphDetectMessage
    | OutgoingAntiSpoofMessage;

export interface IncomingMessage {
    type: "response" | "error" | "connected" | "connection_error";
    content: string;
    task?: string;
    decision?: Record<string, unknown> | null;
    metadata?: Record<string, unknown> | null;
}

export type ConnectionState = "closed" | "connecting" | "open" | "closing" | "reconnecting";

export type MessageListener = (data: IncomingMessage) => void;

function getWebSocketUrl(): string {
    const rawBase = (import.meta.env.VITE_WS_BASE_URL ?? config.apiBaseUrl ?? "").toString().trim();
    const rawMode = (import.meta.env.VITE_WS_SECURE_MODE ?? "auto").toString().trim().toLowerCase();
    const normalizedMode = rawMode === "secure" || rawMode === "wss" || rawMode === "true"
        ? "secure"
        : rawMode === "insecure" || rawMode === "ws" || rawMode === "false"
            ? "insecure"
            : "auto";

    const fallbackOrigin = window.location.origin;
    const baseUrl = rawBase.startsWith("ws://") || rawBase.startsWith("wss://") || rawBase.startsWith("http://") || rawBase.startsWith("https://")
        ? new URL(rawBase)
        : new URL(`http://${rawBase || "127.0.0.1:8765"}`, fallbackOrigin);

    let protocol: "ws:" | "wss:";
    if (normalizedMode === "secure") {
        protocol = "wss:";
    } else if (normalizedMode === "insecure") {
        protocol = "ws:";
    } else if (baseUrl.protocol === "https:" || baseUrl.protocol === "wss:" || window.location.protocol === "https:") {
        protocol = "wss:";
    } else {
        protocol = "ws:";
    }

    const host = baseUrl.host || baseUrl.hostname;
    const path = baseUrl.pathname.replace(/\/$/, "") || "";
    return `${protocol}//${host}${path}`;
}

const WS_URL = getWebSocketUrl();

const RECONNECT_BASE_DELAY_MS = 1000;
const RECONNECT_MAX_DELAY_MS = 30000;
const RECONNECT_MAX_ATTEMPTS = 2;

class ChatWebSocket {
    private ws: WebSocket | null = null;
    private url: string;
    private connectionState: ConnectionState = "closed";
    private listeners = new Set<MessageListener>();
    private sendQueue: string[] = [];
    private reconnectAttempts = 0;
    private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    private stateListeners = new Set<(state: ConnectionState) => void>();
    private closedByClient = false;

    constructor(url: string) {
        this.url = url;
    }

    getState(): ConnectionState {
        return this.connectionState;
    }

    onStateChange(callback: (state: ConnectionState) => void): () => void {
        this.stateListeners.add(callback);
        callback(this.connectionState);
        return () => this.stateListeners.delete(callback);
    }

    private setState(state: ConnectionState): void {
        if (this.connectionState === state) return;
        this.connectionState = state;
        this.stateListeners.forEach((cb) => cb(state));
    }

    private log(message: string, ...args: unknown[]): void {
        if (config.enableLogging) {
            logger.info(`[ChatWS] ${message}`, ...args);
        }
    }

    connect(): void {
        if (this.ws?.readyState === WebSocket.OPEN) return;
        if (this.connectionState === "connecting" || this.connectionState === "reconnecting") return;
        if (this.ws?.readyState === WebSocket.CONNECTING) return;

        this.setState(this.reconnectAttempts > 0 ? "reconnecting" : "connecting");
        this.ws = new WebSocket(this.url);

        this.ws.onopen = () => {
            this.reconnectAttempts = 0;
            this.setState("open");
            this.log("Connected");
            this.flushSendQueue();
        };

        this.ws.onmessage = (event: MessageEvent) => {
            try {
                const data = JSON.parse(event.data as string) as IncomingMessage;
                this.listeners.forEach((cb) => {
                    try {
                        cb(data);
                    } catch (err) {
                        logger.error("Message listener error", err);
                    }
                });
            } catch (err) {
                logger.error("Invalid JSON from server", event.data, err);
            }
        };

        this.ws.onclose = () => {
            const wasUnexpected = !this.closedByClient;
            this.ws = null;
            this.setState("closed");
            this.log("Closed");
            if (wasUnexpected) {
                this.notifyConnectionError(
                    this.reconnectAttempts < RECONNECT_MAX_ATTEMPTS
                        ? "Connection lost. Please try again."
                        : "Connection lost. Please refresh the page or check your network."
                );
            }
            this.closedByClient = false;
            this.tryReconnect();
        };

        this.ws.onerror = () => {
            logger.error("WebSocket error");
            this.notifyConnectionError("Connection error. Please check your network.");
        };
    }

    private tryReconnect(): void {
        if (this.reconnectAttempts >= RECONNECT_MAX_ATTEMPTS) {
            this.log("Max reconnect attempts reached");
            return;
        }
        const delay = Math.min(
            RECONNECT_BASE_DELAY_MS * Math.pow(2, this.reconnectAttempts),
            RECONNECT_MAX_DELAY_MS
        );
        this.reconnectAttempts += 1;
        this.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts}/${RECONNECT_MAX_ATTEMPTS})`);
        this.reconnectTimer = setTimeout(() => {
            this.reconnectTimer = null;
            this.connect();
        }, delay);
    }

    private notifyConnectionError(content: string): void {
        const data: IncomingMessage = { type: "connection_error", content };
        this.listeners.forEach((cb) => {
            try {
                cb(data);
            } catch (err) {
                logger.error("Connection error listener error", err);
            }
        });
    }

    private flushSendQueue(): void {
        while (this.sendQueue.length > 0 && this.ws?.readyState === WebSocket.OPEN) {
            const msg = this.sendQueue.shift();
            if (msg) this.ws.send(msg);
        }
    }

    send(
        message: string,
        images: Array<{ name: string; data: string }>,
        type: string = "",
        frame: string = "",
        metadata?: Record<string, unknown>
    ): void {
        const payload = { message, images, frame, type: type, metadata };
        const raw = JSON.stringify(payload);
        if (this.ws?.readyState === WebSocket.OPEN) {
            this.ws.send(raw);
            return;
        }
        this.sendQueue.push(raw);
        if (this.connectionState === "closed") {
            this.connect();
        }
    }

    subscribe(listener: MessageListener): () => void {
        this.listeners.add(listener);
        if (this.connectionState === "closed" && this.reconnectAttempts === 0) {
            this.connect();
        }
        return () => this.listeners.delete(listener);
    }

    onMessage(callback: (event: MessageEvent) => void): void {
        this.subscribe((data) => callback({ data: JSON.stringify(data) } as MessageEvent));
    }

    close(): void {
        this.closedByClient = true;
        if (this.reconnectTimer) {
            clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }
        this.reconnectAttempts = RECONNECT_MAX_ATTEMPTS;
        if (this.ws) {
            this.setState("closing");
            this.ws.close();
            this.ws = null;
        }
        this.setState("closed");
        this.sendQueue = [];
        this.log("Closed by client");
    }
}

export const chatWebSocket = new ChatWebSocket(WS_URL);
