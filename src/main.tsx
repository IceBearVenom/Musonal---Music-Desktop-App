import React from "react";
import ReactDOM from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import SearchWindow from "./components/SearchWindow";
import Card from "./components/Card";
import "./index.css";

const label = getCurrentWindow().label;

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>{label === "search" ? <SearchWindow /> : <Card />}</React.StrictMode>
);