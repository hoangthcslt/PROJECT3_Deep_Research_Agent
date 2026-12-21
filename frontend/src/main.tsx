import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles/fonts.css";
import "./styles/tokens.css";
import "./index.css";
import "./styles/primitives.css";
import "./styles/pages-input-progress.css";
import "./styles/pages-hitl-report.css";
import "./styles/pages-graph.css";
import App from "./App.tsx";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
