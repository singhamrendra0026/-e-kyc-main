import { isAuthenticated } from "../services/authService";
import Loader from "./Loader";
import React, { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";

interface ProtectedRouteProps {
  children: React.ReactElement;
}

const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);

  useEffect(() => {
    let cancelled = false;
    isAuthenticated().then((ok) => {
      if (!cancelled) setAuthenticated(ok);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (authenticated === null) {
    return <Loader />;
  }

  if (!authenticated) {
    return <Navigate to="/auth/login" replace />;
  }

  return children;
};

export default ProtectedRoute;
