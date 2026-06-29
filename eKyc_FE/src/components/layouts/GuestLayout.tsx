import React from "react";
import { Link } from "react-router-dom";
import BrandLogo from "../BrandLogo";

interface GuestLayoutProps {
  children: React.ReactNode;
}

const GuestLayout: React.FC<GuestLayoutProps> = ({ children }) => {
  return (
    <div className="flex h-screen overflow-hidden">
      {/* ── Left panel: full-bleed image with branded overlay ── */}
      <div className="ekyc-split-left relative hidden lg:flex lg:w-[52%] xl:w-[58%] flex-col">
        <img
          src="/facial%20recognition.jpg"
          alt=""
          aria-hidden="true"
          className="absolute inset-0 h-full w-full object-cover"
        />
        <div className="ekyc-split-overlay absolute inset-0 flex flex-col p-10">
          {/* Top-left brand strip */}
          <BrandLogo
            size="lg"
            titleClassName="text-white drop-shadow"
            subtitleClassName="text-emerald-300"
            className="z-10"
          />

          {/* Vertically centered hero copy */}
          <div className="flex flex-1 items-center">
            <div className="z-10 text-left">
              <p className="mb-3 text-xs font-semibold uppercase tracking-[0.16em] text-cyan-400">
                bluetick-kyc
              </p>
              <h2 className="mb-4 text-4xl font-bold leading-tight text-white drop-shadow-md">
                AI-Powered<br />Identity Verification
              </h2>
              <p className="max-w-sm text-sm leading-relaxed text-slate-300">
                Secure, instant eKYC verification powered by advanced facial recognition and intelligent document analysis.
              </p>
              {/* Small feature row */}
              <div className="mt-6 flex flex-wrap gap-3">
                {["Liveness Detection", "Document OCR", "Fraud Prevention"].map((f) => (
                  <span key={f} className="ekyc-trust-badge">{f}</span>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* ── Right panel: dark auth shell ── */}
      <div className="ekyc-auth-shell ekyc-scroll-area flex flex-1 flex-col overflow-y-auto">
        {/* Mobile-only top bar (visible when left panel is hidden) */}
        <div className="flex items-center justify-between px-6 py-5 lg:hidden">
          <BrandLogo
            size="sm"
            titleClassName="text-white drop-shadow"
            subtitleClassName="text-emerald-300"
          />
          <p className="text-xs text-white/60">bluetick-kyc</p>
        </div>

        {/* Vertically-centered card */}
        <div className="flex min-h-0 flex-1 items-center justify-center px-6 py-8 sm:px-10">
          <div className="ekyc-auth-card w-full max-w-md rounded-2xl border p-7 sm:p-10">
            {children}
            <div className="mt-8 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs text-slate-500">
              <Link to="/" className="transition-colors hover:text-slate-300">Privacy Policy</Link>
              <Link to="/" className="transition-colors hover:text-slate-300">Terms of Service</Link>
              <Link to="/" className="transition-colors hover:text-slate-300">Help Center</Link>
            </div>
          </div>
        </div>

        <p className="ekyc-guest-footer px-8 pb-5 text-center text-xs">
          © {new Date().getFullYear()} Bluethink
        </p>
      </div>
    </div>
  );
};

export default GuestLayout;

