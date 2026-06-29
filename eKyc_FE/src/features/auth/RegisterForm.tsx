import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { User, Lock, Eye, EyeOff } from "lucide-react";
import { useSnackbar } from "../../contexts/snackbarContext";
import logger from "../../utils/logger";
import { registerWithPassword } from "../../services/authService";

const inputBase =
  "w-full rounded-xl border border-slate-200 bg-white/90 py-3 text-slate-800 outline-none transition focus:border-cyan-500 focus:ring-4 focus:ring-cyan-500/10";
const inputWithIconLeft = "pl-10 pr-4";
const inputWithToggle = "pl-10 pr-12";
const labelClass =
  "mb-2 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-600";
const iconLeftClass =
  "pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-cyan-700/80";
const inputError = "border-red-500 focus:border-red-500 focus:ring-red-500/20";

export default function RegisterForm() {
  const navigate = useNavigate();
  const { showSuccess, showError } = useSnackbar();

  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);

  const [usernameError, setUsernameError] = useState("");
  const [emailError, setEmailError] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [confirmPasswordError, setConfirmPasswordError] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const handleRegister = async () => {
    setUsernameError("");
    setEmailError("");
    setPasswordError("");
    setConfirmPasswordError("");

    if (!username) {
      setUsernameError("Username is required");
      return;
    }
    if (username.length < 3) {
      setUsernameError("Username must be at least 3 characters");
      return;
    }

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
    if (!confirmPassword) {
      setConfirmPasswordError("Please confirm your password");
      return;
    }
    if (password !== confirmPassword) {
      setConfirmPasswordError("Passwords do not match");
      return;
    }

    setIsLoading(true);

    try {
      const result = await registerWithPassword(email, password, username);
      void result;

      showSuccess("Registration successful! Redirecting...");
      navigate("/dashboard");
    } catch (error) {
      logger.error("Registration error:", error);
      const errorMessage =
        error instanceof Error
          ? error.message
          : "Registration failed. Please try again.";
      setPasswordError(errorMessage);
      showError(errorMessage);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void handleRegister();
  };

  return (
    <div className="w-full py-2">
      <p className="text-center text-xs font-semibold uppercase tracking-[0.14em] text-cyan-700">
        New Workspace
      </p>
      <h1 className="mt-2 text-center !text-3xl font-bold text-slate-900">
        Create bluetick-kyc Account
      </h1>
      <p className="mt-2 text-center text-sm text-slate-500">
        Set up secure access and start verification workflows.
      </p>

      <form onSubmit={handleSubmit} className="mt-8 space-y-5">
        <div>
          <label htmlFor="username" className={labelClass}>
            Username<span className="text-red-500">*</span>
          </label>
          <div className="relative">
            <span className={`${iconLeftClass}`}>
              <User className="h-5 w-5" />
            </span>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => {
                setUsername(e.target.value);
                setUsernameError("");
              }}
              placeholder="username"
              className={`${inputBase} ${inputWithIconLeft} ${usernameError ? inputError : ""}`}
            />
          </div>
          {usernameError && (
            <p className="mt-1 text-sm text-red-500">{usernameError}</p>
          )}
        </div>

        <div>
          <label htmlFor="email" className={labelClass}>
            Email<span className="text-red-500">*</span>
          </label>
          <div className="relative">
            <span className={`${iconLeftClass}`}>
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
              className={`${inputBase} ${inputWithIconLeft} ${emailError ? inputError : ""}`}
            />
          </div>
          {emailError && (
            <p className="mt-1 text-sm text-red-500">{emailError}</p>
          )}
        </div>

        <div>
          <label htmlFor="password" className={labelClass}>
            Password<span className="text-red-500">*</span>
          </label>
          <div className="relative">
            <span className={iconLeftClass}>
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
              className={`${inputBase} ${inputWithToggle} ${passwordError ? inputError : ""}`}
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-700 !border-none !p-0 !m-0 !bg-transparent"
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
            <p className="mt-1 text-sm text-red-500">{passwordError}</p>
          )}
        </div>
        <div>
          <label htmlFor="confirm" className={labelClass}>
            Confirm<span className="text-red-500">*</span>
          </label>
          <div className="relative">
            <span className={iconLeftClass}>
              <Lock className="h-5 w-5" />
            </span>
            <input
              id="confirm"
              type={showConfirm ? "text" : "password"}
              value={confirmPassword}
              onChange={(e) => {
                setConfirmPassword(e.target.value);
                setConfirmPasswordError("");
              }}
              className={`${inputBase} ${inputWithToggle} ${confirmPasswordError ? inputError : ""}`}
            />
            <button
              type="button"
              onClick={() => setShowConfirm(!showConfirm)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-700 !border-none !p-0 !m-0 !bg-transparent"
              aria-label={showConfirm ? "Hide password" : "Show password"}
            >
              {showConfirm ? (
                <EyeOff className="h-5 w-5" />
              ) : (
                <Eye className="h-5 w-5" />
              )}
            </button>
          </div>
          {confirmPasswordError && (
            <p className="mt-1 text-sm text-red-500">{confirmPasswordError}</p>
          )}
        </div>

        <button
          type="submit"
          disabled={isLoading}
          className="w-full rounded-xl bg-gradient-to-r from-cyan-700 via-blue-700 to-indigo-700 py-3 font-semibold text-white shadow-lg shadow-cyan-700/20 transition hover:brightness-105 focus:outline-none focus:ring-2 focus:ring-cyan-600 focus:ring-offset-2 disabled:opacity-70 disabled:cursor-not-allowed"
        >
          {isLoading ? "Creating account..." : "Create bluetick-kyc Account"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-600">
        Already have an account?{" "}
        <Link
          to="/auth/login"
          className="font-semibold text-cyan-700 hover:text-cyan-800"
        >
          Sign in
        </Link>
      </p>
    </div>
  );
}
