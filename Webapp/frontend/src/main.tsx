import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import "./theme.css";
import { applyThemeChoice, readThemeChoice } from "./theme";

// Applied before the first render so a stored dark choice does not flash light.
applyThemeChoice(readThemeChoice());

const container = document.getElementById("root");
if (!container) throw new Error("missing #root");

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
