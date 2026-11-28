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

import { ApiProvider } from "@/api/context";
import { FakeApi } from "@/api/fakeApi";
import { ShiverBoard } from "@/components/board/shiver-board";

// Sample data until the page talks to the WGM API.
const api = new FakeApi();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ApiProvider api={api}>
      <ShiverBoard />
    </ApiProvider>
  </StrictMode>,
);
