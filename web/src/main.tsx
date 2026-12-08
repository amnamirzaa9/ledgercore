import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import App from "./App";
import { ToastProvider } from "./components/ui";
import "./index.css";

const qc = new QueryClient({
  defaultOptions: {
    queries: { retry: (n, e: unknown) => n < 1 && (e as { status?: number })?.status !== 401 && (e as { status?: number })?.status !== 403, refetchOnWindowFocus: false, staleTime: 15_000 },
    mutations: { retry: false }, // never retry money movements automatically
  },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={qc}>
        <BrowserRouter>
          <ToastProvider>
            <App />
          </ToastProvider>
        </BrowserRouter>
      </QueryClientProvider>
    </MotionConfig>
  </React.StrictMode>,
);
