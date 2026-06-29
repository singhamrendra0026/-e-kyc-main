import { useSearchParams, useLocation } from "react-router-dom";
import { VerificationPanel } from "./VerificationPanel";
import type { PanelVerificationType } from "./VerificationPanel";
const VALID_TYPES: PanelVerificationType[] = [
  "full",
  "face_match",
  "signature_match",
  "morph_detect",
  "anti_spoof",
];

function parseType(value: string | null): PanelVerificationType {
  if (value && VALID_TYPES.includes(value as PanelVerificationType)) {
    return value as PanelVerificationType;
  }
  return "full";
}

export function VerificationPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const type = parseType(searchParams.get("type"));
  const newChatKey = (location.state as { newChat?: number })?.newChat;

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col">
      <VerificationPanel
        key={newChatKey ?? type}
      />
    </div>
  );
}
