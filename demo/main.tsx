import { createRoot } from "react-dom/client";
import App from "./app/page";
import "./app/globals.css";
createRoot(document.getElementById("app")!).render(<App />);
