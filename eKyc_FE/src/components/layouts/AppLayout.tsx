import React, { useRef, useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { LogOut, MessageSquarePlus } from "lucide-react";
import BrandLogo from "../BrandLogo";
import { getCurrentUser, logout } from "../../services/authService";
import { Tooltip } from "@mui/material";

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase().slice(0, 2);
  }
  if (parts[0]) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return "?";
}

interface AppLayoutProps {
  children: React.ReactNode;
}

const AppLayout: React.FC<AppLayoutProps> = ({ children }) => {
  const navigate = useNavigate();
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [user, setUser] = useState<{ username: string; email?: string } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const loadUser = async () => {
      const currentUser = await getCurrentUser();
      if (currentUser) {
        setUser({ username: currentUser.username, email: currentUser.email });
      }
    };
    void loadUser();
  }, []);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleLogout = async () => {
    setUserMenuOpen(false);
    await logout();
    navigate("/auth/login", { replace: true });
  };

  const displayName = user?.username ?? user?.email ?? "Account";
  const initials = getInitials(displayName);

  return (
    <div
      className="ekyc-app-bg flex h-screen overflow-hidden bg-cover bg-center bg-no-repeat"
      style={{ backgroundImage: "url(/KalpSatyapan.jpg)" }}
    >
      <aside className="flex h-screen w-48 shrink-0 flex-col border-r shadow-sm ekyc-sidebar">
        <BrandLogo
          to="/dashboard"
          size="sm"
          titleClassName="ekyc-sidebar-ekyc"
          subtitleClassName="text-slate-400"
          className="px-4 py-5"
        />


        <Tooltip title="New chat" placement="right">
          <button
            type="button"
            onClick={() => navigate("/dashboard", { state: { newChat: Date.now() } })}
            className="flex h-10 w-10 shrink-0 items-center justify-center !rounded-full ekyc-new-chat-btn transition hover:opacity-90 mx-auto"
          >
            <MessageSquarePlus className="h-5 w-5 shrink-0" strokeWidth={2} />
          </button>
        </Tooltip>

        <div className="min-h-0 flex-1" />

        <div className="flex w-full relative border-t border-gray-200 p-2 justify-center gap-2 px-4" ref={menuRef}>
          <button
            type="button"
            onClick={() => setUserMenuOpen((o) => !o)}
            className={`flex w-10 h-10 flex-col items-center gap-1.5 rounded-xl transition focus:outline-none justify-center !p-0 !bg-transparent !border-none !rounded-full hover:scale-105`}
            aria-expanded={userMenuOpen}
            aria-haspopup="true"
            aria-label="Account menu"
          >
            <span
              className="flex w-9 h-9 items-center justify-center rounded-full text-xs font-semibold text-white !rounded-full ekyc-avatar"
            >
              {initials}
            </span>

          </button>
          {userMenuOpen && (
            <div
              className="absolute bottom-0 left-full z-50 ml-1.5 w-[260px] rounded-xl border border-gray-200 bg-white py-3 shadow-xl dark:border-gray-600 dark:bg-gray-800"
              role="menu"
            >
              <div className="flex items-center gap-3 border-b border-gray-100 px-4 pb-4 dark:border-gray-600/80">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-sm text-white font-semibold ekyc-avatar">
                  {initials}
                </span>
                <div className="min-w-0 flex-1 text-left">
                  <p className="truncate text-base font-semibold text-gray-900 dark:text-gray-100">
                    {user?.username ?? "User"}
                  </p>
                  {user?.email ? (
                    <p className="truncate text-xs text-gray-500 dark:text-gray-400">
                      {user.email}
                    </p>
                  ) : null}
                </div>
              </div>
              <div className="mt-1 flex flex-col py-1">
                <button
                  type="button"
                  onClick={handleLogout}
                  className="flex w-full !bg-gray-100 items-center gap-3 px-4 py-2.5 text-left text-sm text-gray-700 hover:bg-gray-50 hover:text-gray-900
                  dark:!bg-gray-800 dark:!text-gray-200 dark:hover:!bg-gray-700/80 dark:hover:!text-gray-100"
                  role="menuitem"
                >
                  <LogOut className="h-4 w-4 shrink-0 text-gray-500" />
                  Log out
                </button>
              </div>
            </div>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <main className="flex min-h-0 flex-1 flex-col overflow-hidden">
          {children}
        </main>
      </div>
    </div>
  );
};

export default AppLayout;
