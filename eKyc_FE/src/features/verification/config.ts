/**
 * Verification feature config: types, routes, and labels.
 */

/** Single page for all verification flows (chat or upload). Use with ?type=...&mode=chat|upload */
export const VERIFICATION_PAGE = "/dashboard/verify";

export type VerificationType =
  | "face_match"
  | "signature_match"
  | "morph_detect"
  | "anti_spoof";

export type VerificationMode = "chat" | "upload";

export interface VerificationMeta {
  type: VerificationType;
  title: string;
  description: string;
  accept?: string; // e.g. "image/*,.pdf"
  multiple?: boolean;
}