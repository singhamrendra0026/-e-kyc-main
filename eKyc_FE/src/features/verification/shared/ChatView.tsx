import { useState, useRef, useEffect, memo, useCallback } from "react";
import { Camera, Paperclip, Send, Upload, X } from "lucide-react";
import { Tooltip, Typography } from "@mui/material";
import { createMessageId, createTimestamp, getNow } from "../../../utils/chatMessageUtils";
import { fileToBase64 } from "../../../utils/fileUtils";
import { chatWebSocket, type OutgoingMessageType } from "../../../services/chatService";
import { FormattedText } from "../../../utils/textFormatter";
import { getCurrentUser } from "../../../services/authService";


interface AttachedFile {
  id: string;
  file: File;
  previewUrl?: string;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  attachedFiles?: AttachedFile[];
  decision?: {
    status?: string;
    decision?: string;
    reason_code?: string;
    similarity_score?: number;
    threshold?: number;
    review_margin?: number;
    note?: string;
  } | null;
  metadata?: Record<string, unknown> | null;
}


export interface VerificationTypeOption {
  value: string;
  label: string;
  icon?: React.ReactNode;
}

export interface UploadSlot {
  id: string;
  label: string;
  accept: string;
  fileLimit?: number;
}

export type UploadVariant = "upload" | "liveness";
type CameraMode = "anti_spoof" | "selfie_capture" | null;
type SelfieInputMode = "upload" | "webcam";

interface SelfieQualityResult {
  ok: boolean;
  reason?: string;
  score?: number;
  brightness?: number;
  sharpness?: number;
}

export interface AntiSpoofState {
  question_text?: string;
  remaining_time?: number;
  hold_progress?: string;
  status?: string;
  question_step?: number;
  total_questions?: number;
  validated_count?: number;
  min_required?: number;
  calibration_remaining?: number | null;
  result?: string;
  blinks?: number;
  blink_count?: number;
  head?: string;
  head_position?: string;
}

export interface UploadPromptForType {
  type: OutgoingMessageType;
  prompt: string;
  variant?: UploadVariant;
  slots?: UploadSlot[];
  allowLiveSelfie?: boolean;
}

interface ChatViewProps {
  placeholder?: string;
  verificationTypeOptions?: VerificationTypeOption[];
  getUploadPromptForType?: (type: string) => UploadPromptForType | null;
}

