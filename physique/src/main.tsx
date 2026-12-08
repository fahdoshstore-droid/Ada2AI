import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AuthProvider } from "./hooks/useAuth";
import { LanguageProvider } from "./i18n";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 30_000,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={queryClient}>
    {/* basename follows Vite's base: "/" on Vercel, "/physique/" on ada2ai.com */}
    <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "") || "/"}>
      <AuthProvider>
        {/* Re-mount the app on a language change so every t() call re-runs. */}
        <LanguageProvider>{(lang) => <App key={lang} />}</LanguageProvider>
      </AuthProvider>
    </BrowserRouter>
  </QueryClientProvider>,
);
