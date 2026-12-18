import { createHash } from "node:crypto";
import { build } from "esbuild";
import { cpSync, readFileSync, writeFileSync, rmSync } from "node:fs";
rmSync("dist", { recursive: true, force: true });
cpSync("public", "dist", { recursive: true });
writeFileSync("dist/.nojekyll", "");
const licenses = ["react", "react-dom", "scheduler", "lucide-react", "zod"].map(
  (name) =>
    name + "\n" + readFileSync("node_modules/" + name + "/LICENSE", "utf8"),
);
writeFileSync("dist/licenses.txt", licenses.join("\n\n"));
await build({
  entryPoints: ["main.tsx"],
  bundle: true,
  outdir: "dist",
  minify: true,
  jsx: "automatic",
  define: {
    "process.env.NODE_ENV": '"production"',
    "process.env.SNAPSHOT_DEMO": '"1"',
  },
  banner: { js: "/*! See licenses.txt for third-party notices. */" },
});

const page = "dist/index.html";
const html = readFileSync(page, "utf8").replace(/main\.(js|css)/g, (file) => {
  const digest = createHash("sha256")
    .update(readFileSync("dist/" + file))
    .digest("hex");
  return file + "?v=" + digest.slice(0, 12);
});
writeFileSync(page, html);