export function ChatView({
  placeholder = "Ask anything",
  verificationTypeOptions,
  getUploadPromptForType,
}: ChatViewProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [uploadedSlots, setUploadedSlots] = useState<Record<string, File | null>>({});
  const [attachedFiles, setAttachedFiles] = useState<AttachedFile[]>([]);
  const attachmentInputRef = useRef<HTMLInputElement>(null);
  const slotInputRefs = useRef<Record<string, HTMLInputElement | null>>({});
  const lastBotMessageRef = useRef<HTMLDivElement>(null);
  const loadingIndicatorRef = useRef<HTMLDivElement>(null);
  const createdImageUrlsRef = useRef<Set<string>>(new Set());
  const [slotDragOver, setSlotDragOver] = useState<string | null>(null);
  const [slotValidationErrors, setSlotValidationErrors] = useState<Record<string, string>>({});
  const [fullscreenImageUrl, setFullscreenImageUrl] = useState<string | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [processedFrameUrl, setProcessedFrameUrl] = useState<string | null>(null);
  const lastFrameUpdateRef = useRef(0);
  const FRAME_UPDATE_THROTTLE_MS = 50;
  const [, setAntiSpoofState] = useState<AntiSpoofState | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const antiSpoofIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const antiSpoofCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const [loadingMessage] = useState<string>("Verifying your request…");
  const [selectedVerificationType, setSelectedVerificationType] = useState<string>("full");
  const [cameraMode, setCameraMode] = useState<CameraMode>(null);
  const [selfieInputMode, setSelfieInputMode] = useState<SelfieInputMode>("upload");
  const [lastLivenessPassed, setLastLivenessPassed] = useState<boolean | null>(null);
  const [lastLivenessSessionId, setLastLivenessSessionId] = useState<string | null>(null);
  const [lastSelfieQuality, setLastSelfieQuality] = useState<SelfieQualityResult | null>(null);

  const parseDecisionPayload = (value: unknown): ChatMessage["decision"] => {
    if (!value || typeof value !== "object") return null;
    const d = value as Record<string, unknown>;
    return {
      status: typeof d.status === "string" ? d.status : undefined,
      decision: typeof d.decision === "string" ? d.decision : undefined,
      reason_code: typeof d.reason_code === "string" ? d.reason_code : undefined,
      similarity_score: typeof d.similarity_score === "number" ? d.similarity_score : undefined,
      threshold: typeof d.threshold === "number" ? d.threshold : undefined,
      review_margin: typeof d.review_margin === "number" ? d.review_margin : undefined,
      note: typeof d.note === "string" ? d.note : undefined,
    };
  };

  const [displayName, setDisplayName] = useState<string>("there");

  useEffect(() => {
    const loadUser = async () => {
      const user = await getCurrentUser();
      if (user) {
        setDisplayName(user.username || user.email || "there");
      }
    };

    void loadUser();
  }, []);

  const greetingName =
    displayName.includes("@")
      ? displayName.slice(0, displayName.indexOf("@"))
      : (displayName.split(/[\s.]/)[0] || displayName);

  const newChatGreeting = `Welcome back, ${greetingName}.`;

  const isNewChat =
    messages.length === 0 &&
    !isSending;

  const captureFrameAsBase64 = useCallback((): string | null => {
    const video = videoRef.current;
    let canvas = antiSpoofCanvasRef.current;
    if (!video || video.readyState < 2) return null;
    if (!canvas) {
      canvas = document.createElement("canvas");
      antiSpoofCanvasRef.current = canvas;
    }
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    ctx.drawImage(video, 0, 0);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.7);
    const base64 = dataUrl.split(",")[1] ?? null;
    return base64;
  }, []);

  const evaluateCurrentSelfieQuality = useCallback((): SelfieQualityResult => {
    const video = videoRef.current;
    const canvas = antiSpoofCanvasRef.current;
    if (!video || !canvas) {
      return { ok: false, reason: "Camera frame is not ready. Please retry." };
    }

    const width = video.videoWidth;
    const height = video.videoHeight;
    if (width < 320 || height < 320) {
      return { ok: false, reason: "Captured image is too small. Move closer and retry." };
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return { ok: false, reason: "Could not process image quality. Please retry." };
    }

    const image = ctx.getImageData(0, 0, width, height).data;
    const stride = 4;
    const sampleStep = 8;

    let brightnessSum = 0;
    let count = 0;
    const grayRows: number[][] = [];

    for (let y = 0; y < height; y += sampleStep) {
      const row: number[] = [];
      for (let x = 0; x < width; x += sampleStep) {
        const idx = (y * width + x) * stride;
        const r = image[idx];
        const g = image[idx + 1];
        const b = image[idx + 2];
        const gray = 0.299 * r + 0.587 * g + 0.114 * b;
        brightnessSum += gray;
        count += 1;
        row.push(gray);
      }
      grayRows.push(row);
    }

    const meanBrightness = count > 0 ? brightnessSum / count : 0;
    if (meanBrightness < 45) {
      return { ok: false, reason: "Image is too dark. Improve lighting and retake selfie.", brightness: meanBrightness };
    }
    if (meanBrightness > 220) {
      return { ok: false, reason: "Image is overexposed. Reduce light glare and retake selfie.", brightness: meanBrightness };
    }

    let lapSum = 0;
    let lapSqSum = 0;
    let lapCount = 0;
    for (let y = 1; y < grayRows.length - 1; y++) {
      for (let x = 1; x < grayRows[y].length - 1; x++) {
        const center = grayRows[y][x];
        const lap =
          (grayRows[y - 1][x] + grayRows[y + 1][x] + grayRows[y][x - 1] + grayRows[y][x + 1]) -
          (4 * center);
        lapSum += lap;
        lapSqSum += lap * lap;
        lapCount += 1;
      }
    }

    const lapMean = lapCount > 0 ? lapSum / lapCount : 0;
    const lapVariance = lapCount > 0 ? (lapSqSum / lapCount) - (lapMean * lapMean) : 0;
    if (lapVariance < 80) {
      return { ok: false, reason: "Image is blurry. Hold steady and retake selfie.", brightness: meanBrightness, sharpness: lapVariance };
    }

    const normalizedSharpness = Math.min(1, lapVariance / 250);
    const normalizedExposure = 1 - (Math.min(1, Math.abs(meanBrightness - 128) / 128));
    const score = Math.round(((0.65 * normalizedSharpness) + (0.35 * normalizedExposure)) * 100);

    return { ok: true, score, brightness: meanBrightness, sharpness: lapVariance };
  }, []);

  useEffect(() => {
    if (!cameraOpen) return;
    const videoEl = videoRef.current;
    let stream: MediaStream | null = null;
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "user" } })
      .then((s) => {
        stream = s;
        streamRef.current = s;
        if (videoRef.current) {
          videoRef.current.srcObject = s;
        } else {
          setTimeout(() => {
            if (videoRef.current && streamRef.current) {
              videoRef.current.srcObject = streamRef.current;
            }
          }, 100);
        }

        if (cameraMode === "anti_spoof") {
          chatWebSocket.send("", [], "anti_spoof_start");
        }
      })
      .catch((err: Error) => {
        setCameraError(err?.message ?? "Could not access camera");
        setCameraOpen(false);
      });
    return () => {
      if (antiSpoofIntervalRef.current) {
        clearInterval(antiSpoofIntervalRef.current);
        antiSpoofIntervalRef.current = null;
      }
      stream?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      if (videoEl) videoEl.srcObject = null;
    };
  }, [cameraOpen, cameraMode]);

  useEffect(() => {
    function handleEscape(e: KeyboardEvent) {
      if (e.key !== "Escape") return;
      if (fullscreenImageUrl) setFullscreenImageUrl(null);
      if (cameraOpen) {
        streamRef.current?.getTracks().forEach((t) => t.stop());
        streamRef.current = null;
        if (videoRef.current) videoRef.current.srcObject = null;
        setCameraOpen(false);
        setCameraError(null);
      }
    }
    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [fullscreenImageUrl, cameraOpen]);

  useEffect(() => {
    if (fullscreenImageUrl || cameraOpen) document.body.style.overflow = "hidden";
    else document.body.style.overflow = "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [fullscreenImageUrl, cameraOpen]);

  useEffect(() => {
    if (isSending) {
      loadingIndicatorRef.current?.scrollIntoView({ behavior: "smooth" });
    } else {
      lastBotMessageRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, selectedVerificationType, isSending]);

  useEffect(() => {
    const urlsSet = createdImageUrlsRef.current;
    return () => {
      urlsSet.forEach((url) => URL.revokeObjectURL(url));
    };
  }, []);

  const canSend = (input.trim().length > 0 || attachedFiles.length > 0) && !isSending;

  const handleAttachmentChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files?.length) return;
    const newEntries: { id: string; file: File; previewUrl?: string }[] = [];
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const id = `att-${Date.now()}-${i}`;
      const previewUrl = file.type.startsWith("image/") ? URL.createObjectURL(file) : undefined;
      if (previewUrl) createdImageUrlsRef.current.add(previewUrl);
      newEntries.push({ id, file, previewUrl });
    }
    setAttachedFiles((prev) => [...prev, ...newEntries]);
    e.target.value = "";
  };

  const removeAttachedFile = (id: string) => {
    setAttachedFiles((prev) => {
      const item = prev.find((a) => a.id === id);
      if (item?.previewUrl) {
        URL.revokeObjectURL(item.previewUrl);
        createdImageUrlsRef.current.delete(item.previewUrl);
      }
      return prev.filter((a) => a.id !== id);
    });
  };

  const closeCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraOpen(false);
    setCameraMode(null);
    setCameraError(null);
    setProcessedFrameUrl(null);
    setAntiSpoofState(null);
  };

  const handleLivenessRun = () => {
    setCameraMode("anti_spoof");
    setCameraError(null);
    setProcessedFrameUrl(null);
    setAntiSpoofState(null);
    setCameraOpen(true);
  };

  const handleSelfieCaptureRun = () => {
    setCameraMode("selfie_capture");
    setCameraError(null);
    setProcessedFrameUrl(null);
    setCameraOpen(true);
  };

  const handleCaptureSelfie = () => {
    const b64 = captureFrameAsBase64();
    if (!b64) {
      setCameraError("Unable to capture selfie. Please retry.");
      return;
    }

    const quality = evaluateCurrentSelfieQuality();
    setLastSelfieQuality(quality);
    if (!quality.ok) {
      setCameraError(quality.reason ?? "Selfie quality is not sufficient. Please retry.");
      return;
    }

    const byteChars = atob(b64);
    const bytes = new Uint8Array(byteChars.length);
    for (let i = 0; i < byteChars.length; i++) {
      bytes[i] = byteChars.charCodeAt(i);
    }

    const file = new File([bytes], `live-selfie-${Date.now()}.jpg`, { type: "image/jpeg" });
    const config = getUploadPromptForType?.(selectedVerificationType ?? "");
    const selfieSlot = config?.slots?.find((s) => s.id === "image-id2");
    if (selfieSlot) {
      const err = validateSlotFile(selfieSlot, file);
      if (err) {
        setCameraError(err);
        return;
      }
    }

    setUploadedSlots((prev) => ({ ...prev, ["image-id2"]: file }));
    setSlotValidationErrors((prev) => ({ ...prev, ["image-id2"]: "" }));
    setSelfieInputMode("webcam");
    closeCamera();
  };

  const handleVerificationTypeClick = (opt: VerificationTypeOption) => {
    if (isSending) return;

    if (opt.value === selectedVerificationType) {
      closeCamera();
      setUploadedSlots({});
      setSlotValidationErrors({});
      setSelfieInputMode("upload");
      setLastLivenessPassed(null);
      setLastLivenessSessionId(null);
      setLastSelfieQuality(null);
      setSelectedVerificationType("full");
      return;
    }

    closeCamera();
    setUploadedSlots({});
    setSlotValidationErrors({});
    setSelfieInputMode("upload");
    setLastLivenessPassed(null);
    setLastLivenessSessionId(null);
    setLastSelfieQuality(null);
    setSelectedVerificationType(opt.value);

    setIsSending(true);
    const userMsg: ChatMessage = {
      id: createMessageId("u"),
      role: "user",
      content: `Initiate ${opt.label}.`,
      timestamp: createTimestamp(),
    };

    setMessages((prev) => [...prev, userMsg]);
    chatWebSocket.send(userMsg.content, []);
  };

  const handleCloseCamera = () => {
    const wasAntiSpoof = cameraMode === "anti_spoof";
    closeCamera();
    if (!selectedVerificationType || selectedVerificationType === "full") return;
    if (wasAntiSpoof) {
      setLastLivenessPassed(false);
      setLastLivenessSessionId(null);
      setMessages((prev) => [
        ...prev,
        {
          id: createMessageId("a"),
          role: "assistant",
          content: "Anti-spoof session was cancelled.",
          timestamp: createTimestamp(),
        },
      ]);
      chatWebSocket.send("", [], "anti_spoof_stop");
    }
  };

  function validateSlotFile(slot: UploadSlot, file: File): string | null {
    if (slot.fileLimit != null && file.size > slot.fileLimit) {
      const mb = Math.round(slot.fileLimit / (1024 * 1024));
      return `File must be ${mb}MB or smaller.`;
    }
    const accept = (slot.accept ?? "").trim().toLowerCase();
    if (!accept) return null;
    const parts = accept.split(",").map((p) => p.trim());
    const type = file.type.toLowerCase();
    const matches = parts.some((part) => {
      if (part.endsWith("/*")) {
        const prefix = part.slice(0, -1);
        return type.startsWith(prefix) || (prefix === "image/" && type.startsWith("image/"));
      }
      if (part === ".pdf") return type === "application/pdf";
      return type === part || file.name.toLowerCase().endsWith(part);
    });
    if (!matches) {
      return `File type not allowed. Accepted: ${slot.accept}`;
    }
    return null;
  }

  const handleSlotFileChange = (slotId: string, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setSlotValidationErrors((prev) => ({ ...prev, [slotId]: "" }));
    if (file) {
      const config = getUploadPromptForType?.(selectedVerificationType ?? "");
      const slot = config?.slots?.find((s) => s.id === slotId);
      if (slot) {
        const err = validateSlotFile(slot, file);
        if (err) {
          setSlotValidationErrors((prev) => ({ ...prev, [slotId]: err }));
          e.target.value = "";
          return;
        }
      }
    }
    setUploadedSlots((prev) => ({ ...prev, [slotId]: file }));
    if (slotId === "image-id2" && file) {
      setSelfieInputMode("upload");
      setLastSelfieQuality(null);
    }
    e.target.value = "";
  };

  const handleSlotFileDrop = (slotId: string, e: React.DragEvent) => {
    e.preventDefault();
    setSlotDragOver(null);
    const file = e.dataTransfer.files?.[0];
    if (!file) return;
    setSlotValidationErrors((prev) => ({ ...prev, [slotId]: "" }));
    const config = getUploadPromptForType?.(selectedVerificationType ?? "");
    const slot = config?.slots?.find((s) => s.id === slotId);
    if (slot) {
      const err = validateSlotFile(slot, file);
      if (err) {
        setSlotValidationErrors((prev) => ({ ...prev, [slotId]: err }));
        return;
      }
    }
    setUploadedSlots((prev) => ({ ...prev, [slotId]: file }));
    if (slotId === "image-id2") {
      setSelfieInputMode("upload");
      setLastSelfieQuality(null);
    }
  };

  async function convertToBase64(files: AttachedFile[]) {
    try {
      const base64Files = await Promise.all(
        files.map(async (item) => { return { [item.id]: await fileToBase64(item.file) } })
      );
      return base64Files.reduce((acc, curr) => { return { ...acc, ...curr }; }, {});
    } catch (err) {
      console.error("[ChatView] fileToBase64 failed", err);
      return {};
    }
  }

  const handleMultiUploadSubmit = async () => {
    const config =
      selectedVerificationType && selectedVerificationType !== "full"
        ? getUploadPromptForType?.(selectedVerificationType)
        : null;
    if (!config?.slots?.length) return;
    const files = config.slots.map((s) => { return { id: s.id, file: uploadedSlots[s.id] } }).filter(Boolean) as { id: string, file: File }[];
    if (files.length !== config.slots.length) return;

    const newAttachedFiles: AttachedFile[] = files.map((f) => {
      if (f.file.type.startsWith("image/")) {
        const url = URL.createObjectURL(f.file);
        createdImageUrlsRef.current.add(url);
        return { id: f.id, file: f.file, previewUrl: url };
      }
      return f;
    });

    const userMsg: ChatMessage = {
      id: createMessageId("u"),
      role: "user",
      content: "",
      timestamp: createTimestamp(),
      attachedFiles: newAttachedFiles,
    };
    setMessages((prev) => [...prev, userMsg]);

    if (newAttachedFiles.length > 0) {
      setIsSending(true);
      const base64Files = await convertToBase64(newAttachedFiles);
      const images = newAttachedFiles
        .map((item) => ({
          name: item.id,
          data: base64Files[item.id] || "",
        }))
        .filter((x) => x.data);
      const metadata = config.type === "face_match"
        ? {
          selfie_source: selfieInputMode === "webcam" ? "webcam_capture" : "upload",
          liveness_passed: lastLivenessPassed === true,
          liveness_session_id: lastLivenessSessionId,
          selfie_quality_score: selfieInputMode === "webcam" ? (lastSelfieQuality?.score ?? null) : null,
          selfie_quality_brightness: selfieInputMode === "webcam" ? (lastSelfieQuality?.brightness ?? null) : null,
          selfie_quality_sharpness: selfieInputMode === "webcam" ? (lastSelfieQuality?.sharpness ?? null) : null,
          selfie_quality_note: selfieInputMode === "webcam" ? (lastSelfieQuality?.reason ?? null) : null,
        }
        : undefined;
      chatWebSocket.send("", images, config.type, "", metadata);
    }
    setUploadedSlots({});
    setSlotValidationErrors({});
    setSelfieInputMode("upload");
    setLastLivenessPassed(null);
    setLastLivenessSessionId(null);
    setLastSelfieQuality(null);
    config.slots.forEach((s) => {
      const inputEl = slotInputRefs.current[s.id];
      if (inputEl) inputEl.value = "";
    });
  };

  useEffect(() => {
    if (isNewChat) return;
    const unsubscribe = chatWebSocket.subscribe((data) => {
      const msgType = (data as { type?: string; service?: string }).type;
      const service = (data as { type?: string; service?: string })?.service as "chat" | "anti_spoof" | "face_match" | "signature_match" | "morph_detect" | undefined;
      if (msgType === "response") {
        setSelectedVerificationType(service ?? "full");
      }
      if (msgType === "anti_spoof_ready" && cameraMode === "anti_spoof") {
        if (antiSpoofIntervalRef.current) {
          clearInterval(antiSpoofIntervalRef.current);
          antiSpoofIntervalRef.current = null;
        }
        setAntiSpoofState((prev) => (prev ? { ...prev, result: undefined } : null));
        antiSpoofIntervalRef.current = setInterval(() => {
          const b64 = captureFrameAsBase64();
          if (b64) chatWebSocket.send("", [], "anti_spoof_frame", b64);
        }, 100);
        return;
      }
      if (msgType === "anti_spoof_result" && cameraMode === "anti_spoof") {
        const d = data as { frame?: string; state?: AntiSpoofState };
        if (d.state) setAntiSpoofState(d.state);
        if (d.frame) {
          const now = Date.now();
          if (now - lastFrameUpdateRef.current >= FRAME_UPDATE_THROTTLE_MS) {
            lastFrameUpdateRef.current = now;
            setProcessedFrameUrl(`data:image/jpeg;base64,${d.frame}`);
          }
        }
        return;
      }
      if (msgType === "anti_spoof_complete" && cameraMode === "anti_spoof") {
        if (antiSpoofIntervalRef.current) {
          clearInterval(antiSpoofIntervalRef.current);
          antiSpoofIntervalRef.current = null;
        }
        const d = data as { frame?: string; state?: AntiSpoofState; content?: string };
        if (d.state) setAntiSpoofState(d.state);
        const stateResult = ((d.state?.result ?? "") as string).toUpperCase();
        const passed = stateResult.includes("APPROVED") || stateResult.includes("VERIFIED");
        setLastLivenessPassed(passed);
        setLastLivenessSessionId(`liveness-${Date.now()}`);
        if (d.frame) setProcessedFrameUrl(`data:image/jpeg;base64,${d.frame}`);
        closeCamera();
        setMessages((prev) => [
          ...prev,
          {
            id: createMessageId("a"),
            role: "assistant",
            content: d.content ?? "Liveness detection completed.",
            timestamp: createTimestamp(),
          },
        ]);
        setIsSending(false);
        return;
      }
      if (data.type && data.type !== "connected") {
        setIsSending(false);
      }
      if (msgType === "response" || msgType === "trigger_anti_spoof") {
        const decision = msgType === "response"
          ? parseDecisionPayload((data as { decision?: unknown }).decision)
          : null;
        const metadata = (data as { metadata?: Record<string, unknown> }).metadata ?? null;
        setMessages((prev) => [
          ...prev,
          {
            id: createMessageId("a"),
            role: "assistant",
            content: (data as { content?: string }).content ?? "",
            timestamp: createTimestamp(),
            decision,
            metadata,
          },
        ]);
      }
      if (data.type === "error") {
        const d = data as { content?: string; service?: string };
        if (d.service === "anti_spoof") {
          if (antiSpoofIntervalRef.current) {
            clearInterval(antiSpoofIntervalRef.current);
            antiSpoofIntervalRef.current = null;
          }
          closeCamera();
          setCameraError(d.content || "Anti-spoof failed. Please try again.");
        }
        setMessages((prev) => [
          ...prev,
          {
            id: createMessageId("a-err"),
            role: "assistant",
            content: d.content || "Something went wrong.",
            timestamp: createTimestamp(),
          },
        ]);
      }
      if (data.type === "connection_error") {
        setMessages((prev) => [
          ...prev,
          {
            id: createMessageId("a-conn-err"),
            role: "assistant",
            content: data.content || "Connection problem. Please check your network and try again.",
            timestamp: createTimestamp(),
          },
        ]);
      }
    });
    return () => {
      unsubscribe();
      chatWebSocket.close();
    };
  }, [isNewChat, captureFrameAsBase64, cameraMode]);

  const sendMessage = async () => {
    if (!canSend) return;
    closeCamera();
    setSelectedVerificationType("full");
    setUploadedSlots({});
    const text = input.trim();
    const filesToSend: AttachedFile[] = [...attachedFiles];

    const { now, date: timestamp } = getNow();
    const userMsg: ChatMessage = {
      id: `u-${now}`,
      role: "user",
      content: text,
      timestamp,
      attachedFiles: filesToSend,
    };

    setAttachedFiles([]);
    const base64Payload = await convertToBase64(filesToSend);

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setIsSending(true);
    const images = filesToSend
      .map((item) => ({
        name: item.file.name || item.id,
        data: base64Payload[item.id] || "",
      }))
      .filter((x) => x.data);
    chatWebSocket.send(text, images);
  };

  const uploadConfig =
    selectedVerificationType && selectedVerificationType !== "full"
      ? getUploadPromptForType?.(selectedVerificationType)
      : null;

  const uploadBlockWidth = "w-[360px] min-w-[360px]";

  function renderLivenessBlock(config: UploadPromptForType) {
    return (
      <div className="flex justify-start !mt-2" key="liveness">
        <div className={`${uploadBlockWidth} ekyc-upload-card`}>
          <div className="ekyc-upload-header">
            <h4 className="text-sm font-semibold text-white">
              Liveness Detection
            </h4>
          </div>
          <div className="px-4 py-4">
            <p className="text-sm text-[#94A3B8]">
              {config.prompt}
            </p>
            {cameraError ? (
              <p className="mt-2 text-sm text-red-600 dark:text-red-400" role="alert">
                {cameraError}
              </p>
            ) : null}
            <button
              type="button"
              data-upload-submit
              onClick={handleLivenessRun}
              className="mt-3 inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-md transition hover:opacity-95"
            >
              Run detection
            </button>
          </div>
        </div>
      </div>
    );
  }

  function renderSlotsBlock(config: UploadPromptForType) {
    if (!config.slots?.length) return null;
    const isFaceMatchUpload = config.type === "face_match";
    return (
      <div className="flex justify-start" key="slots">
        <div className={`${uploadBlockWidth} ekyc-upload-card`}>
          <div className="ekyc-upload-header">
            <p className="ekyc-upload-header-text">
              Upload files
            </p>
          </div>
          <div className="space-y-4 px-4 py-4">
            {isFaceMatchUpload ? (
              <div className="rounded-lg border border-white/10 p-2">
                <p className="mb-2 text-xs text-[#94A3B8]">Selfie source</p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setSelfieInputMode("upload")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${selfieInputMode === "upload" ? "bg-white/20 text-white" : "bg-white/5 text-[#94A3B8]"}`}
                  >
                    Upload selfie
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelfieInputMode("webcam")}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${selfieInputMode === "webcam" ? "bg-white/20 text-white" : "bg-white/5 text-[#94A3B8]"}`}
                  >
                    Live webcam
                  </button>
                </div>
                {selfieInputMode === "webcam" ? (
                  <button
                    type="button"
                    onClick={handleSelfieCaptureRun}
                    className="mt-2 inline-flex items-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-xs font-semibold text-white"
                  >
                    <Camera className="h-3.5 w-3.5" />
                    {uploadedSlots["image-id2"] ? "Retake live selfie" : "Take live selfie"}
                  </button>
                ) : null}
                {cameraError && selfieInputMode === "webcam" ? (
                  <p className="mt-2 text-xs text-red-400" role="alert">{cameraError}</p>
                ) : null}
              </div>
            ) : null}
            {config.slots?.map((slot) => (
              <div key={slot.id} className="flex flex-col gap-2">
                <label className="ekyc-slot-label">
                  {slot.label}
                </label>
                <input
                  ref={(el) => {
                    slotInputRefs.current[slot.id] = el;
                  }}
                  type="file"
                  accept={slot.accept}
                  onChange={(e) => handleSlotFileChange(slot.id, e)}
                  className="hidden"
                  aria-label={slot.label}
                />
                <div
                  role="button"
                  tabIndex={0}
                  onClick={() => {
                    const disableSelfieUpload = isFaceMatchUpload && slot.id === "image-id2" && selfieInputMode === "webcam";
                    if (!disableSelfieUpload) slotInputRefs.current[slot.id]?.click();
                  }}
                  onKeyDown={(e) => {
                    const disableSelfieUpload = isFaceMatchUpload && slot.id === "image-id2" && selfieInputMode === "webcam";
                    if (e.key === "Enter" && !disableSelfieUpload) slotInputRefs.current[slot.id]?.click();
                  }}
                  onDragOver={(e) => {
                    const disableSelfieUpload = isFaceMatchUpload && slot.id === "image-id2" && selfieInputMode === "webcam";
                    if (disableSelfieUpload) return;
                    e.preventDefault();
                    e.dataTransfer.dropEffect = "copy";
                    setSlotDragOver(slot.id);
                  }}
                  onDragLeave={() => setSlotDragOver(null)}
                  onDrop={(e) => {
                    const disableSelfieUpload = isFaceMatchUpload && slot.id === "image-id2" && selfieInputMode === "webcam";
                    if (disableSelfieUpload) return;
                    handleSlotFileDrop(slot.id, e);
                  }}
                  className={`flex min-h-[44px] w-full cursor-pointer items-center gap-3 rounded-xl px-4 py-2.5 text-left text-sm font-medium transition ekyc-drop-zone${slotValidationErrors[slot.id]
                    ? " ekyc-drop-zone--error"
                    : slotDragOver === slot.id
                      ? " ekyc-drop-zone--drag"
                      : ""
                    }${isFaceMatchUpload && slot.id === "image-id2" && selfieInputMode === "webcam" ? " opacity-70 cursor-not-allowed" : ""}`}
                  title={uploadedSlots[slot.id]?.name}
                >
                  <span className="ekyc-drop-zone-icon flex h-9 w-9 shrink-0 items-center justify-center rounded-lg">
                    <Upload className="h-4 w-4 text-[#94A3B8]" />
                  </span>
                  <span className="min-w-0 flex-1 truncate">
                    {uploadedSlots[slot.id]
                      ? uploadedSlots[slot.id]!.name
                      : isFaceMatchUpload && slot.id === "image-id2" && selfieInputMode === "webcam"
                        ? "Use live webcam capture"
                        : "Drag and drop or choose file"}
                  </span>
                </div>
                {slotValidationErrors[slot.id] ? (
                  <p className="text-xs text-red-600 dark:text-red-400" role="alert">
                    {slotValidationErrors[slot.id]}
                  </p>
                ) : null}
                {slot.fileLimit != null && !slotValidationErrors[slot.id] ? (
                  <p className="text-xs text-[#64748B]">
                    Max size: {Math.round(slot.fileLimit / (1024 * 1024))}MB. Formats: JPEG, PNG.
                  </p>
                ) : null}
              </div>
            ))}
          </div>
          <div className="border-t border-white/10 px-4 py-3">
            <button
              type="button"
              data-upload-submit
              onClick={handleMultiUploadSubmit}
              disabled={!config.slots.every((s) => uploadedSlots[s.id] && !slotValidationErrors[s.id])}
              className="w-full rounded-xl px-4 py-3 text-sm font-semibold text-white transition hover:opacity-95 disabled:cursor-not-allowed disabled:bg-white/10 disabled:text-white/30"
            >
              Submit
            </button>
          </div>
        </div>
      </div>
    );
  }

  function renderUploadBlock() {
    if (uploadConfig?.variant === "liveness")
      return renderLivenessBlock(uploadConfig);
    if (uploadConfig?.variant === "upload" && uploadConfig?.slots?.length)
      return renderSlotsBlock(uploadConfig);
    return null;
  }

  function renderDecisionCard(decision: NonNullable<ChatMessage["decision"]>) {
    const decisionText = (decision.decision ?? "").toUpperCase();
    const toneClass =
      decisionText === "APPROVE"
        ? "border-emerald-400/50 bg-emerald-500/10 text-emerald-100"
        : decisionText === "REJECT"
          ? "border-red-400/50 bg-red-500/10 text-red-100"
          : "border-amber-400/50 bg-amber-500/10 text-amber-100";

    return (
      <div className={`min-w-0 max-w-[85%] rounded-xl border px-3 py-2 text-xs ${toneClass}`}>
        <div className="font-semibold tracking-wide">Decision: {decision.decision ?? "UNKNOWN"}</div>
        {typeof decision.similarity_score === "number" ? (
          <div>Similarity: {decision.similarity_score.toFixed(2)}%</div>
        ) : null}
        {typeof decision.threshold === "number" ? (
          <div>Threshold: {decision.threshold.toFixed(2)}%</div>
        ) : null}
        {typeof decision.review_margin === "number" ? (
          <div>Review Margin: ±{decision.review_margin.toFixed(2)}%</div>
        ) : null}
        {decision.reason_code ? <div>Reason: {decision.reason_code}</div> : null}
      </div>
    );
  }

  function renderChatInput() {
    return (
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage();
        }}
        className={`ekyc-chat-input flex min-w-0 flex-1 flex-col gap-2 py-2 pl-3 pr-2 transition-[box-shadow,border-color] ${attachedFiles.length > 0 ? "rounded-3xl" : "rounded-full"}`}
      >
        {attachedFiles.length > 0 ? (
          <div className="flex flex-wrap gap-2 pl-1">
            {attachedFiles.map(({ id, file, previewUrl }) => (
              <div
                key={id}
                className="relative flex h-14 w-14 shrink-0 overflow-hidden rounded-lg border border-gray-200 bg-gray-50 dark:border-gray-600 dark:bg-gray-700/50"
              >
                {previewUrl ? (
                  <img src={previewUrl} alt={file.name} className="h-full w-full object-cover" />
                ) : (
                  <div className="flex h-full w-full items-center justify-center px-1">
                    <span className="truncate text-[10px] font-medium text-gray-600 dark:text-gray-400" title={file.name}>
                      {file.name}
                    </span>
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => removeAttachedFile(id)}
                  className="absolute right-0.5 top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-black/60 text-white hover:bg-black/80 focus:outline-none !bg-black !p-0 !border-none"
                  aria-label={`Remove ${file.name}`}
                >
                  <span className="inline-flex text-white [&_svg]:h-3 [&_svg]:w-3 [&_svg]:shrink-0 [&_svg]:stroke-[2.5]">
                    <X aria-hidden />
                  </span>
                </button>
              </div>
            ))}
          </div>
        ) : null}
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <input
            ref={attachmentInputRef}
            type="file"
            multiple
            accept="image/jpeg,image/jpg,image/png"
            className="hidden"
            onChange={handleAttachmentChange}
            aria-hidden
          />
          <Tooltip title="Attach file" placement="top">
            <button
              type="button"
              onClick={() => attachmentInputRef.current?.click()}
              className="ekyc-attach-btn flex h-9 w-9 shrink-0 items-center justify-center !rounded-full transition-colors hover:opacity-90"
              aria-label="Attach file"
            >
              <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0">
                <Paperclip aria-hidden />
              </span>
            </button>
          </Tooltip>
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={placeholder}
            className="ekyc-input-field min-w-0 flex-1 bg-transparent px-2 py-1.5 text-sm outline-none"
          />
          <button
            type="submit"
            disabled={!canSend}
            data-chat-send
            className="flex h-9 w-9 shrink-0 items-center justify-center !rounded-full text-white shadow-md transition disabled:opacity-40 [&_svg]:h-4 [&_svg]:w-4 [&_svg]:shrink-0 [&_svg]:stroke-[2.5]"
            aria-label="Send"
          >
            <Send aria-hidden />
          </button>
        </div>
      </form>
    );
  }

  function renderFullscreenImage() {
    return fullscreenImageUrl ? <div
      className="fixed inset-0 z-[100] flex items-center text-justify justify-center bg-black/80 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Image fullscreen"
      onClick={() => setFullscreenImageUrl(null)}
    >
      <button
        type="button"
        onClick={() => setFullscreenImageUrl(null)}
        className="absolute right-4 top-4 rounded-full !bg-transparent p-2 text-white hover:bg-white/20 focus:outline-none focus:ring-2 focus:ring-white !p-0 "
        aria-label="Close"
      >
        <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M18 6 6 18" /><path d="m6 6 12 12" />
        </svg>
      </button>
      <img
        src={fullscreenImageUrl}
        alt="Upload fullscreen"
        className="max-h-full max-w-full object-contain"
        onClick={(e) => e.stopPropagation()}
      />
    </div> : null
  }

  function renderLivenessCamera() {
    return cameraOpen ? (
      <div
        className="fixed inset-0 z-[100] flex flex-col items-center justify-center bg-slate-900/95 p-4"
        role="dialog"
        aria-modal="true"
        aria-label={cameraMode === "selfie_capture" ? "Selfie capture camera" : "Liveness detection camera"}
      >
        <Tooltip title="Stop and close">
          <button
            type="button"
            onClick={handleCloseCamera}
            className="absolute top-4 right-4 z-[110] flex h-11 w-11 items-center justify-center rounded-full border-2 border-slate-500 bg-slate-800 text-white shadow-xl transition hover:bg-slate-700 hover:border-slate-400 focus:outline-none focus:ring-2 focus:ring-white focus:ring-offset-2 focus:ring-offset-slate-900"
            aria-label="Stop and close"
          >
            <X className="h-6 w-6 shrink-0 stroke-[2.5]" aria-hidden />
          </button>
        </Tooltip>
        <div className="relative flex max-h-full w-full max-w-2xl flex-col items-center">
          <div className="relative w-full h-full rounded-2xl overflow-hidden">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="w-full h-full rounded-2xl border-2 border-slate-600 bg-black object-cover shadow-xl"
              style={{ transform: "translateZ(0)", backfaceVisibility: "hidden" }}
            />
            {cameraMode === "anti_spoof" && processedFrameUrl ? (
              <img
                src={processedFrameUrl}
                alt="Processed frame"
                className="absolute inset-0 w-full h-full rounded-2xl object-cover pointer-events-none"
              />
            ) : (
              <p className="absolute bottom-3 left-3 right-3 text-center text-sm text-slate-300 drop-shadow-lg">
                {cameraMode === "selfie_capture"
                  ? "Position your face clearly, then capture selfie"
                  : "Position your face in the frame for liveness detection"}
              </p>
            )}
          </div>
          {cameraMode === "selfie_capture" ? (
            <button
              type="button"
              onClick={handleCaptureSelfie}
              className="mt-4 inline-flex items-center gap-2 rounded-xl bg-white/15 px-4 py-2 text-sm font-semibold text-white"
            >
              <Camera className="h-4 w-4" />
              Capture selfie
            </button>
          ) : null}
          {/* {!processedFrameUrl && (
            <p className="mt-3 text-sm text-slate-300">
              Position your face in the frame for liveness detection
            </p>
          )} */}
        </div>
      </div>
    ) : null
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {renderFullscreenImage()}
      {renderLivenessCamera()}
      <div className={`flex min-h-0 flex-1 flex-col overflow-hidden`}>
        {isNewChat ? (
          <div className="relative flex flex-col items-center w-full max-w-3xl mx-auto px-4 py-10 sm:py-14 h-full justify-center">
            <h1 className="text-center text-[32px] font-semibold tracking-tight pb-2 ekyc-heading">
              {newChatGreeting}
            </h1>
            <p className="text-center text-base sm:text-lg max-w-md pb-8 sm:pb-10 ekyc-muted">
              Select a verification workflow or ask the AI assistant to get started.
            </p>
            <div className="flex flex-nowrap justify-center gap-1.5 sm:gap-2 w-full max-w-full min-w-0">
              {verificationTypeOptions?.map((opt) => {
                const isSelected = selectedVerificationType === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => handleVerificationTypeClick(opt)}
                    className={`ekyc-verification-pill flex flex-1 min-w-0 items-center justify-center gap-1.5 sm:gap-2 rounded-full px-3 py-2.5 text-xs font-semibold shadow-sm transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-2 hover:shadow-md ${isSelected
                      ? "ekyc-verification-btn-selected shadow-md ekyc-focus-ring text-white"
                      : "ekyc-verification-unselected"
                      }`}
                  >
                    <span
                      className={`ekyc-verification-icon flex h-6 w-6 shrink-0 items-center justify-center rounded-full [&_svg]:h-3.5 [&_svg]:w-3.5 ${isSelected ? "bg-white/20 text-white" : "ekyc-unselected-icon"
                        }`}
                    >
                      {opt.icon ?? <span className="text-[10px] font-bold">{opt.label.slice(0, 1)}</span>}
                    </span>
                    <span>{opt.label}</span>
                  </button>
                );
              })}
            </div>
            <div className="w-full max-w-2xl mt-8 px-2 sm:px-0">
              {renderChatInput()}
            </div>
          </div>
        )
          : (
            <>
              <div
                className={`ekyc-scroll-area min-h-0 flex-1 space-y-5 overflow-y-auto overflow-x-hidden px-4 pt-5 dark:px-4 pb-3`}
              >
                {messages.map((msg) => (
                  <div
                    ref={lastBotMessageRef}
                    key={msg.id}
                    className={`flex max-w-4xl m-auto pb-3 flex-col gap-2 ${msg.role === "user" ? "items-end" : "items-start"}`}
                  >
                    {msg.attachedFiles?.length ? (
                      <div className="w-fit max-w-[85%] flex flex-col overflow-hidden rounded-2xl bg-white/90 shadow-lg shadow-slate-200/50 ring-1 ring-slate-200/60 dark:bg-slate-800/95 !shadow-[0] dark:ring-slate-600/60 !bg-transparent !ring-none !border-none">
                        <div className="flex flex-wrap flex-row-reverse gap-2">
                          {msg.attachedFiles.map((f) =>
                            f.previewUrl ? (
                              <button
                                key={f.id}
                                type="button"
                                onClick={() => setFullscreenImageUrl(f.previewUrl!)}
                                className="relative h-28 w-28 shrink-0 overflow-hidden rounded-xl border border-slate-200/60 bg-slate-50 p-0 focus:outline-none focus:ring-2 focus:ring-blue-300 dark:border-slate-600/60 dark:bg-slate-700/30 sm:h-32 sm:w-32 !p-0"
                              >
                                <img
                                  src={f.previewUrl}
                                  alt={f.file.name}
                                  className="h-full w-full object-fill"
                                />
                              </button>
                            ) : (
                              <div
                                key={f.id}
                                className="flex h-28 w-28 shrink-0 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/80 px-2 dark:border-slate-600 dark:bg-slate-700/30 sm:h-32 sm:w-32"
                              >
                                <span className="truncate text-center text-xs text-slate-500 dark:text-slate-400">
                                  {f.file.name}
                                </span>
                              </div>
                            )
                          )}
                        </div>
                      </div>
                    ) : null}
                    {msg.role === "assistant" && msg.decision ? renderDecisionCard(msg.decision) : null}
                    {msg.content ? (
                      <div
                        className={`min-w-0 max-w-[85%] overflow-hidden px-4 py-3 text-sm leading-relaxed text-justify ${msg.role === "user"
                          ? "ekyc-user-msg whitespace-pre-line text-white"
                          : "ekyc-bot-msg"
                          }`}
                      >
                        {msg.role === "user" ? (
                          msg.content
                        ) : (
                          <FormatMessage text={msg.content} />
                        )}
                      </div>
                    ) : null}
                  </div>
                ))}
                {isSending ? (
                  <div ref={loadingIndicatorRef} className="flex justify-start max-w-4xl m-auto pb-3">
                    <div className="ekyc-bot-msg flex max-w-[85%] items-start gap-3 px-4 py-3" aria-label="Bot is responding">
                      <span
                        className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-white/20 border-t-white/80"
                        aria-hidden
                      />
                      <span className="text-sm text-[#E2E8F0]">
                        {loadingMessage}
                      </span>
                    </div>
                  </div>
                ) : null}
                <div className="max-w-4xl m-auto pb-3">
                  {renderUploadBlock()}
                </div>
              </div>
              <footer className="flex min-w-0 flex-shrink-0 flex-col justify-center gap-3 p-3">
                {verificationTypeOptions && verificationTypeOptions.length > 0 ? (
                  <div className="flex flex-nowrap justify-center gap-1.5 sm:gap-2 w-full max-w-4xl mx-auto min-w-0">
                    {verificationTypeOptions.map((opt) => {
                      const isSelected = selectedVerificationType === opt.value;
                      return (
                        <Tooltip key={opt.value} title={isSelected ? `${opt.label} (click to deselect)` : opt.label} placement="top">
                          <button
                            type="button"
                            onClick={() => handleVerificationTypeClick(opt)}
                            className={`ekyc-verification-pill flex flex-1 min-w-0 items-center justify-center gap-1.5 sm:gap-2 rounded-full px-3 py-2.5 text-xs font-semibold shadow-sm transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-offset-2 ${isSelected
                              ? "ekyc-verification-btn-selected shadow-md ekyc-focus-ring text-white"
                              : "ekyc-verification-unselected"
                              }`}
                            disabled={isSending}
                          >
                            <span
                              className={`ekyc-verification-icon flex h-6 w-6 shrink-0 items-center justify-center rounded-full [&_svg]:h-3.5 [&_svg]:w-3.5 ${isSelected ? "bg-white/20 text-white" : "ekyc-unselected-icon"
                                }`}
                            >
                              {opt.icon ?? <span className="text-[10px] font-bold">{opt.label.slice(0, 1)}</span>}
                            </span>
                            <span>{opt.label}</span>
                          </button>
                        </Tooltip>
                      );
                    })}
                  </div>
                ) : null}
                <div className="flex w-full items-center gap-3 max-w-4xl m-auto">
                  {renderChatInput()}
                </div>
              </footer>
            </>
          )}
      </div>
    </div>
  );
}


