import React, { useState, useCallback } from "react";
import { Snackbar, Alert, type AlertColor } from "@mui/material";
import { SnackbarContext } from "./snackbarContext";

interface SnackbarState {
  open: boolean;
  message: string;
  severity: AlertColor;
  duration?: number;
}

interface SnackbarProviderProps {
  children: React.ReactNode;
}

export const SnackbarProvider: React.FC<SnackbarProviderProps> = ({
  children,
}) => {
  const [snackbar, setSnackbar] = useState<SnackbarState>({
    open: false,
    message: "",
    severity: "success",
    duration: 2000,
  });

  const showSnackbar = useCallback(
    (message: string, severity: AlertColor = "success", duration = 2000) => {
      setSnackbar({
        open: true,
        message,
        severity,
        duration,
      });
    },
    []
  );

  const showSuccess = useCallback(
    (message: string, duration = 2000) => {
      showSnackbar(message, "success", duration);
    },
    [showSnackbar]
  );

  const showError = useCallback(
    (message: string, duration = 2000) => {
      showSnackbar(message, "error", duration);
    },
    [showSnackbar]
  );

  const showWarning = useCallback(
    (message: string, duration = 2000) => {
      showSnackbar(message, "warning", duration);
    },
    [showSnackbar]
  );

  const showInfo = useCallback(
    (message: string, duration = 2000) => {
      showSnackbar(message, "info", duration);
    },
    [showSnackbar]
  );

  const hideSnackbar = useCallback(() => {
    setSnackbar((prev) => ({ ...prev, open: false }));
  }, []);

  return (
    <SnackbarContext.Provider
      value={{
        showSnackbar,
        showSuccess,
        showError,
        showWarning,
        showInfo,
        hideSnackbar,
      }}
    >
      {children}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={snackbar.duration}
        onClose={hideSnackbar}
        anchorOrigin={{ vertical: "top", horizontal: "center" }}
      >
        <Alert
          onClose={hideSnackbar}
          severity={snackbar.severity}
          sx={{ width: "100%" }}
        >
          {snackbar.message}
        </Alert>
      </Snackbar>
    </SnackbarContext.Provider>
  );
};

export default SnackbarProvider;
