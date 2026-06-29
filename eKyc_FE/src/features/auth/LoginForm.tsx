import React, { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { User, Lock, Eye, EyeOff, LoaderCircle, ShieldCheck } from "lucide-react";
import { useSnackbar } from "../../contexts/snackbarContext";
import logger from "../../utils/logger";
import {
  isAuthenticated,
  loginWithPassword,
} from "../../services/authService";


const labelClass = "mb-2 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-300";
const inputClass = "ekyc-input-glass pl-11";
const inputClassPr = "ekyc-input-glass pl-11 pr-12";

export default function LoginForm() {
  const navigate = useNavigate();
  const { showSuccess, showError } = useSnackbar();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [isCheckingSession, setIsCheckingSession] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [emailError, setEmailError] = useState("");
  const [passwordError, setPasswordError] = useState("");

  // Check if user is already logged in
  const checkExistingLogin = useCallback(async () => {
    try {
      // Check whether a local authenticated session already exists
      const authenticated = await isAuthenticated();
      if (authenticated) {
        navigate("/dashboard", { replace: true });
        return;
      }
      setIsCheckingSession(false);
    } catch (error) {
      logger.error("Error checking existing login:", error);
      setIsCheckingSession(false);
      // Continue to show login page if check fails
    }
  }, [navigate]);

  // Check existing session on mount
  useEffect(() => {
    setIsCheckingSession(true);
    void checkExistingLogin();
  }, [checkExistingLogin]);

  const handleLogin = async () => {
    setEmailError("");
    setPasswordError("");

    if (!email) {
      setEmailError("Email is required");
      return;
    }

    if (!/^\S+@\S+\.\S+$/.test(email)) {
      setEmailError("Enter a valid email address");
      return;
    }

    if (!password) {
      setPasswordError("Password is required");
      return;
    }
    if (password.length < 6) {
      setPasswordError("Password must be at least 6 characters");
      return;
    }
    setIsSubmitting(true);
    try {
      await loginWithPassword(email, password);
      showSuccess("Login successful! Redirecting...");

      setTimeout(() => {
        navigate("/dashboard");
      }, 1000);
    } catch (error) {
      logger.error("Login error:", error);
      const errorMessage =
        error instanceof Error ? error.message : "Invalid username or password";
      setPasswordError(errorMessage);
      showError(errorMessage);
      setIsSubmitting(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void handleLogin();
  };

  return (
    <div className="w-full py-2">
      <p className="text-center text-xs font-semibold uppercase tracking-[0.14em] text-cyan-400">
        bluetick-kyc
      </p>
      <h1 className="mt-2 text-center !text-3xl font-bold text-white">
        Sign in to your workspace
      </h1>
      <p className="mt-2 text-center text-sm text-slate-400">
        Continue to the bluetick-kyc identity verification platform.
      </p>

      <form onSubmit={handleSubmit} className="mt-8 space-y-5">
        <div>
          <label
            htmlFor="email"
            className={labelClass}
          >
            Email<span className="text-red-400">*</span>
          </label>
          <div className="relative">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-cyan-400/70">
              <User className="h-5 w-5" />
            </span>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                setEmailError("");
              }}
              placeholder="name@example.com"
              className={`${inputClass}${emailError ? " ekyc-input-glass-error" : ""}`}
            />
          </div>
          {emailError && (
            <p className="mt-1 text-sm text-red-400">{emailError}</p>
          )}
        </div>

        <div>
          <div className="mb-2 flex items-center justify-between">
            <label
              htmlFor="password"
              className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-300"
            >
              Password<span className="text-red-400">*</span>
            </label>
          </div>
          <div className="relative">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-cyan-400/70">
              <Lock className="h-5 w-5" />
            </span>
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                setPasswordError("");
              }}
              placeholder="Enter your password"
              className={`${inputClassPr}${passwordError ? " ekyc-input-glass-error" : ""}`}
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 !border-none !p-0 !m-0 !bg-transparent"
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? (
                <EyeOff className="h-5 w-5" />
              ) : (
                <Eye className="h-5 w-5" />
              )}
            </button>
          </div>
          {passwordError && (
            <p className="mt-1 text-sm text-red-400">{passwordError}</p>
          )}
        </div>

        <div className="flex items-center gap-2">
          <input
            id="remember"
            type="checkbox"
            checked={rememberMe}
            onChange={(e) => setRememberMe(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-cyan-700 focus:ring-cyan-500"
          />
          <label
            htmlFor="remember"
            className="text-sm font-medium text-slate-300"
          >
            Remember me
          </label>
        </div>

        <button
          type="submit"
          disabled={isSubmitting || isCheckingSession}
          className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#1E40AF] py-3 font-semibold text-white shadow-lg shadow-blue-900/20 transition hover:brightness-110 focus:outline-none focus:ring-2 focus:ring-[#1E40AF] focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-70"
        >
          {isSubmitting ? (
            <>
              <LoaderCircle className="h-4 w-4 animate-spin" />
              Signing in...
            </>
          ) : isCheckingSession ? (
            <>
              <LoaderCircle className="h-4 w-4 animate-spin" />
              Checking session...
            </>
          ) : (
            "Sign In"
          )}
        </button>
      </form>

      <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
        <span className="ekyc-trust-badge">
          <ShieldCheck className="h-2.5 w-2.5 text-cyan-400/70" />
          ISO 27001
        </span>
        <span className="ekyc-trust-badge">GDPR</span>
        <span className="ekyc-trust-badge">SOC 2</span>
        <span className="ekyc-trust-badge">PCI DSS</span>
      </div>

      <p className="mt-5 text-center text-sm text-slate-400">
        New to bluetick-kyc?{" "}
        <Link
          to="/auth/register"
          className="font-semibold text-cyan-400 hover:text-cyan-300 transition-colors"
        >
          Create an account
        </Link>
      </p>
    </div>
  );
}
