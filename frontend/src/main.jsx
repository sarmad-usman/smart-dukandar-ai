import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { LanguageProvider } from "./i18n";
import { ThemeProvider } from "./theme/ThemeProvider";
import { ToastProvider } from "./ui";
import { registerServiceWorker } from "./pwa/register";
import "./styles/tokens.css";
import "./styles/global.css";

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <LanguageProvider><ThemeProvider><ToastProvider><App /></ToastProvider></ThemeProvider></LanguageProvider>
  </React.StrictMode>
);
registerServiceWorker();
