// Local auth — no external auth service required.
// Session is stored in localStorage and accepts any valid email + password.
import logger from "../utils/logger";

export type OAuthProvider = "google" | "github" | "microsoft";

interface SessionUser {
  id: string;
  username: string;
  email?: string;
}

interface PublicAuthConfig {
  requireEmailVerification: boolean;
  verifyEmailMethod: "code" | "link";
  resetPasswordMethod: "code" | "link";
  oAuthProviders: string[];
}

interface RegisterResult {
  requiresEmailVerification: boolean;
  user?: SessionUser;
}

interface StoredSession {
  id: string;
  username: string;
  email: string;
}

const SESSION_KEY = "ekyc_local_session";

const getStoredSession = (): StoredSession | null => {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as StoredSession;
  } catch {
    return null;
  }
};

const setStoredSession = (session: StoredSession): void => {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
};

const clearStoredSession = (): void => {
  localStorage.removeItem(SESSION_KEY);
};

export const getCurrentSession = async (): Promise<{ user: SessionUser | null }> => {
  const s = getStoredSession();
  if (!s) return { user: null };
  return { user: { id: s.id, username: s.username, email: s.email } };
};

export const isAuthenticated = async (): Promise<boolean> => Boolean(getStoredSession());

export const loginWithPassword = async (email: string, password: string): Promise<void> => {
  if (!email || !/^\S+@\S+\.\S+$/.test(email)) throw new Error("Invalid email address");
  if (!password || password.length < 6) throw new Error("Password must be at least 6 characters");
  const username = email.split("@")[0];
  setStoredSession({ id: `local-${Date.now()}`, username, email });
};

export const registerWithPassword = async (
  email: string,
  password: string,
  username: string
): Promise<RegisterResult> => {
  if (!email || !/^\S+@\S+\.\S+$/.test(email)) throw new Error("Invalid email address");
  if (!password || password.length < 6) throw new Error("Password must be at least 6 characters");
  if (!username || username.length < 3) throw new Error("Username must be at least 3 characters");
  setStoredSession({ id: `local-${Date.now()}`, username, email });
  return { requiresEmailVerification: false, user: { id: `local-${Date.now()}`, username, email } };
};

export const logout = async (): Promise<void> => {
  clearStoredSession();
};

export const getCurrentUser = async (): Promise<SessionUser | null> => {
  const s = getStoredSession();
  if (!s) return null;
  return { id: s.id, username: s.username, email: s.email };
};

export const getPublicAuthConfig = async (): Promise<PublicAuthConfig> => ({
  requireEmailVerification: false,
  verifyEmailMethod: "code",
  resetPasswordMethod: "code",
  oAuthProviders: [],
});

export const getEnabledOAuthProviders = async (): Promise<OAuthProvider[]> => [];

export const verifyEmailOtp = async (_email: string, _otp: string): Promise<void> => {};

export const resendVerificationCode = async (_email: string): Promise<void> => {};

export const sendResetCode = async (_email: string): Promise<void> => {
  throw new Error("Password reset is not available in local mode.");
};

export const resetPasswordWithCode = async (
  _email: string,
  _code: string,
  _newPassword: string
): Promise<void> => {
  throw new Error("Password reset is not available in local mode.");
};

export const loginWithOAuth = async (_provider: OAuthProvider): Promise<void> => {
  throw new Error("OAuth sign-in is not available in local mode.");
};

const authService = {
  logout,
  isAuthenticated,
  loginWithPassword,
  registerWithPassword,
  verifyEmailOtp,
  resendVerificationCode,
  sendResetCode,
  resetPasswordWithCode,
  loginWithOAuth,
  getCurrentSession,
  getPublicAuthConfig,
  getEnabledOAuthProviders,
  getCurrentUser,
};

export default authService;

if (import.meta.env.DEV) {
  logger.info("[auth] Local mode — sessions stored in localStorage.");
}

