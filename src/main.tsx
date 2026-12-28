import React from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/schibsted-grotesk";
import App from "./App";
import "./styles/base.css";
import "./styles/planner.css";
import "./styles/editor.css";
import "./styles/files.css";

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
