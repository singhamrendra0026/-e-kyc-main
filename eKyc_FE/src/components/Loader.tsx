import { Box, CircularProgress, Typography } from "@mui/material";
import React from "react";

const Loader: React.FC<{ loadingMessage?: string }> = ({ loadingMessage = "Loading..." }) => {
  return (
    <Box
      sx={{
        position: "fixed",
        top: 0,
        left: 0,
        width: "100%",
        height: "100%",
        backgroundColor: "#0a1929",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        zIndex: 10000,
        opacity: 0.6,
      }}
    >
      <CircularProgress
        sx={{
          color: "#4caf50",
          marginBottom: "20px",
        }}
        size={60}
        thickness={4}
      />
      <Typography
        sx={{
          color: "#ffffff",
          fontSize: "16px",
          fontWeight: 500,
          fontFamily: '"Raleway", sans-serif',
        }}
      >
        {loadingMessage}
      </Typography>
    </Box>
  );
};

export default Loader;