const FormatMessage = memo(
  ({ text, style }: { text: string; style?: React.CSSProperties }) => {
    return (
      <Typography
        component="div"
        sx={{
          color: "#2d3748",
          fontSize: "14px",
          lineHeight: 1.7,
          fontFamily: '"Inter", "Segoe UI", -apple-system, sans-serif',
          ...style,
          "& .formatted-text-markdown": {
            "& p": {
              margin: "0 0 12px 0",
              "&:last-child": {
                marginBottom: 0,
              },
            },
            "& h2": {
              margin: "0 0 16px 0",
              fontSize: "18px",
              fontWeight: 700,
              color: "#1a365d",
              borderBottom: "2px solid #3182ce",
              paddingBottom: "8px",
              "&:first-of-type": {
                marginTop: 0,
              },
            },
            "& h3": {
              margin: "20px 0 12px 0",
              fontSize: "15px",
              fontWeight: 600,
              color: "#2b6cb0",
              display: "flex",
              alignItems: "center",
              "&::before": {
                content: '""',
                display: "inline-block",
                width: "4px",
                height: "16px",
                backgroundColor: "#3182ce",
                borderRadius: "2px",
                marginRight: "10px",
              },
              "&:first-of-type": {
                marginTop: 0,
              },
            },
            "& h4": {
              margin: "16px 0 8px 0",
              fontSize: "14px",
              fontWeight: 600,
              color: "#4a5568",
            },
            "& h5, & h6": {
              margin: "12px 0 6px 0",
              fontWeight: 600,
              color: "#4a5568",
            },
            "& ol": {
              margin: "8px 0 12px 0",
              paddingLeft: "20px",
              "& li": {
                marginBottom: "12px",
              },
              "& ul": {
                margin: "4px 0 0 0",
                paddingLeft: "0",
                listStyle: "none",
                "& li": {
                  marginBottom: "4px",
                  paddingLeft: "0",
                },
              },
            },
            "& > ul": {
              margin: "4px 0 8px 0",
              paddingLeft: "20px",
              "& li": {
                marginBottom: "4px",
              },
            },
            "& a": {
              color: "#3182ce",
              textDecoration: "none",
              fontWeight: 500,
              display: "inline-flex",
              alignItems: "center",
              gap: "4px",
              transition: "all 0.2s ease",
              fontSize: "13px",
              "&:hover": {
                color: "#2b6cb0",
                textDecoration: "underline",
              },
            },
            "& strong": {
              fontWeight: 600,
              color: "#1a202c",
            },
            "& code": {
              backgroundColor: "#edf2f7",
              padding: "2px 6px",
              borderRadius: "4px",
              fontSize: "0.9em",
              fontFamily: '"JetBrains Mono", "Fira Code", monospace',
              color: "#e53e3e",
            },
            "& pre": {
              backgroundColor: "#1a202c",
              color: "#e2e8f0",
              padding: "16px",
              borderRadius: "8px",
              overflow: "auto",
              margin: "12px 0",
              fontSize: "13px",
              "& code": {
                backgroundColor: "transparent",
                padding: 0,
                color: "#e2e8f0",
              },
            },
            "& blockquote": {
              borderLeft: "4px solid #3182ce",
              margin: "12px 0",
              padding: "8px 16px",
              backgroundColor: "#ebf8ff",
              borderRadius: "0 8px 8px 0",
              fontStyle: "italic",
              color: "#4a5568",
            },
            "& .metadata-container": {
              display: "flex",
              flexDirection: "column",
              gap: "6px",
              margin: "8px 0 12px 0",
              padding: 0,
              listStyle: "none",
            },
            "& .metadata-item": {
              display: "flex",
              alignItems: "flex-start",
              gap: "8px",
              padding: "4px 0",
            },
            "& .metadata-icon": {
              fontSize: "14px",
              flexShrink: 0,
              opacity: 0.8,
            },
            "& .metadata-label": {
              fontWeight: 600,
              color: "#64748b",
              minWidth: "85px",
              flexShrink: 0,
              fontSize: "13px",
              "&::after": {
                content: '":"',
              },
            },
            "& .metadata-value": {
              color: "#334155",
              flex: 1,
              fontSize: "13px",
              lineHeight: 1.5,
            },
            "& li strong": {
              fontWeight: 500,
              display: "inline-block",
            },
          },
          ".dark &": {
            color: "#e2e8f0",
            "& .formatted-text-markdown": {
              "& h2": {
                color: "#93c5fd",
                borderBottomColor: "#60a5fa",
              },
              "& h3": {
                color: "#93c5fd",
                "&::before": {
                  backgroundColor: "#60a5fa",
                },
              },
              "& h4, & h5, & h6": {
                color: "#cbd5e1",
              },
              "& a": {
                color: "#93c5fd",
                "&:hover": {
                  color: "#bfdbfe",
                },
              },
              "& strong": {
                color: "#f1f5f9",
              },
              "& code": {
                backgroundColor: "#334155",
                color: "#fca5a5",
              },
              "& pre": {
                backgroundColor: "#1e293b",
                color: "#e2e8f0",
                "& code": {
                  backgroundColor: "transparent",
                  color: "#e2e8f0",
                },
              },
              "& blockquote": {
                borderLeftColor: "#60a5fa",
                backgroundColor: "#1e3a5f",
                color: "#cbd5e1",
              },
              "& .metadata-label": {
                color: "#94a3b8",
              },
              "& .metadata-value": {
                color: "#cbd5e1",
              },
            },
          },
        }}
      >
        <FormattedText text={text} />
      </Typography>
    );
  }
);
