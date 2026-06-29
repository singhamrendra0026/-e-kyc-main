import React from "react";
import { Link } from "react-router-dom";

interface BrandLogoProps {
  /** React Router link target. Defaults to "/" */
  to?: string;
  /** Controls logo image height and text sizes */
  size?: "sm" | "md" | "lg";
  /** Tailwind class for the "Bluethink" title text */
  titleClassName?: string;
  /** Tailwind class for the "Evolving Eternally" subtitle text */
  subtitleClassName?: string;
  /** Additional classes for the outer <Link> wrapper */
  className?: string;
  /** Hide the text labels (image-only mode) */
  imageOnly?: boolean;
}

const sizeMap = {
  sm: { img: "h-10 w-auto", title: "text-sm font-bold", sub: "text-xs" },
  md: { img: "h-12 w-auto", title: "text-base font-bold", sub: "text-xs" },
  lg: { img: "h-14 w-auto", title: "text-xl font-semibold", sub: "text-sm" },
};

/**
 * Bluethink brand identity block.
 * Renders the logo-full.jpg image with "Bluethink" + "Evolving Eternally" text.
 * Use titleClassName / subtitleClassName to adapt text colours per context.
 *
 * @example Dark background (GuestLayout):
 *   <BrandLogo titleClassName="text-white drop-shadow" subtitleClassName="text-emerald-300" />
 *
 * @example Sidebar (AppLayout):
 *   <BrandLogo size="sm" titleClassName="ekyc-sidebar-ekyc" subtitleClassName="text-emerald-400" />
 */
const BrandLogo: React.FC<BrandLogoProps> = ({
  to = "/",
  size = "md",
  titleClassName = "text-white drop-shadow",
  subtitleClassName = "text-slate-400",
  className = "",
  imageOnly = false,
}) => {
  const s = sizeMap[size];
  return (
    <Link
      to={to}
      className={`flex items-center gap-3 ${className}`}
      aria-label="Bluethink Home"
    >
      <img
        src="/logo.png"
        alt="Bluethink"
        className={`${s.img} rounded-md object-contain shrink-0`}
        style={{ mixBlendMode: "screen" }}
      />
      {!imageOnly && (
        <div className="text-left leading-tight">
          <p className={`${s.title} ${titleClassName}`}>Bluethink</p>
          <p className={`font-medium ${subtitleClassName}`}>Think Beyond</p>
        </div>
      )}
    </Link>
  );
};

export default BrandLogo;
