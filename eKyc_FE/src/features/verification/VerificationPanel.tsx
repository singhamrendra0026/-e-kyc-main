import { ScanFace, PenTool, FileSearch, ShieldCheck } from "lucide-react";
import { ChatView } from "./shared/ChatView";
import type { VerificationTypeOption } from "./shared/ChatView";
import type { VerificationType } from "./config";
import type { UploadPromptForType } from "./shared/ChatView";

export type PanelVerificationType = "full" | VerificationType;

const VERIFICATION_TYPE_OPTIONS: VerificationTypeOption[] = [
  { value: "face_matching", label: "Face Matching", icon: <ScanFace className="h-4 w-4" /> },
  { value: "signature_verification", label: "Signature", icon: <PenTool className="h-4 w-4" /> },
  { value: "document_fraud", label: "Document Fraud", icon: <FileSearch className="h-4 w-4" /> },
  { value: "anti_spoof", label: "Anti-Spoof", icon: <ShieldCheck className="h-4 w-4" /> },
];

export function VerificationPanel() {
  const getUploadPromptForType = (type: string): UploadPromptForType | null => {
    if (type === "face_matching") {
      return {
        type: "face_match",
        variant: "upload",
        prompt: "Upload your ID document and either upload a selfie or capture a live webcam selfie for face matching.",
        allowLiveSelfie: true,
        slots: [
          { id: "image-id1", label: "ID document", accept: "image/jpeg,image/jpg,image/png", fileLimit: 10 * 1024 * 1024, },
          { id: "image-id2", label: "Selfie", accept: "image/jpeg,image/jpg,image/png", fileLimit: 10 * 1024 * 1024, },
        ],
      };
    }
    if (type === "signature_verification") {
      return {
        type: "signature_match",
        variant: "upload",
        prompt: "Upload first and second signature for verification.",
        slots: [
          { id: "image-id1", label: "First signature", accept: "image/jpeg,image/jpg,image/png", fileLimit: 10 * 1024 * 1024 },
          { id: "image-id2", label: "Second signature", accept: "image/jpeg,image/jpg,image/png", fileLimit: 10 * 1024 * 1024 },
        ],
      };
    }
    if (type === "document_fraud") {
      return {
        type: "morph_detect",
        variant: "upload",
        prompt: "📄 Upload a document (utility bill, etc.) to check for fraud or tampering.",
        slots: [
          { id: "image-id1", label: "Document", accept: "image/jpeg,image/jpg,image/png", fileLimit: 10 * 1024 * 1024 },
        ],
      };
    }
    if (type === "anti_spoof") {
      return {
        type: "anti_spoof",
        variant: "liveness",
        prompt: "🎭 Run anti-spoofing and liveness detection using the backend camera/image capture.",
      };
    }
    return null;
  };

  const panelContent = (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden p-0">
      <ChatView
        placeholder="Ask anything"
        verificationTypeOptions={VERIFICATION_TYPE_OPTIONS}
        getUploadPromptForType={getUploadPromptForType}
      />
    </div>
  );

  return (
    <div
      className="mx-auto flex h-full min-h-0 w-full flex-1 flex-col"
      role="region"
      aria-label="Verification"
    >
      {panelContent}
    </div>
  );
}
