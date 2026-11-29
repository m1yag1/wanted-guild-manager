import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/600.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/space-grotesk/500.css";
import "@fontsource/space-grotesk/600.css";
import "@fontsource/space-grotesk/700.css";
import "./styles.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { startApi } from "@/api/start";
import { ApiProvider } from "@/api/context";
import { ShiverBoard } from "@/components/board/shiver-board";

const api = await startApi(window.location, window.history);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ApiProvider api={api}>
      <ShiverBoard />
    </ApiProvider>
  </StrictMode>,
);
